"""Shared test-repository fixtures and checker entry points."""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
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


def write_file(root: Path, relative: str, content: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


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
        write_file(self.root, relative, content)


class TemporaryRepoTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, relative: str, content: str) -> Path:
        return write_file(self.root, relative, content)

    def audit(self, strict: bool = True) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = doc_harness.audit(self.root, strict=strict, stale_days=90)
        return result, output.getvalue()

    def run_cli(self, command: str, *options: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), command, "--root", str(self.root), *options],
            capture_output=True,
            text=True,
        )

    def check_strict(self, *options: str) -> subprocess.CompletedProcess[str]:
        return self.run_cli("check", "--strict", *options)


class ResumableRepoTestCase(TemporaryRepoTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.fixture = HarnessFixture(self.root)

    def change(self, relative: str, old: str, new: str) -> None:
        path = self.root / relative
        path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    def extra_document(self, area: str, name: str, body: str) -> None:
        self.fixture.write(f"{area}/{name}.md", body)
        index = self.root / area / "index.md"
        if index.exists():
            with index.open("a", encoding="utf-8") as stream:
                stream.write(f"\n- [{name}]({name}.md)\n")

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

    def remove_active_plan(self) -> None:
        (self.root / "docs/exec-plans/active/example.md").unlink()
        self.fixture.write("docs/exec-plans/active/index.md", "# Active plans\n\nNone\n")
        self.change("docs/PROJECT_STATE.md", "[Example plan](exec-plans/active/example.md)", "None")

    def park_project_state(self) -> None:
        self.remove_active_plan()
        self.change("docs/PROJECT_STATE.md", "status: active", "status: active\nwork_status: idle")
        self.change("docs/PROJECT_STATE.md", "Run the focused API regression and record its result.", "None")
        self.change("docs/PROJECT_STATE.md", "## Decisions and review conditions", "## Resume when\n\nA new task with explicit scope is assigned.\n\n## Decisions and review conditions")
