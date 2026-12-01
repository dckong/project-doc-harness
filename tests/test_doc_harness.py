from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "doc_harness.py"
SPEC = importlib.util.spec_from_file_location("doc_harness", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
doc_harness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(doc_harness)


def metadata(doc_type: str, status: str, extra: str = "") -> str:
    today = dt.date.today().isoformat()
    return (
        "---\n"
        f"doc_type: {doc_type}\n"
        f"status: {status}\n"
        f"last_reviewed: {today}\n"
        f"{extra}"
        "---\n\n"
    )


class ReadableCharCountTests(unittest.TestCase):
    def test_excludes_yaml_frontmatter_and_atx_headings(self) -> None:
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                text = newline.join([
                    "---", "summary: metadata does not count", "---",
                    *(f"{'#' * level} Ignored heading" for level in range(1, 7)),
                    "正文 A#B", "",
                ])
                self.assertEqual(doc_harness.readable_char_count(text), len("正文A#B"))

    def test_keeps_only_visible_link_and_image_text(self) -> None:
        long_path = "deeply-nested-directory/" * 120
        text = (
            f"[验证 记录](../{long_path}results.md) and "
            f"![部署 图](../{long_path}diagram.png)."
        )
        self.assertEqual(doc_harness.readable_char_count(text), len("验证记录and部署图."))

    def test_excludes_whitespace_without_removing_visible_characters(self) -> None:
        for text, expected in (("", 0), (" \t\r\n\u3000\u00a0", 0), ("字 \tA\n\u3000✔", 3)):
            with self.subTest(text=text):
                self.assertEqual(doc_harness.readable_char_count(text), expected)


class HarnessFixture:
    def __init__(self, root: Path) -> None:
        self.root = root
        for relative in ("docs/design-docs", "docs/product-specs", "docs/exec-plans/active", "docs/exec-plans/completed", "docs/generated", "docs/references"):
            (root / relative).mkdir(parents=True, exist_ok=True)
        self.write(
            "AGENTS.md",
            """# Repository Guide

## Mission and boundaries

Build a verified example.

## Commands

- Test: `python3 -m unittest`

## Non-negotiable rules

- Keep current state verified.

## Documentation map

- [Project state](docs/PROJECT_STATE.md)
- [Architecture](ARCHITECTURE.md)
- [Design](docs/design-docs/index.md)
- [Product](docs/product-specs/index.md)
- [Active plans](docs/exec-plans/active/index.md)

## Task routing

- Read the owning documents before changing behavior.

## Before finishing

- Run strict documentation checks.
""",
        )
        self.write(
            "ARCHITECTURE.md",
            metadata("architecture", "active")
            + "# Architecture\n\n## Context and scope\n\nCurrent system map.\n",
        )
        self.write(
            "docs/PROJECT_STATE.md",
            metadata("project-state", "active", "verified_commit: abc123\n")
            + """# Project State

## Current phase

Implementing the verified example.

## Now

The architecture is active.

## Next action

Run the focused API regression and record its result.

## Blocked or awaiting

None

## Active work

[Example plan](exec-plans/active/example.md)

## Environment divergence

None

## Last verified

Commit `abc123`, local environment, focused unit command passed today.

## Decisions and review conditions

None
""",
        )
        self.write(
            "docs/design-docs/index.md",
            "# Design documents\n\n- [Example decision](example.md)\n",
        )
        self.write(
            "docs/design-docs/example.md",
            metadata("decision", "implemented")
            + """# Example decision

## Context

The project needs one owner.

## Decision or proposal

Use one owner.

## Alternatives considered

Duplicating ownership was rejected.

## Consequences

The current source remains unique.

## Verification

The focused test pins the behavior.
""",
        )
        self.write("docs/product-specs/index.md", "# Product specifications\n\nNo product specs.\n")
        self.write(
            "docs/exec-plans/active/index.md",
            "# Active execution plans\n\n- [Example](example.md)\n",
        )
        self.write(
            "docs/exec-plans/active/example.md",
            metadata("plan", "active")
            + f"""# Outcome

Ship the verified example.

## Resume snapshot

- Current state: The fixture is implemented.
- Next action: Run the focused API regression and record its result.
- Blocked by: None
- Awaiting: None
- Last verified:
  - commit: abc123
  - environment: local
  - commands: python3 -m unittest
  - date: {dt.date.today().isoformat()}

## Context

Exercise the resumability contract.

## Scope and non-goals

Only the fixture.

## Milestones

- Validate the fixture.

## Progress

- [{dt.date.today().isoformat()}] Fixture created.

## Discoveries

None

## Decision log

See the implemented decision.

## Validation

Run the focused unit command.

## Completion notes

Pending while active.
""",
        )
        self.write("docs/exec-plans/completed/index.md", "# Completed execution plans\n\nNone.\n")
        self.write(
            "docs/exec-plans/tech-debt-tracker.md",
            metadata("tech-debt", "active")
            + "# Technical debt tracker\n\nNo known debt.\n",
        )
        self.write("docs/QUALITY_SCORE.md", "# Documentation quality score\n\nCurrent.\n")
        self.write(
            "docs/RELIABILITY.md",
            metadata("reliability", "active") + "# Reliability\n\nVerified locally.\n",
        )
        self.write(
            "docs/SECURITY.md",
            metadata("security", "active") + "# Security\n\nNo sensitive data.\n",
        )

    def write(self, relative: str, content: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


class DocHarnessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.fixture = HarnessFixture(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def audit(self, strict: bool = True) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = doc_harness.audit(self.root, strict=strict, stale_days=90)
        return result, output.getvalue()

    def check_strict(self, *options: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "check", "--root", str(self.root), "--strict", *options],
            capture_output=True,
            text=True,
        )

    def test_complete_resumable_fixture_passes_strict(self) -> None:
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_current_docs_may_omit_owner_in_strict_mode(self) -> None:
        for relative in (
            "ARCHITECTURE.md",
            "docs/PROJECT_STATE.md",
            "docs/design-docs/example.md",
            "docs/exec-plans/active/example.md",
        ):
            path = self.root / relative
            with self.subTest(path=relative):
                data = doc_harness.frontmatter(path.read_text(encoding="utf-8"))
                self.assertIsNotNone(data)
                self.assertNotIn("owner", data)
        result = self.check_strict()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 error(s), 0 warning(s)", result.stdout)

    def test_project_state_readable_char_limit_applies_below_100_lines(self) -> None:
        relative = "docs/PROJECT_STATE.md"
        original = (self.root / relative).read_text(encoding="utf-8")
        padding = "验" * (1800 - doc_harness.readable_char_count(original))
        at_cap = original + "\n" + padding + "\n"
        self.fixture.write(relative, at_cap)
        accepted = self.check_strict()
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)

        over_cap = at_cap + "验\n"
        self.assertLessEqual(len(over_cap.splitlines()), 100)
        self.fixture.write(relative, over_cap)
        rejected = self.check_strict()
        self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
        self.assertRegex(rejected.stdout, r"WARN: docs/PROJECT_STATE\.md .*readable characters")
        self.assertIn("0 error(s), 1 warning(s)", rejected.stdout)
        self.assertEqual(self.audit(strict=False)[0], 0)

    def test_resume_snapshot_readable_char_limit_is_strict(self) -> None:
        relative = "docs/exec-plans/active/example.md"
        original = (self.root / relative).read_text(encoding="utf-8")
        snapshot = original.split("## Resume snapshot\n", 1)[1].split("## Context\n", 1)[0]
        padding = "验" * (1500 - doc_harness.readable_char_count(snapshot))
        at_cap = original.replace("## Context\n", padding + "\n\n## Context\n")
        self.fixture.write(relative, at_cap)
        accepted = self.check_strict()
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)

        self.fixture.write(relative, at_cap.replace(padding, padding + "验"))
        rejected = self.check_strict()
        self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
        self.assertRegex(rejected.stdout, r"WARN: .*example\.md Resume snapshot .*readable characters")
        self.assertIn("0 error(s), 1 warning(s)", rejected.stdout)
        self.assertEqual(self.audit(strict=False)[0], 0)

    def test_concise_snapshots_with_long_relative_links_pass_strict(self) -> None:
        record = f"references/{'verification-evidence-' * 7}/{'regression-results-' * 7}/result.md"
        self.fixture.write("docs/" + record, "# Evidence\n\nRecorded verification.\n")
        for relative, prefix, before in (
            ("docs/PROJECT_STATE.md", "", "## Decisions and review conditions"),
            ("docs/exec-plans/active/example.md", "../../", "## Context"),
        ):
            original = (self.root / relative).read_text(encoding="utf-8")
            links = "\n".join(f"- [Evidence {number}]({prefix}{record})" for number in range(1, 9))
            self.assertGreater(len(links), 1800)
            updated = original.replace(before, links + "\n\n" + before)
            if prefix:
                updated = updated.replace("## Validation\n", "## Validation\n\n" + "验" * 1501 + "\n")
            self.fixture.write(relative, updated)

        result = self.check_strict()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 error(s), 0 warning(s)", result.stdout)

    def test_active_plan_requires_project_state(self) -> None:
        (self.root / "docs/PROJECT_STATE.md").unlink()
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("active execution plans require docs/PROJECT_STATE.md", output)

    def test_active_plan_requires_resume_snapshot(self) -> None:
        path = self.root / "docs/exec-plans/active/example.md"
        path.write_text(
            path.read_text(encoding="utf-8").replace("## Resume snapshot", "## Working status"),
            encoding="utf-8",
        )
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("has no Resume snapshot", output)

    def test_active_plan_requires_executable_next_action(self) -> None:
        path = self.root / "docs/exec-plans/active/example.md"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "- Next action: Run the focused API regression and record its result.",
                "- Next action: None",
            ),
            encoding="utf-8",
        )
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("has a missing or placeholder Next action", output)

    def test_completed_plan_requires_closure_sections(self) -> None:
        active = self.root / "docs/exec-plans/active/example.md"
        completed = self.root / "docs/exec-plans/completed/example.md"
        completed.write_text(
            active.read_text(encoding="utf-8").replace("status: active", "status: completed"),
            encoding="utf-8",
        )
        active.unlink()
        self.fixture.write(
            "docs/exec-plans/active/index.md",
            "# Active execution plans\n\nNo active plans.\n",
        )
        self.fixture.write(
            "docs/exec-plans/completed/index.md",
            "# Completed execution plans\n\n- [Example](example.md)\n",
        )
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("Completion notes is missing heading: Durable decisions promoted", output)

    def test_plan_directory_and_status_must_agree(self) -> None:
        path = self.root / "docs/exec-plans/active/example.md"
        path.write_text(
            path.read_text(encoding="utf-8").replace("status: active", "status: completed"),
            encoding="utf-8",
        )
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("is in active/ but status is completed", output)

    def test_current_empty_or_placeholder_owner_fails_strict_only(self) -> None:
        relative = "docs/PROJECT_STATE.md"
        original = (self.root / relative).read_text(encoding="utf-8")
        for value in ("", " TBD", " Unknown", " None", " tOdO ", " Not applicable"):
            with self.subTest(owner=value):
                self.fixture.write(relative, original.replace("status: active\n", f"status: active\nowner:{value}\n"))
                warning = f"WARN: {relative} is current work or authority but owner is {value.strip() or 'empty'}"
                strict = self.check_strict()
                self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)
                self.assertIn(warning, strict.stdout)
                self.assertNotIn("missing metadata: owner", strict.stdout)
                normal_result, normal_output = self.audit(strict=False)
                self.assertEqual(normal_result, 0, normal_output)
                self.assertIn(warning, normal_output)

    def test_superseded_document_requires_existing_replacement(self) -> None:
        path = self.root / "docs/design-docs/example.md"
        path.write_text(
            path.read_text(encoding="utf-8").replace("status: implemented", "status: superseded"),
            encoding="utf-8",
        )
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("has no superseded_by target", output)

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


class ActiveWorkReachabilityTests(unittest.TestCase):
    setUp = DocHarnessTests.setUp
    tearDown = DocHarnessTests.tearDown
    audit = DocHarnessTests.audit

    STATE = "docs/PROJECT_STATE.md"
    ACTIVE = "docs/exec-plans/active"

    def set_active_work(self, content: str) -> None:
        original = (self.root / self.STATE).read_text(encoding="utf-8")
        self.fixture.write(
            self.STATE, original.replace("[Example plan](exec-plans/active/example.md)", content)
        )

    def copy_plan(self, name: str, *, blocked: bool = False) -> None:
        original = (self.root / self.ACTIVE / "example.md").read_text(encoding="utf-8")
        if blocked:
            original = original.replace("status: active", "status: blocked").replace(
                "- Awaiting: None",
                "- Awaiting: Scope approval\n- Resume when: Maintainer approves the documented scope",
            )
        self.fixture.write(f"{self.ACTIVE}/{name}.md", original)

    def test_aggregates_missing_active_and_blocked_plans_at_active_work(self) -> None:
        self.copy_plan("blocked", blocked=True)
        self.fixture.write(f"{self.ACTIVE}/index.md", "[Example](example.md)\n[Blocked](blocked.md)\n")
        self.set_active_work(
            "example.md and [blocked.md](../ARCHITECTURE.md)\n\n"
            "`[Not a link](exec-plans/active/example.md)`\n\n"
            "```md\n[Not a link](exec-plans/active/blocked.md)\n```"
        )
        state = (self.root / self.STATE).read_text(encoding="utf-8")
        self.fixture.write(self.STATE, state + "\n[Link outside Active work](exec-plans/active/example.md)\n")
        result, output = self.audit()
        self.assertEqual(result, 1, output)
        self.assertIn("0 error(s), 1 warning(s)", output)
        warning = next(line for line in output.splitlines() if line.startswith("WARN:"))
        for expected in (self.STATE, "Active work", "example.md", "blocked.md"):
            self.assertIn(expected, warning)
        self.assertEqual(self.audit(strict=False)[0], 0)

    def test_direct_link_uses_file_path_regardless_of_fragment(self) -> None:
        original = (self.root / self.STATE).read_text(encoding="utf-8")
        for fragment in ("", "#resume-snapshot", "#validation"):
            with self.subTest(fragment=fragment):
                self.fixture.write(self.STATE, original)
                self.set_active_work(f"[`Example`](./exec-plans/active/example.md{fragment})")
                result, output = self.audit()
                self.assertEqual(result, 0, output)
        self.fixture.write(self.STATE, original)
        self.set_active_work("[Example](exec-plans/active/example.md#not-a-heading)")
        result, output = self.audit()
        self.assertEqual(result, 1, output)
        self.assertIn("0 error(s), 1 warning(s)", output)
        self.assertIn("#not-a-heading", output)

    def test_fenced_headings_do_not_start_or_end_the_active_work_section(self) -> None:
        original = (self.root / self.STATE).read_text(encoding="utf-8")
        self.fixture.write(
            self.STATE,
            original.replace(
                "## Active work\n\n",
                "```md\n## Active work\nA fake section.\n```\n\n"
                "## Active work\n\n```md\n## Not a real heading\n```\n\n",
            ),
        )
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_index_route_keeps_many_plans_under_state_caps(self) -> None:
        names = ["example"] + [f"parallel-task-{number:02}" for number in range(1, 81)]
        for name in names[1:]:
            self.copy_plan(name)
        direct_links = "\n".join(
            f"- [Long label for {name}](exec-plans/active/{name}.md)" for name in names
        )
        self.set_active_work(direct_links)
        too_long = (self.root / self.STATE).read_text(encoding="utf-8")
        self.assertGreater(len(too_long.splitlines()), 100)
        self.assertGreater(doc_harness.readable_char_count(too_long), 1800)
        self.fixture.write(
            self.STATE, too_long.replace(direct_links, "[Active plans](exec-plans/active/index.md)")
        )
        compact = (self.root / self.STATE).read_text(encoding="utf-8")
        self.assertLessEqual(len(compact.splitlines()), 100)
        self.assertLessEqual(doc_harness.readable_char_count(compact), 1800)
        self.fixture.write(
            f"{self.ACTIVE}/index.md",
            "# Active execution plans\n\n" + "\n".join(f"- [`{name}`](./{name}.md)" for name in names),
        )
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_index_route_reports_missing_real_plan_link(self) -> None:
        self.set_active_work("[Active plans](exec-plans/active/index.md)")
        self.fixture.write(
            f"{self.ACTIVE}/index.md",
            "# Active execution plans\n\nexample.md\n\n"
            "[example.md](../../../ARCHITECTURE.md)\n\n`[Example](example.md)`\n",
        )
        result, output = self.audit()
        self.assertEqual(result, 1, output)
        self.assertIn("0 error(s), 1 warning(s)", output)
        warning = next(line for line in output.splitlines() if line.startswith("WARN:"))
        for expected in (f"{self.ACTIVE}/index.md", "link", "example.md"):
            self.assertIn(expected, warning)

    def test_reachability_can_mix_direct_and_index_links(self) -> None:
        self.copy_plan("blocked", blocked=True)
        self.set_active_work(
            "[Priority plan](exec-plans/active/example.md#resume-snapshot)\n"
            "[Other active plans](exec-plans/active/index.md)"
        )
        self.fixture.write(
            f"{self.ACTIVE}/index.md", "example.md is linked from project state.\n\n[Blocked](blocked.md)\n",
        )
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_reachability_preserves_non_recursive_plan_discovery(self) -> None:
        self.copy_plan("supplemental/nested")
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_index_link_with_fragment_does_not_establish_route(self) -> None:
        original = (self.root / self.STATE).read_text(encoding="utf-8")
        for fragment in ("#active-execution-plans", "#"):
            with self.subTest(fragment=fragment):
                self.fixture.write(self.STATE, original)
                self.set_active_work(f"[Active plans](exec-plans/active/index.md{fragment})")
                result, output = self.audit()
                self.assertEqual(result, 1, output)
                self.assertIn("0 error(s), 1 warning(s)", output)
                warning = next(line for line in output.splitlines() if line.startswith("WARN:"))
                self.assertIn("Active work", warning)
                self.assertIn("example.md", warning)

    def test_index_route_uses_mapped_paths_and_each_source_directory(self) -> None:
        state = (self.root / self.STATE).read_text(encoding="utf-8")
        self.fixture.write(
            "handbook/status/now.md",
            state.replace("exec-plans/active/example.md", "../../work/active/index.md"),
        )
        (self.root / self.STATE).unlink()
        (self.root / "docs/exec-plans").rename(self.root / "work")
        (self.root / "work/active/example.md").rename(self.root / "work/active/Example plan.md")
        self.fixture.write("work/active/index.md", "# Active plans\n\n[Example plan](Example%20plan.md#resume-snapshot)\n")
        self.fixture.write("AGENTS.md", "# Guide\n\n[Current state](handbook/status/now.md)\n")
        self.fixture.write(
            "doc-harness.json", json.dumps({"artifacts": {"project-state": "handbook/status/now.md", "plans": "work"}}),
        )
        result, output = self.audit()
        self.assertEqual(result, 0, output)


class MarkdownLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, relative: str, content: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def links(self, content: str) -> doc_harness.Report:
        source = self.write("guide/source.md", content)
        report = doc_harness.Report()
        doc_harness.check_links(self.root, [source], report)
        return report

    def test_fences_skip_links_until_a_matching_character_and_length(self) -> None:
        self.write("guide/found.md", "# Exists\n")
        report = self.links(
            "````md\n[Example](ignored-1.md)\n```\n[Still code](ignored-2.md)\n"
            "> ````\n[Quote marker is part of the example](ignored-quote.md)\n"
            "~~~~~\n[Wrong character](ignored-3.md)\n`````\n\n"
            "[After backticks](found.md)\n\n"
            "~~~markdown\n[Example](ignored-4.md)\n~~~\n\n"
            "  > - ~~~~markdown\n  >   [Nested example](ignored-5.md)\n  >   ~~~~~\n\n"
            "- Wrapper\n\n    ```\n    [Indented list example](ignored-6.md)\n    ```\n\n"
            "[After fences](checked-after-fences.md)\n"
        )
        self.assertEqual(len(report.errors), 1, report.errors)
        self.assertIn("checked-after-fences.md", report.errors[0])
        self.assertEqual(report.warnings, [])

    def test_unclosed_fence_skips_links_through_eof(self) -> None:
        report = self.links(
            "[Before opener](checked-before-fence.md)\n\n"
            "  ~~~~ example\n[Example](ignored.md)\n~~~\n[Still code](also-ignored.md)\n"
        )
        self.assertEqual(len(report.errors), 1, report.errors)
        self.assertIn("checked-before-fence.md", report.errors[0])
        self.assertEqual(report.warnings, [])

    def test_inline_code_skips_examples_and_allows_code_in_link_labels(self) -> None:
        self.write("guide/y.md", "# Exists\n")
        report = self.links(
            "`[Example](ignored.md)` and ``[Example](also-ignored.md) ` [Example](still-ignored.md)``.\n\n"
            "`A multiline example\n[Example](multiline-ignored.md)`\n\n"
            "[`x`](y.md) [`literal ] bracket`](checked-code-label.md)\n\n"
            "Unmatched ` delimiter before [real link](checked-unmatched.md).\n"
        )
        self.assertEqual(len(report.errors), 2, report.errors)
        self.assertIn("checked-code-label.md", "\n".join(report.errors))
        self.assertIn("checked-unmatched.md", "\n".join(report.errors))
        self.assertEqual(report.warnings, [])

    def test_url_parts_are_split_before_path_and_fragment_are_decoded_once(self) -> None:
        self.write("guide/a#b.md", "# Hash path\n")
        self.write("guide/file name.md", "# Space path\n")
        self.write("guide/literal%20.md", '<a id="literal%20"></a>\n')
        report = self.links(
            "# Self heading\n\n"
            "[Hash in filename](a%23b.md?view=a%23b#hash-path)\n"
            "[Space in filename](file%20name.md#space-path)\n"
            "[Literal percent sequence](literal%2520.md#literal%2520)\n"
            "[Current file](#self-heading)\n"
        )
        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, [])

    def test_leading_slash_is_repo_relative_but_cannot_escape_root(self) -> None:
        self.write("shared/root-note.md", "# Root note\n")
        report = self.links(
            "[Root-relative file](/shared/root-note.md#root-note)\n"
            "[Outside repository](/../outside.md)\n"
        )
        self.assertEqual(report.errors, [])
        self.assertEqual(len(report.warnings), 1, report.warnings)
        self.assertIn("outside repository", report.warnings[0])
        self.assertIn("../outside.md", report.warnings[0])

    def test_github_heading_ids_cover_unicode_visible_text_and_collisions(self) -> None:
        self.write(
            "guide/headings.md",
            "# ATX title ###\n\n"
            "Setext title\n============\n\n"
            "Setext secondary\n----------------\n\n"
            "<em>Formatted Setext title</em>\n==================\n\n"
            "## 中文 标题 Café\n\n"
            "## 🏗️ Architecture\n\n"
            "## Focused [Read **this**](source.md) and `f(x)` with `file_name`\n\n"
            "# Foo\n# Foo-1\n# Foo\n\n"
            '<a id="explicit-id"></a>\n<a class="marker" name=\'explicit-name\'></a>\n',
        )
        valid = (
            "atx-title", "setext-title", "setext-secondary", "formatted-setext-title", "-architecture",
            "%E4%B8%AD%E6%96%87-%E6%A0%87%E9%A2%98-caf%C3%A9",
            "focused-read-this-and-fx-with-file_name", "foo", "foo-1", "foo-2", "explicit-id", "explicit-name",
        )
        report = self.links("\n".join(f"[Heading](headings.md#{fragment})" for fragment in valid))
        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, [])

    def test_fenced_headings_and_html_anchors_are_not_linkable(self) -> None:
        self.write("guide/headings.md", '```md\n# Not a heading\n<a id="not-an-anchor"></a>\n```\n')
        report = self.links("[Fenced heading](headings.md#not-a-heading)\n[Fenced HTML](headings.md#not-an-anchor)\n")
        self.assertEqual(report.errors, [])
        self.assertEqual(len(report.warnings), 2, report.warnings)
        for anchor in ("#not-a-heading", "#not-an-anchor"):
            self.assertIn(anchor, "\n".join(report.warnings))

    def test_existing_non_markdown_file_fragments_are_not_validated(self) -> None:
        self.write("guide/worker.py", "# Only a comment\n")
        report = self.links("[Code lines](worker.py#L10-L20)\n")
        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, [])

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


class OptionalLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def audit(self) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = doc_harness.audit(self.root, True, 90)
        return result, output.getvalue()

    def scaffold(self, **kwargs) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            doc_harness.scaffold(self.root, **kwargs)

    def configure(self, artifacts: dict[str, str]) -> None:
        (self.root / "doc-harness.json").write_text(json.dumps({"artifacts": artifacts}))

    def configure_exclude(self, exclude: list[str], artifacts: dict[str, str] | None = None) -> Path:
        path = self.root / "doc-harness.json"
        path.write_text(json.dumps({"artifacts": artifacts or {}, "exclude": exclude}), encoding="utf-8")
        return path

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
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertEqual(doc_harness.Layout.load(self.root).artifacts, {})

    def test_default_scaffold_creates_only_entry_and_passes_structure(self) -> None:
        self.scaffold()
        self.assertEqual({p.name for p in self.root.iterdir()}, {"AGENTS.md"})
        result, output = self.audit()
        self.assertEqual(result, 0, output)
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
        result, output = self.audit()
        self.assertEqual(result, 0, output)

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

    def test_cli_selection_is_shared_with_check(self) -> None:
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "init", "--root", str(self.root), "--with", "references"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.root / "docs/references").rmdir()
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "check", "--root", str(self.root), "--strict"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("missing required directory: docs/references", result.stdout)


class LifecycleAndRecoveryTests(unittest.TestCase):
    setUp = DocHarnessTests.setUp
    tearDown = DocHarnessTests.tearDown
    audit = DocHarnessTests.audit
    check_strict = DocHarnessTests.check_strict
    # The inherited fixture keeps all other contracts valid so failures here
    # reflect lifecycle/recovery behavior rather than absent infrastructure.
    def change(self, relative: str, old: str, new: str) -> None:
        path = self.root / relative
        path.write_text(path.read_text().replace(old, new))

    def extra_document(self, area: str, name: str, body: str) -> None:
        self.fixture.write(f"{area}/{name}.md", body)
        index = self.root / area / "index.md"
        if index.exists():
            index.write_text(index.read_text() + f"\n- [{name}]({name}.md)\n")

    def old_metadata(self, doc_type: str, status: str, extra: str = "") -> str:
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        return metadata(doc_type, status, extra).replace(dt.date.today().isoformat(), old)

    def test_historical_records_do_not_expire_by_age(self) -> None:
        records = [
            ("decision", "rejected", "", "docs/design-docs"),
            ("decision", "superseded", "superseded_by: docs/design-docs/example.md\n", "docs/design-docs"),
            ("operations", "deprecated", "deprecation_reason: Service permanently retired\n", "docs/operations"),
            ("plan", "completed", "", "docs/exec-plans/completed"),
            ("plan", "cancelled", "", "docs/exec-plans/completed"),
        ]
        for kind, status, extra, area in records:
            body = self.old_metadata(
                kind, status, extra + "observed_at: 2020-01-01\nobservation_max_age_days: 2\n"
            ) + "# Historical record\n\n"
            if kind == "decision":
                body += "## Alternatives considered\n\nRecorded at decision time.\n"
            if kind == "plan":
                body += "## Completion notes\n\n" + "".join(f"### {heading}\n\nNone\n\n" for heading in doc_harness.COMPLETION_HEADINGS)
            self.extra_document(area, status, body)
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertNotIn("days old", output)

    def test_historical_dates_are_still_validated(self) -> None:
        self.extra_document("docs/design-docs", "bad-date", metadata("decision", "rejected").replace(dt.date.today().isoformat(), "not-a-date") + "# Rejection\n\n## Alternatives considered\n\nNone\n")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("invalid last_reviewed", output)

    def assert_strict_warnings(self, *warnings: str, options: tuple[str, ...] = ()) -> str:
        result = self.check_strict(*options)
        output = result.stdout
        self.assertEqual(result.returncode, int(bool(warnings)), output + result.stderr)
        self.assertIn(f"0 error(s), {len(warnings)} warning(s)", output)
        self.assertCountEqual(
            [line for line in output.splitlines() if line.startswith("WARN: ")],
            [f"WARN: {warning}" for warning in warnings],
        )
        return output

    def test_stable_authorities_do_not_expire_but_their_review_dates_are_validated(self) -> None:
        self.extra_document("docs/product-specs", "example", metadata("product-spec", "active") + "# Product\n")
        self.extra_document("docs/operations", "example", metadata("operations", "active") + "# Operations\n")
        paths = (
            "ARCHITECTURE.md",
            "docs/product-specs/example.md",
            "docs/SECURITY.md",
            "docs/RELIABILITY.md",
            "docs/operations/example.md",
            "docs/design-docs/example.md",
            "docs/exec-plans/tech-debt-tracker.md",
        )
        today = dt.date.today().isoformat()
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        for path in paths:
            self.change(path, f"last_reviewed: {today}", f"last_reviewed: {old}")
        output = self.assert_strict_warnings()
        self.assertNotIn("days old", output)
        for path in paths:
            self.assertNotIn(f"INFO: {path}", output)

        previous = old
        for reason, date in (("invalid", "not-a-date"), ("future", (dt.date.today() + dt.timedelta(days=2)).isoformat())):
            with self.subTest(reason=reason):
                for path in paths:
                    self.change(path, f"last_reviewed: {previous}", f"last_reviewed: {date}")
                self.assert_strict_warnings(*(f"{path} has {reason} last_reviewed date: {date}" for path in paths))
            previous = date

    def test_active_and_blocked_plans_expire(self) -> None:
        path = "docs/exec-plans/active/example.md"
        today = dt.date.today().isoformat()
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        self.change(path, f"last_reviewed: {today}", f"last_reviewed: {old}")
        self.assert_strict_warnings(f"{path} last_reviewed is 120 days old (limit 90)")
        self.assert_strict_warnings(options=("--stale-days", "120"))
        self.change(path, "status: active", "status: blocked")
        self.change(path, "- Awaiting: None", "- Awaiting: Maintainer approval\n- Resume when: Maintainer approves scope")
        self.assert_strict_warnings(f"{path} last_reviewed is 120 days old (limit 90)")

    def test_default_active_and_waiting_project_states_expire(self) -> None:
        path = "docs/PROJECT_STATE.md"
        today = dt.date.today().isoformat()
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        self.change(path, f"last_reviewed: {today}", f"last_reviewed: {old}")
        original = (self.root / path).read_text(encoding="utf-8")
        for work_status in ("", "active", "waiting"):
            with self.subTest(work_status=work_status or "omitted"):
                text = original
                if work_status:
                    text = text.replace("status: active", f"status: active\nwork_status: {work_status}")
                if work_status == "waiting":
                    text = text.replace("## Blocked or awaiting\n\nNone", "## Blocked or awaiting\n\nMaintainer approval")
                    text = text.replace("## Decisions and review conditions", "## Resume when\n\nMaintainer approves scope.\n\n## Decisions and review conditions")
                self.fixture.write(path, text)
                self.assert_strict_warnings(f"{path} last_reviewed is 120 days old (limit 90)")

    def test_proposed_and_accepted_decisions_expire(self) -> None:
        path = "docs/design-docs/example.md"
        today = dt.date.today().isoformat()
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        self.change(path, f"last_reviewed: {today}", f"last_reviewed: {old}")
        self.change(path, "status: implemented", "status: proposed")
        self.assert_strict_warnings(f"{path} last_reviewed is 120 days old (limit 90)")
        self.change(path, "status: proposed", "status: accepted")
        self.assert_strict_warnings(f"{path} last_reviewed is 120 days old (limit 90)")

    def test_draft_authorities_expire(self) -> None:
        documents = (
            ("ARCHITECTURE.md", "architecture"),
            ("docs/product-specs/example.md", "product-spec"),
            ("docs/SECURITY.md", "security"),
            ("docs/RELIABILITY.md", "reliability"),
            ("docs/operations/example.md", "operations"),
        )
        self.change("docs/product-specs/index.md", "No product specs.", "- [Example](example.md)")
        for path, doc_type in documents:
            self.fixture.write(path, self.old_metadata(doc_type, "draft") + "# Draft\n")
        self.assert_strict_warnings(*(f"{path} last_reviewed is 120 days old (limit 90)" for path, _ in documents))

    def test_plan_and_project_state_use_updated_at_then_fall_back_to_last_reviewed(self) -> None:
        today = dt.date.today().isoformat()
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        future = (dt.date.today() + dt.timedelta(days=2)).isoformat()
        cases = (
            (old, today, ""),
            (today, old, "updated_at is 120 days old (limit 90)"),
            (old, None, "last_reviewed is 120 days old (limit 90)"),
            ("not-a-date", today, "has invalid last_reviewed date: not-a-date"),
            (future, today, f"has future last_reviewed date: {future}"),
            (today, "not-a-date", "has invalid updated_at date: not-a-date"),
            (today, future, f"has future updated_at date: {future}"),
        )
        for path in ("docs/exec-plans/active/example.md", "docs/PROJECT_STATE.md"):
            original = (self.root / path).read_text(encoding="utf-8")
            for last_reviewed, updated_at, warning in cases:
                with self.subTest(path=path, last_reviewed=last_reviewed, updated_at=updated_at):
                    dates = f"last_reviewed: {last_reviewed}"
                    if updated_at is not None:
                        dates += f"\nupdated_at: {updated_at}"
                    self.fixture.write(path, original.replace(f"last_reviewed: {today}", dates))
                    output = self.assert_strict_warnings(*([f"{path} {warning}"] if warning else []))
                    self.assertNotIn(f"INFO: {path}", output)
            self.fixture.write(path, original)

    def test_stable_operations_observation_uses_explicit_age_limit_or_stale_days(self) -> None:
        path = "docs/operations/live.md"
        today = dt.date.today().isoformat()
        old = (dt.date.today() - dt.timedelta(days=4)).isoformat()
        older = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        for observed_at, limit, options, warning in (
            (f"{old}T12:00:00Z", 2, (), "observed_at is 4 days old (limit 2)"),
            (f"{old}T12:00:00Z", 4, (), ""),
            (today, 2, (), ""),
            (old, None, (), ""),
            (older, None, (), "observed_at is 120 days old (limit 90)"),
            (old, None, ("--stale-days", "3"), "observed_at is 4 days old (limit 3)"),
        ):
            with self.subTest(observed_at=observed_at, limit=limit, options=options):
                fields = f"observed_at: {observed_at}\n"
                if limit is not None:
                    fields += f"observation_max_age_days: {limit}\n"
                self.fixture.write(path, metadata("operations", "active", fields) + "# Observation\n")
                self.assert_strict_warnings(*([f"{path} {warning}"] if warning else []), options=options)

    def test_observation_limit_requires_a_positive_integer_and_an_observation(self) -> None:
        path = "docs/operations/live.md"
        today = dt.date.today().isoformat()
        for limit in ("0", "-1", "1.5", "not-an-integer"):
            with self.subTest(limit=limit):
                fields = f"observed_at: {today}\nobservation_max_age_days: {limit}\n"
                self.fixture.write(path, metadata("operations", "active", fields) + "# Observation\n")
                result = self.check_strict()
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f"ERROR: {path} observation_max_age_days must be a positive integer", result.stdout)
                self.assertIn("1 error(s), 0 warning(s)", result.stdout)
        self.fixture.write(path, metadata("operations", "active", "observation_max_age_days: 2\n") + "# Observation\n")
        self.assert_strict_warnings(f"{path} has no verified observed_at date")

    def test_accepted_decision_validates_owner_only_when_present(self) -> None:
        relative = "docs/design-docs/example.md"
        self.change(relative, "status: implemented", "status: accepted")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change(relative, "status: accepted", "status: accepted\nowner: project-team")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change(relative, "owner: project-team", "owner: TBD")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("owner is TBD", output)

    def test_deprecated_requires_reason_but_not_replacement(self) -> None:
        self.change("docs/RELIABILITY.md", "status: active", "status: deprecated")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("has no deprecation_reason", output)
        self.change("docs/RELIABILITY.md", "status: deprecated", "status: deprecated\ndeprecation_reason: Runtime service retired")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change("docs/RELIABILITY.md", "status: deprecated", "status: deprecated\nsuperseded_by: docs/missing.md")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("missing superseded_by target", output)

    def test_replacement_cannot_be_self_or_directory(self) -> None:
        path = "docs/design-docs/example.md"
        original = (self.root / path).read_text()
        for replacement in (path, "docs/design-docs"):
            with self.subTest(replacement=replacement):
                self.fixture.write(path, original.replace("status: implemented", "status: superseded\nsuperseded_by: " + replacement))
                result, output = self.audit()
                self.assertEqual(result, 1, output)

    def remove_active_plan(self) -> None:
        (self.root / "docs/exec-plans/active/example.md").unlink()
        self.fixture.write("docs/exec-plans/active/index.md", "# Active plans\n\nNone\n")
        self.change("docs/PROJECT_STATE.md", "[Example plan](exec-plans/active/example.md)", "None")

    def park_project_state(self) -> None:
        self.remove_active_plan()
        self.change("docs/PROJECT_STATE.md", "status: active", "status: active\nwork_status: idle")
        self.change("docs/PROJECT_STATE.md", "Run the focused API regression and record its result.", "None")
        self.change("docs/PROJECT_STATE.md", "## Decisions and review conditions", "## Resume when\n\nA new task with explicit scope is assigned.\n\n## Decisions and review conditions")

    def test_idle_state_accepts_no_next_action_with_resume_condition(self) -> None:
        self.park_project_state()
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change("docs/PROJECT_STATE.md", "A new task with explicit scope is assigned.", "Unknown")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("idle state needs a Resume when condition", output)

    def test_idle_state_does_not_expire_but_its_dates_are_validated(self) -> None:
        self.park_project_state()
        path = "docs/PROJECT_STATE.md"
        today = dt.date.today().isoformat()
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        future = (dt.date.today() + dt.timedelta(days=2)).isoformat()
        self.change(path, f"last_reviewed: {today}", f"last_reviewed: {old}")
        for updated_at in ("", f"\nupdated_at: {old}"):
            with self.subTest(updated_at=updated_at or "omitted"):
                self.change(path, f"last_reviewed: {old}", f"last_reviewed: {old}{updated_at}")
                output = self.assert_strict_warnings()
                self.assertNotIn("days old", output)
                self.assertNotIn(f"INFO: {path}", output)
        self.change(path, f"last_reviewed: {old}", "last_reviewed: invalid")
        self.change(path, f"updated_at: {old}", f"updated_at: {future}")
        self.assert_strict_warnings(
            f"{path} has invalid last_reviewed date: invalid",
            f"{path} has future updated_at date: {future}",
        )

    def test_recent_work_and_review_dates_do_not_renew_idle_state_observations(self) -> None:
        self.park_project_state()
        path = "docs/PROJECT_STATE.md"
        today = dt.date.today().isoformat()
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        self.change(path, f"last_reviewed: {today}", f"last_reviewed: {today}\nupdated_at: {today}\nobserved_at: {old}")
        self.assert_strict_warnings(f"{path} observed_at is 120 days old (limit 90)")

    def test_idle_state_cannot_hide_active_plans(self) -> None:
        self.change("docs/PROJECT_STATE.md", "status: active", "status: active\nwork_status: idle")
        self.change("docs/PROJECT_STATE.md", "Run the focused API regression and record its result.", "None")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("cannot be idle while active or blocked plans exist", output)

    def test_waiting_state_needs_object_and_resume_condition(self) -> None:
        self.change("docs/PROJECT_STATE.md", "status: active", "status: active\nwork_status: waiting")
        self.change("docs/PROJECT_STATE.md", "## Blocked or awaiting\n\nNone", "## Blocked or awaiting\n\nRelease owner approval")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("waiting state needs a Resume when condition", output)
        self.change("docs/PROJECT_STATE.md", "## Decisions and review conditions", "## Resume when\n\nRelease owner approves the change.\n\n## Decisions and review conditions")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change("docs/PROJECT_STATE.md", "Release owner approval", "None")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("waiting state needs a blocker or waiting object", output)

    def test_blocked_plan_needs_unblocking_information(self) -> None:
        path = "docs/exec-plans/active/example.md"
        self.change(path, "status: active", "status: blocked")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("blocked plan needs a Resume when condition", output)
        self.change(path, "- Awaiting: None", "- Awaiting: Maintainer approval\n- Resume when: Maintainer approves the documented scope")
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_unknown_facts_are_explicit_without_becoming_actions(self) -> None:
        self.change("docs/PROJECT_STATE.md", "verified_commit: abc123", "verified_commit: Unknown")
        self.change("docs/PROJECT_STATE.md", "## Environment divergence\n\nNone", "## Environment divergence\n\nUnknown — production has not been inspected.")
        self.change("docs/PROJECT_STATE.md", "Commit `abc123`, local environment, focused unit command passed today.", "Unknown — no environment verification recorded.")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertIn("verified_commit is Unknown; no verified revision claimed", output)
        self.change("docs/PROJECT_STATE.md", "Run the focused API regression and record its result.", "Unknown")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("placeholder Next action", output)

    def test_project_can_route_to_plan_without_copying_task_state(self) -> None:
        self.change("docs/PROJECT_STATE.md", "Run the focused API regression and record its result.", "Priority: [Example task snapshot](exec-plans/active/example.md#resume-snapshot).")
        self.change("docs/PROJECT_STATE.md", "Commit `abc123`, local environment, focused unit command passed today.", "See [task validation](exec-plans/active/example.md#validation).")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change("docs/exec-plans/active/example.md", "Run the focused API regression and record its result.", "Verify the deployment manifest against the accepted decision.")
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_empty_next_action_does_not_consume_next_bullet(self) -> None:
        self.change("docs/exec-plans/active/example.md", "- Next action: Run the focused API regression and record its result.", "- Next action:")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("placeholder Next action", output)

    def test_init_preserves_existing_entry_and_reports_missing_link(self) -> None:
        for original in ("# Existing\n\n## Documentation map\n\nUser text.\n", "# Existing\n\n## 项目导航\n\n用户内容。\n"):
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

    def test_legacy_decision_heading_remains_compatible(self) -> None:
        self.change("docs/PROJECT_STATE.md", "## Decisions and review conditions", "## Do not reopen")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change("docs/PROJECT_STATE.md", "## Do not reopen", "## Unrelated notes")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("missing heading: Decisions and review conditions", output)

    def test_report_counts_scanned_markdown_files(self) -> None:
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        count = len(doc_harness.markdown_files(self.root))
        self.assertIn(f"Scanned {count} Markdown files", output)
        (self.root / "notes.md").write_text("# Notes\n", encoding="utf-8")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.assertIn(f"Scanned {count + 1} Markdown files", output)


if __name__ == "__main__":
    unittest.main()
