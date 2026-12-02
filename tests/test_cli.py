from __future__ import annotations

import subprocess
import sys

from support import SCRIPT, ResumableRepoTestCase, TemporaryRepoTestCase, doc_harness


class CliTests(TemporaryRepoTestCase):
    def test_invalid_configuration_exits_two_without_creating_files(self) -> None:
        config = self.write("doc-harness.json", '{"artifacts": {"architecture": "../outside.md"}}\n')
        original = config.read_bytes()
        for command in ("check", "init"):
            with self.subTest(command=command):
                result = self.run_cli(command)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("ERROR:", result.stderr)
                self.assertEqual(config.read_bytes(), original)
                self.assertEqual(list(self.root.iterdir()), [config])

    def test_default_init_warns_until_all_five_placeholders_are_filled(self) -> None:
        initialized = self.run_cli("init")
        self.assertEqual(initialized.returncode, 0, initialized.stdout + initialized.stderr)
        self.assertIn("CREATED_OR_UPDATED: AGENTS.md", initialized.stdout)
        agents = self.root / "AGENTS.md"
        content = agents.read_text(encoding="utf-8")
        for label in ("Build", "Test", "Lint"):
            self.assertIn(f"- {label}: TODO\n", content)

        for result, expected in ((self.run_cli("check"), 0), (self.check_strict(), 1)):
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            self.assertIn("Scanned 1 Markdown files", result.stdout)
            self.assertIn("0 error(s), 1 warning(s)", result.stdout)
            self.assertIn("WARN: AGENTS.md contains 5 TODO/TBD placeholder(s)", result.stdout)

        content = content.replace("TODO: Describe the project in one sentence.", "Build a task runner.")
        content = content.replace("TODO: Name the most important boundary or invariant.", "Keep runs reproducible.")
        agents.write_text(content, encoding="utf-8")
        result = self.check_strict()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("0 error(s), 1 warning(s)", result.stdout)
        self.assertIn("WARN: AGENTS.md contains 3 TODO/TBD placeholder(s)", result.stdout)

        for label, command in (("Build", "make"), ("Test", "make test"), ("Lint", "make lint")):
            content = content.replace(f"- {label}: TODO", f"- {label}: `{command}`")
        agents.write_text(content, encoding="utf-8")
        result = self.check_strict()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 error(s), 0 warning(s)", result.stdout)

    def test_default_init_followed_by_project_state_init_preserves_generated_agents(self) -> None:
        initialized = self.run_cli("init")
        self.assertEqual(initialized.returncode, 0, initialized.stdout + initialized.stderr)
        agents = self.root / "AGENTS.md"
        original = agents.read_bytes()

        result = self.run_cli("init", "--with-project-state")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(agents.read_bytes(), original)
        self.assertTrue((self.root / "docs/PROJECT_STATE.md").is_file())
        self.assertNotIn("CREATED_OR_UPDATED: AGENTS.md", result.stdout)
        self.assertIn("ACTION_REQUIRED:", result.stdout)
        self.assertIn("- [Current project state](docs/PROJECT_STATE.md)", result.stdout)

    def test_legacy_command_placeholders_warn_but_inline_and_fenced_examples_do_not(self) -> None:
        commands = "- Build: `TODO`\n- Test: `` TBD ``\n- Lint: `TODO`\n"
        examples = (
            "\nDocument `TODO` and `TBD` examples separately.\n\n"
            "- Note: `TODO`\n\n```md\n- Build: `TODO`\n- Lint: TODO\n```\n"
        )
        agents = self.write("AGENTS.md", "# Guide\n\n" + commands + examples)
        result, output = self.audit()
        self.assertEqual(result, 1, output)
        self.assertIn("0 error(s), 1 warning(s)", output)
        self.assertIn("WARN: AGENTS.md contains 3 TODO/TBD placeholder(s)", output)

        agents.write_text("# Guide\n\n- Build: `echo TODO`\n" + examples, encoding="utf-8")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertNotIn("TODO/TBD", output)

    def test_root_agents_warns_once_per_line_for_hardcoded_home_skill_paths(self) -> None:
        lines = [
            "# Guide",
            "- Run `python3 ~/.codex/skills/project-doc-harness/scripts/doc_harness.py`.",
            "```sh",
            'python3 "/Users/user with spaces/.gemini/config/skills/project-doc-harness/scripts/doc_harness.py"',
            "python3 /home/example/.gemini/skills/project-doc-harness/scripts/doc_harness.py",
            "```",
            r"- Compare `C:\Users\example\.agents\skills\checker\scripts\run.py` and `~/.agents/skills/checker/run.py`.",
            "- Run `python3 .agents/skills/project-doc-harness/scripts/doc_harness.py`.",
            "- Run `python3 scripts/doc_harness.py`.",
            '`${DOC_HARNESS_SKILL_DIR}/scripts/doc_harness.py` or `$DOC_HARNESS_SKILL_DIR/scripts/doc_harness.py`.',
            "- The unrelated local configuration is ~/.codex/config.toml. Run scripts/doc_harness.py.",
            "- A custom local install in `~/.codex/project-doc-harness/scripts/doc_harness.py`.",
            "- A custom local install in `~/.gemini/project-doc-harness/scripts/doc_harness.py`.",
            '- Run `python3 "$HOME/.codex/skills/project-doc-harness/scripts/doc_harness.py"`.',
            "- Run `python3 ${HOME}/.agents/skills/project-doc-harness/scripts/doc_harness.py`.",
            "- Run `python3 /root/.codex/skills/project-doc-harness/scripts/doc_harness.py`.",
        ]
        self.write("AGENTS.md", "\n".join(lines) + "\n")
        self.write("nested/AGENTS.md", "Run `~/.codex/skills/checker/run.py`.\n")
        result, output = self.audit()
        self.assertEqual(result, 1, output)
        warnings = [line for line in output.splitlines() if line.startswith("WARN:")]
        self.assertEqual(len(warnings), 9, output)
        for number in (2, 4, 5, 7, 12, 13, 14, 15, 16):
            self.assertTrue(any(
                f"AGENTS.md:{number}: hardcoded personal skill path" in line for line in warnings
            ), output)
        self.assertEqual(self.audit(strict=False)[0], 0)

    def test_missing_anchor_fails_strict_only_but_missing_file_always_errors(self) -> None:
        source = self.write("AGENTS.md", "# Guide\n\n[Missing same-file heading](#not-written)\n")
        command = [sys.executable, "-B", str(SCRIPT), "check", "--root", str(self.root)]
        for options, expected in (([], 0), (["--strict"], 1)):
            with self.subTest(options=options):
                result = subprocess.run(command + options, capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                self.assertIn("0 error(s), 1 warning(s)", result.stdout)
                self.assertRegex(result.stdout, r"WARN: .*#not-written")
        source.write_text("[Missing file and fragment](missing.md#not-written)\n", encoding="utf-8")
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("1 error(s), 0 warning(s)", result.stdout)
        self.assertRegex(result.stdout, r"ERROR: .*missing\.md")

    def test_cli_selection_is_shared_with_check(self) -> None:
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "init", "--root", str(self.root), "--with", "references"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.root / "docs/references").rmdir()
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "check", "--root", str(self.root), "--strict"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("missing required directory: docs/references", result.stdout)


class CliAuditTests(ResumableRepoTestCase):
    def test_full_resumable_fixture_passes_cli_strict_check(self) -> None:
        result = self.check_strict()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 error(s), 0 warning(s)", result.stdout)

    def test_report_counts_scanned_markdown_files(self) -> None:
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        count = len(doc_harness.markdown_files(self.root))
        self.assertIn(f"Scanned {count} Markdown files", output)
        (self.root / "notes.md").write_text("# Notes\n", encoding="utf-8")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertIn(f"Scanned {count + 1} Markdown files", output)

    def test_repo_summary_counts_prose_but_not_fenced_or_inline_code(self) -> None:
        self.write(
            "notes.md",
            "# Notes\n\n"
            "Use `TODO` or `` `TBD` `` in a literal example.\n\n"
            "An inline span can contain a line break: `TODO\nand TBD`.\n\n"
            "~~~md\nTODO TBD\n~~~\n\n"
            r"Escaped ticks are prose: \`TODO\` and \`TBD\`." "\n\n"
            "Real TODO and non-matching words TODOISH, PRE_TBD.\n",
        )
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertIn("0 error(s), 0 warning(s)", output)
        self.assertIn("INFO: found 3 TODO/TBD placeholder(s) requiring project knowledge", output)
