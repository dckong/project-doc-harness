from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from support import SCRIPT, HarnessFixture, ResumableRepoTestCase, TemporaryRepoTestCase, doc_harness, metadata


class LayoutAndScaffoldTests(TemporaryRepoTestCase):
    def scaffold(self, **kwargs) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            doc_harness.scaffold(self.root, **kwargs)

    def finish_entry_scaffold(self) -> None:
        path = self.root / "AGENTS.md"
        content = path.read_text(encoding="utf-8")
        for pending, resolved in (
            ("TODO: Describe the project in one sentence.", "Maintain the example project."),
            ("TODO: Name the most important boundary or invariant.", "Keep checks reproducible."),
            ("Build: TODO", "Build: `make`"),
            ("Test: TODO", "Test: `make test`"),
            ("Lint: TODO", "Lint: `make lint`"),
        ):
            content = content.replace(pending, resolved)
        path.write_text(content, encoding="utf-8")

    def configure(self, artifacts: dict[str, str]) -> None:
        (self.root / "doc-harness.json").write_text(json.dumps({"artifacts": artifacts}))

    def configure_exclude(self, exclude: list[str], artifacts: dict[str, str] | None = None) -> Path:
        path = self.root / "doc-harness.json"
        path.write_text(json.dumps({"artifacts": artifacts or {}, "exclude": exclude}), encoding="utf-8")
        return path

    def test_scaffold_with_project_state_links_entry_map(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with contextlib.redirect_stdout(io.StringIO()):
                result = doc_harness.scaffold(root, with_project_state=True)
            self.assertEqual(result, 0)
            self.assertTrue((root / "docs/PROJECT_STATE.md").is_file())
            self.assertIn(
                "docs/PROJECT_STATE.md",
                (root / "AGENTS.md").read_text(encoding="utf-8"),
            )

    def test_scaffold_omits_owner_placeholders_and_fake_quality_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with contextlib.redirect_stdout(io.StringIO()):
                result = doc_harness.scaffold(root, selected=list(doc_harness.ARTIFACT_PATHS))
            self.assertEqual(result, 0)
            for path in root.rglob("*.md"):
                with self.subTest(path=path.relative_to(root)):
                    self.assertNotIn("owner: TBD", path.read_text(encoding="utf-8"))
            quality = (root / "docs/QUALITY_SCORE.md").read_text(encoding="utf-8")
            table = [line for line in quality.splitlines() if line.startswith("|")]
            self.assertEqual(len(table), 2, "Only a header and separator should be scaffolded")
            self.assertIn("Next action", table[0])
            self.assertNotIn("Authority", table[0])
            self.assertNotIn("Owner", table[0])

    def test_config_requires_artifacts_and_rejects_invalid_keys_or_types(self) -> None:
        for config in (
            [], {}, {"exclude": []}, {"artifacts": []}, {"artifacts": {"architecture": 42}},
            {"artifacts": {}, "ignore": []}, {"artifacts": {}, "exclude": None},
            {"artifacts": {}, "exclude": "archive"}, {"artifacts": {}, "exclude": {}},
            {"artifacts": {}, "exclude": ["archive", 42]},
        ):
            with self.subTest(config=config):
                (self.root / "doc-harness.json").write_text(json.dumps(config), encoding="utf-8")
                with self.assertRaises(ValueError):
                    doc_harness.Layout.load(self.root)

    def test_exclude_rejects_unsafe_paths_before_normalization(self) -> None:
        for relative in ("", ".", "..", "archive/../other", "/archive", "\\archive", "C:/archive", "C:\\archive", "C:archive"):
            with self.subTest(relative=relative):
                self.configure_exclude([relative])
                with self.assertRaises(ValueError):
                    doc_harness.Layout.load(self.root)

    def test_exclude_rejects_symlink_escapes(self) -> None:
        with tempfile.TemporaryDirectory() as outside:
            (self.root / "external").symlink_to(outside, target_is_directory=True)
            self.configure_exclude(["external/future.md"])
            with self.assertRaises(ValueError):
                doc_harness.Layout.load(self.root)

    def test_exclude_rejects_bidirectional_protected_path_overlap(self) -> None:
        for relative in (
            "AGENTS.md", "AGENTS.md/ancestor", "doc-harness.json", "doc-harness.json/ancestor",
            "handbook", "handbook/decisions", "handbook/decisions/old", "handbook/now.md",
        ):
            with self.subTest(relative=relative):
                self.configure_exclude([relative], {"design-docs": "handbook/decisions", "project-state": "handbook/now.md"})
                with self.assertRaises(ValueError):
                    doc_harness.Layout.load(self.root)

    def test_markdown_files_respects_segment_boundaries_and_builtin_directories(self) -> None:
        self.configure_exclude(["archive/./a/", "archive/skip.md"])
        expected = {"archive/ab/keep.md", "build/keep.md", "dist/keep.md"}
        excluded = {"archive/a/hide.md", "archive/skip.md"}
        for relative in expected | excluded | {"nested/__pycache__/hide.md"}:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# Note\n", encoding="utf-8")
        layout = doc_harness.Layout.load(self.root)
        self.assertEqual(
            {p.relative_to(self.root).as_posix() for p in doc_harness.markdown_files(self.root)},
            expected | excluded,
        )
        self.assertEqual(
            {p.relative_to(self.root).as_posix() for p in doc_harness.markdown_files(self.root, layout)},
            expected,
        )

    def test_excluded_markdown_is_not_scanned_but_inbound_anchors_are_checked(self) -> None:
        self.configure_exclude(["archive"])
        (self.root / "archive").mkdir()
        target = self.root / "archive/note.md"
        target.write_text("# Old notes\n\nTODO and TBD: [bad outbound link](missing.md)\n", encoding="utf-8")
        source = self.root / "AGENTS.md"
        source.write_text("[History](archive/note.md#old-notes)\n", encoding="utf-8")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertIn("Scanned 1 Markdown files", output)
        self.assertNotIn("TODO/TBD", output)
        source.write_text("[History](archive/note.md#missing-heading)\n", encoding="utf-8")
        result, output = self.audit()
        self.assertEqual(result, 1, output)
        self.assertIn("0 error(s), 1 warning(s)", output)
        self.assertIn("#missing-heading", output)
        target.unlink()
        result, output = self.audit()
        self.assertEqual(result, 1, output)
        self.assertIn("1 error(s), 0 warning(s)", output)

    def test_init_with_merges_roles_and_preserves_existing_exclude(self) -> None:
        exclude = ["archive//./a/", "misc/report.md"]
        config = self.configure_exclude(exclude, {"architecture": "handbook/system.md"})
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "init", "--root", str(self.root), "--with", "references"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(config.read_text(encoding="utf-8")), {
            "artifacts": {"architecture": "handbook/system.md", "references": "docs/references"},
            "exclude": exclude,
        })

    def test_init_validates_new_role_overlap_before_writing_config_or_templates(self) -> None:
        config = self.configure_exclude(["docs/references/archive"])
        original = config.read_bytes()
        with self.assertRaises(ValueError):
            self.scaffold(selected=["references"])
        self.assertEqual(config.read_bytes(), original)
        self.assertEqual({p.name for p in self.root.iterdir()}, {"doc-harness.json"})

    def test_empty_exclude_is_not_written_and_empty_artifacts_do_not_auto_adopt(self) -> None:
        config = self.configure_exclude([])
        (self.root / "ARCHITECTURE.md").write_text("# Unmanaged note\n", encoding="utf-8")
        self.scaffold(selected=["references"])
        self.assertEqual(json.loads(config.read_text(encoding="utf-8")), {
            "artifacts": {"references": "docs/references"},
        })
        self.configure({})
        self.finish_entry_scaffold()
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertEqual(doc_harness.Layout.load(self.root).artifacts, {})

    def test_default_scaffold_creates_only_entry_and_passes_structure(self) -> None:
        self.scaffold()
        self.assertEqual({p.name for p in self.root.iterdir()}, {"AGENTS.md"})
        result, output = self.audit(strict=False)
        self.assertEqual(result, 0, output)
        self.assertIn("0 error(s), 1 warning(s)", output)
        self.assertNotIn("docs/", (self.root / "AGENTS.md").read_text())

    def test_entry_is_still_required(self) -> None:
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("missing required file: AGENTS.md", output)

    def test_explicit_selection_persists_and_missing_file_fails(self) -> None:
        self.scaffold(selected=["architecture"])
        self.assertEqual({p.name for p in self.root.iterdir()}, {"AGENTS.md", "ARCHITECTURE.md", "doc-harness.json"})
        (self.root / "ARCHITECTURE.md").unlink()
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("missing required file: ARCHITECTURE.md", output)
        self.assertNotIn("product-specs", output)

    def test_existing_optional_document_is_checked_without_config(self) -> None:
        self.scaffold()
        (self.root / "ARCHITECTURE.md").write_text("# Missing metadata\n")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("has no YAML frontmatter", output)
        self.assertNotIn("product-specs", output)

    def test_custom_paths_generate_valid_links_without_default_duplicates(self) -> None:
        self.configure({"architecture": "handbook/system.md", "design-docs": "handbook/decisions"})
        self.scaffold()
        architecture = self.root / "handbook/system.md"
        self.assertTrue(architecture.is_file())
        self.assertTrue((self.root / "handbook/decisions/index.md").is_file())
        self.assertFalse((self.root / "docs").exists())
        self.assertFalse((self.root / "ARCHITECTURE.md").exists())
        self.assertIn("](decisions/index.md)", architecture.read_text())
        self.assertIn("](handbook/system.md)", (self.root / "AGENTS.md").read_text())
        architecture.write_text(metadata("architecture", "active") + "# System\n")
        self.finish_entry_scaffold()
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_scaffold_url_encodes_mapped_file_and_directory_destinations(self) -> None:
        self.configure({
            "project-state": "project status/current #?.md",
            "architecture": "project status/system map.md",
            "design-docs": "project status/decisions #?",
        })
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(doc_harness.scaffold(self.root), 0)
        self.assertNotIn("ACTION_REQUIRED", output.getvalue())

        agents = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        architecture = (self.root / "project status/system map.md").read_text(encoding="utf-8")
        self.assertIn("](project%20status/current%20%23%3F.md)", agents)
        self.assertIn("](project%20status/decisions%20%23%3F/index.md)", agents)
        self.assertIn("](decisions%20%23%3F/index.md)", architecture)
        self.assertTrue((self.root / "project status/decisions #?/index.md").is_file())
        self.assertFalse((self.root / "docs").exists())
        report = doc_harness.Report()
        doc_harness.check_links(self.root, doc_harness.markdown_files(self.root), report)
        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, [])

    def test_scaffold_requires_a_real_link_in_existing_entry_without_editing_it(self) -> None:
        self.configure({"project-state": "guide space/state #?.md"})
        for content, action_required in (
            ("Open guide space/state #?.md.\n", True),
            ("`[Example](guide%20space/state%20%23%3F.md)`\n", True),
            ("~~~md\n[Example](guide%20space/state%20%23%3F.md)\n~~~\n", True),
            ("[State](./guide%20space/state%20%23%3F.md#project-state)\n", False),
            ("[State](/guide%20space/state%20%23%3F.md#invalid-anchor)\n", False),
        ):
            with self.subTest(content=content):
                entry = self.write("AGENTS.md", content)
                before = entry.read_bytes()
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(doc_harness.scaffold(self.root), 0)
                self.assertEqual(entry.read_bytes(), before)
                self.assertEqual("ACTION_REQUIRED" in output.getvalue(), action_required)
                if action_required:
                    self.assertIn("add a link from AGENTS.md to guide space/state #?.md", output.getvalue())
                    self.assertIn(
                        "- [Current project state](guide%20space/state%20%23%3F.md)",
                        output.getvalue(),
                    )

    def test_custom_plan_and_state_contracts_remain_enforced(self) -> None:
        self.configure({"plans": "handbook/work", "project-state": "handbook/now.md"})
        self.scaffold()
        plan = self.root / "handbook/work/active/task.md"
        plan.write_text(metadata("plan", "active") + "# Task\n")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("handbook/work/active/task.md is active work but has no Resume snapshot", output)
        (self.root / "handbook/now.md").unlink()
        result, output = self.audit()
        self.assertIn("active execution plans require handbook/now.md", output)
        self.assertFalse((self.root / "docs").exists())

    def test_config_cannot_hide_state_requirement_for_active_plans(self) -> None:
        self.configure({"plans": "work-items"})
        self.scaffold()
        (self.root / "work-items/active/task.md").write_text(metadata("plan", "active") + "# Task\n")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("active execution plans require docs/PROJECT_STATE.md", output)

    def test_init_is_idempotent_and_preserves_existing_content(self) -> None:
        self.scaffold(selected=["architecture"])
        path = self.root / "ARCHITECTURE.md"
        path.write_text("# Existing user content\n")
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.scaffold(selected=["architecture"])
        after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_invalid_configuration_fails_before_creating_files(self) -> None:
        for artifacts in ({"unknown": "docs/x"}, {"architecture": "../outside.md"}, {"architecture": "AGENTS.md"}, {"design-docs": "handbook", "product-specs": "handbook/specs"}):
            with self.subTest(artifacts=artifacts):
                self.configure(artifacts)
                result, output = self.audit()
                self.assertEqual(result, 2, output)
                with self.assertRaises(ValueError):
                    self.scaffold()
                self.assertFalse((self.root / "AGENTS.md").exists())

    def test_debt_tracker_alone_does_not_require_plan_directories(self) -> None:
        self.scaffold()
        self.finish_entry_scaffold()
        debt = self.root / "docs/exec-plans/tech-debt-tracker.md"
        debt.parent.mkdir(parents=True)
        debt.write_text(metadata("tech-debt", "active") + "# Debt\n\nNo known debt.\n")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.scaffold()
        self.assertFalse((debt.parent / "active").exists())

    def test_complete_fixture_passes_after_custom_path_migration(self) -> None:
        HarnessFixture(self.root)
        artifacts = dict(doc_harness.ARTIFACT_PATHS)
        artifacts.pop("operations")  # Not used by this fixture.
        artifacts.update({"architecture": "handbook/system.md", "project-state": "handbook/now.md", "design-docs": "handbook/decisions", "product-specs": "handbook/specs", "plans": "handbook/tasks", "tech-debt": "handbook/debt.md"})
        layout = doc_harness.Layout(self.root, artifacts)
        old_files = [(path, path.read_text()) for path in self.root.rglob("*.md")]
        for path, content in old_files:
            relative = path.relative_to(self.root).as_posix()
            dest = layout.path(relative)
            for target in doc_harness.LINK_RE.findall(content):
                canonical = (path.parent / target).resolve().relative_to(self.root.resolve()).as_posix()
                mapped = os.path.relpath(layout.path(canonical), dest.parent).replace(os.sep, "/")
                content = content.replace("](" + target + ")", "](" + mapped + ")")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content)
            if dest != path:
                path.unlink()
        self.configure(artifacts)
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_init_preserves_existing_entry_and_reports_missing_link(self) -> None:
        for original in (
            "# Existing\n\n## Documentation map\n\nUser text.\n",
            "# Existing\n\n## 项目导航\n\n用户内容。\n",
            doc_harness.AGENTS_TEMPLATE,
        ):
            with self.subTest(original=original), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                path = root / "AGENTS.md"
                path.write_text(original)
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    doc_harness.scaffold(root, with_project_state=True)
                self.assertEqual(path.read_text(), original)
                self.assertIn("ACTION_REQUIRED: add a link from AGENTS.md", output.getvalue())
                report = doc_harness.Report()
                doc_harness.check_project_state(root, [], report, doc_harness.Layout.load(root))
                self.assertIn("AGENTS.md does not link docs/PROJECT_STATE.md", report.errors)


class IndexTests(ResumableRepoTestCase):
    def test_indexes_require_real_document_links_and_leave_fragments_to_link_checks(self) -> None:
        area = "docs/product-specs"
        for name in ("a", "data"):
            self.extra_document(area, name, metadata("product-spec", "active") + f"# {name}\n")
        index = self.root / area / "index.md"

        for example in (
            "",
            "Read a.md next.\n",
            "[a.md](data.md)\n",
            "`[A](a.md)`\n",
            "```md\n[A](a.md)\n```\n",
        ):
            with self.subTest(example=example):
                index.write_text("# Index\n\n[Data](data.md)\n\n" + example, encoding="utf-8")
                self.assert_strict_warnings(f"{area}/a.md is missing a real Markdown link in {area}/index.md")
                self.assertEqual(self.audit(strict=False)[0], 0)

        index.write_text("[Data](data.md)\n[A](./%61.md#a)\n", encoding="utf-8")
        self.assert_strict_warnings()
        index.write_text("[Data](data.md)\n[A](./%61.md#missing)\n", encoding="utf-8")
        self.assert_strict_warnings(f"broken anchor in {area}/index.md: ./%61.md#missing")

    def test_indexes_skip_navigation_files(self) -> None:
        for area in ("docs/product-specs", "docs/exec-plans/active"):
            (self.root / area / "README.md").write_text("# Directory guide\n", encoding="utf-8")
            (self.root / area / "AGENTS.md").write_text("# Local rules\n", encoding="utf-8")
        self.assert_strict_warnings()
