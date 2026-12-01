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

    def test_default_init_then_strict_check_exits_zero(self) -> None:
        initialized = self.run_cli("init")
        self.assertEqual(initialized.returncode, 0, initialized.stdout + initialized.stderr)
        self.assertIn("CREATED_OR_UPDATED: AGENTS.md", initialized.stdout)
        checked = self.check_strict()
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn("Scanned 1 Markdown files", checked.stdout)
        self.assertIn("0 error(s), 0 warning(s)", checked.stdout)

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
