#!/usr/bin/env python3
"""Scaffold and audit an agent-readable, resumable project documentation harness."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import string
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterator, NamedTuple
from urllib.parse import quote, unquote, urlsplit


# -- Layout & Config ---------------------------------------------------------

CONFIG_NAME = "doc-harness.json"
# File roles and directory roles share one selection and path mapping.
ARTIFACT_PATHS = {
    "architecture": "ARCHITECTURE.md",
    "project-state": "docs/PROJECT_STATE.md",
    "design-docs": "docs/design-docs",
    "product-specs": "docs/product-specs",
    "plans": "docs/exec-plans",
    "tech-debt": "docs/exec-plans/tech-debt-tracker.md",
    "operations": "docs/operations",
    "generated": "docs/generated",
    "references": "docs/references",
    "quality": "docs/QUALITY_SCORE.md",
    "reliability": "docs/RELIABILITY.md",
    "security": "docs/SECURITY.md",
}
DIRECTORY_ROLES = {"design-docs", "product-specs", "plans", "operations", "generated", "references"}


class Layout:
    def __init__(self, root: Path, artifacts: dict[str, str], exclude: list[str] | None = None) -> None:
        self.root = root
        self.artifacts = dict(artifacts)
        for role, relative in self.artifacts.items():
            if role not in ARTIFACT_PATHS:
                raise ValueError(f"unknown artifact role: {role}")
            if not isinstance(relative, str) or not relative.strip():
                raise ValueError(f"artifact {role} requires a nonempty repository-relative path")
            path = Path(relative)
            if path.is_absolute() or ".." in path.parts or path.as_posix() == ".":
                raise ValueError(f"artifact {role} must stay inside the repository: {relative}")
            if not (root / path).resolve().is_relative_to(root.resolve()):
                raise ValueError(f"artifact {role} resolves outside the repository: {relative}")
            self.artifacts[role] = path.as_posix()
        values = list(self.artifacts.values())
        if len(values) != len(set(values)) or any(Path(value).parts[0] in {"AGENTS.md", CONFIG_NAME} for value in values):
            raise ValueError("artifact paths must be distinct and must not replace AGENTS.md or the config")
        for parent_role, parent in self.artifacts.items():
            for child_role, child in self.artifacts.items():
                if child.startswith(parent + "/"):
                    # Preserve intentional nesting (plans + debt), but reject
                    # overlaps that would apply unrelated directory contracts.
                    if parent_role not in DIRECTORY_ROLES or not ARTIFACT_PATHS[child_role].startswith(ARTIFACT_PATHS[parent_role] + "/"):
                        raise ValueError(f"overlapping artifact paths: {parent_role} and {child_role}")
        if exclude is None:
            exclude = []
        if not isinstance(exclude, list) or not all(isinstance(entry, str) for entry in exclude):
            raise ValueError(f"{CONFIG_NAME} exclude must be a list of strings")
        self.exclude = list(exclude)
        self._exclude_paths = self._validate_excludes()

    def _validate_excludes(self) -> list[Path]:
        if not self.exclude:
            return []
        root = self.root.resolve()
        protected = [Path(name) for name in ("AGENTS.md", CONFIG_NAME, *self.artifacts.values())]
        try:
            protected_resolved = [(root / path).resolve() for path in protected]
        except RuntimeError as exc:  # Symlink loops on older Python versions.
            raise ValueError("cannot resolve a protected path for exclude validation") from exc
        prefixes = []
        for entry in self.exclude:
            # Check written paths before normalization can erase invalid components.
            portable = entry.replace("\\", "/")
            if (
                not entry.strip()
                or entry == "."
                or portable.startswith("/")
                or re.match(r"^[A-Za-z]:", portable)
                or ".." in portable.split("/")
            ):
                raise ValueError(f"exclude path must stay inside the repository: {entry!r}")
            path = Path(portable)
            if not path.parts or path.is_absolute() or path.drive:
                raise ValueError(f"exclude path must stay inside the repository: {entry!r}")
            try:
                resolved = (root / path).resolve()
            except RuntimeError as exc:  # Symlink loops on older Python versions.
                raise ValueError(f"cannot resolve exclude path: {entry!r}") from exc
            if not resolved.is_relative_to(root):
                raise ValueError(f"exclude path resolves outside the repository: {entry!r}")
            for declared, declared_resolved in zip(protected, protected_resolved):
                if (
                    path.is_relative_to(declared)
                    or declared.is_relative_to(path)
                    or resolved.is_relative_to(declared_resolved)
                    or declared_resolved.is_relative_to(resolved)
                ):
                    raise ValueError(f"exclude path {entry!r} overlaps protected path {declared}")
            prefixes.append(path)
        return prefixes

    def excludes(self, relative: Path) -> bool:
        return any(relative.is_relative_to(prefix) for prefix in self._exclude_paths)

    @classmethod
    def load(cls, root: Path) -> "Layout":
        config = root / CONFIG_NAME
        if config.exists():
            data = json.loads(config.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("artifacts"), dict):
                raise ValueError(f"{CONFIG_NAME} must contain an artifacts object")
            unknown = data.keys() - {"artifacts", "exclude"}
            if unknown:
                raise ValueError(f"{CONFIG_NAME} has unknown keys: {', '.join(sorted(unknown))}")
            exclude = data.get("exclude", [])
            if not isinstance(exclude, list):
                raise ValueError(f"{CONFIG_NAME} exclude must be a list of strings")
            return cls(root, data["artifacts"], exclude)
        # Without a declaration, check only optional roles already present.
        artifacts = {role: path for role, path in ARTIFACT_PATHS.items() if (root / path).exists()}
        if "plans" in artifacts and not any((root / artifacts["plans"] / area).exists() for area in ("active", "completed")):
            artifacts.pop("plans")  # A debt tracker alone does not adopt plans.
        return cls(root, artifacts)

    def role_for(self, canonical: str) -> str | None:
        for role, base in sorted(ARTIFACT_PATHS.items(), key=lambda item: -len(item[1])):
            if canonical == base or (role in DIRECTORY_ROLES and canonical.startswith(base + "/")):
                return role
        return None

    def includes(self, canonical: str) -> bool:
        return canonical == "AGENTS.md" or self.role_for(canonical) in self.artifacts

    def relative(self, canonical: str) -> str:
        role = self.role_for(canonical)
        if role in self.artifacts:
            return self.artifacts[role] + canonical[len(ARTIFACT_PATHS[role]):]
        return canonical

    def path(self, canonical: str) -> Path:
        return self.root / self.relative(canonical)

    def files(self) -> list[str]:
        result = ["AGENTS.md"]
        for role, canonical in ARTIFACT_PATHS.items():
            if role not in self.artifacts:
                continue
            if role == "plans":
                result.extend([canonical + "/active/index.md", canonical + "/completed/index.md"])
            elif role in {"design-docs", "product-specs"}:
                result.append(canonical + "/index.md")
            elif role not in DIRECTORY_ROLES:
                result.append(canonical)
        return result

    def directories(self) -> list[str]:
        return [base for role, base in ARTIFACT_PATHS.items() if role in self.artifacts and role in DIRECTORY_ROLES]


def markdown_files(root: Path, layout: Layout | None = None) -> list[Path]:
    ignored = {".git", "node_modules", "vendor", ".venv", "venv", "__pycache__"}
    paths = []
    for path in root.rglob("*.md"):
        relative = path.relative_to(root)
        if any(part in ignored for part in relative.parts) or (layout and layout.excludes(relative)):
            continue
        if path.is_file():
            paths.append(path)
    return sorted(paths)


# -- Templates & Scaffold ----------------------------------------------------

AGENTS_TEMPLATE = """# Repository Guide

## Mission and boundaries

- TODO: Describe the project in one sentence.
- TODO: Name the most important boundary or invariant.

## Commands

- Build: TODO
- Test: TODO
- Lint: TODO

## Non-negotiable rules

- Preserve existing user changes.
- Keep documentation aligned with executable behavior and observed environments.

## Documentation map

- [Architecture](ARCHITECTURE.md)
- [Design decisions](docs/design-docs/index.md)
- [Product specifications](docs/product-specs/index.md)
- [Active execution plans](docs/exec-plans/active/index.md)
- [Technical debt](docs/exec-plans/tech-debt-tracker.md)
- [Quality score](docs/QUALITY_SCORE.md)
- [Reliability](docs/RELIABILITY.md)
- [Security](docs/SECURITY.md)

## Task routing

- Before changing a subsystem, read its architecture and design documents.
- Before changing user-visible behavior, read the relevant product specification.
- For complex work, create or update a versioned execution plan and its Resume snapshot.

## Before finishing

- Run the relevant tests and documentation checks.
- Update affected state, documentation, plans, generated artifacts, and debt records.
"""

PROJECT_STATE_LINK = "- [Current project state](docs/PROJECT_STATE.md)\n"

TEMPLATES = {
    "AGENTS.md": AGENTS_TEMPLATE,
    "ARCHITECTURE.md": """---
doc_type: architecture
status: draft
last_reviewed: TBD
---

# Architecture

## Context and scope

TODO

## Components and responsibilities

TODO

## Dependency direction

TODO

## Data and control flow

TODO

## Cross-cutting concerns

TODO

## Enforced invariants

TODO: Link lint rules, structure tests, schemas, or other executable constraints.

## Where to learn more

- [Design decisions](docs/design-docs/index.md)
""",
    "docs/design-docs/index.md": """# Design documents

No design decisions recorded. Link each document here.
""",
    "docs/design-docs/core-beliefs.md": """---
doc_type: decision
status: proposed
last_reviewed: TBD
---

# Core beliefs

## Context

TODO

## Goals and non-goals

TODO

## Constraints

TODO

## Decision or proposal

- TODO: Record a durable engineering or product principle and its rationale.

## Alternatives considered

TODO

## Consequences

TODO

## Verification

- TODO: Link the check that enforces each mechanical principle.

## Related sources

TODO
""",
    "docs/product-specs/index.md": """# Product specifications

No product specifications recorded. Link each document here.
""",
    "docs/exec-plans/active/index.md": """# Active execution plans

No active plans. Add one Markdown file per complex task and link it here.
""",
    "docs/exec-plans/completed/index.md": """# Completed execution plans

Move completed or cancelled plans here only after promoting durable knowledge and recording closure evidence.
""",
    "docs/exec-plans/tech-debt-tracker.md": """---
doc_type: tech-debt
status: active
last_reviewed: TBD
---

# Technical debt tracker

Name a real person or team in the entry only if cross-team or external ownership changes the next action.

| ID | Scope | Risk and evidence | Recommended direction | Status |
| --- | --- | --- | --- | --- |
| TODO | TODO | TODO | TODO | open |
""",
    "docs/QUALITY_SCORE.md": """# Documentation quality score

Record only observed gaps and their evidence and next actions. Use `partial`, `missing`, or `stale` for gaps.

| Area | Status | Observed gap | Evidence | Next action |
| --- | --- | --- | --- | --- |
""",
    "docs/RELIABILITY.md": """---
doc_type: reliability
status: draft
last_reviewed: TBD
---

# Reliability

## Service objectives

TODO

## Failure modes and recovery

TODO

## Observability and verification

TODO
""",
    "docs/SECURITY.md": """---
doc_type: security
status: draft
last_reviewed: TBD
---

# Security

## Trust boundaries and sensitive data

TODO

## Required controls

TODO

## Verification and response

TODO
""",
}

PROJECT_STATE_TEMPLATE = """---
doc_type: project-state
status: active
work_status: active
last_reviewed: TBD
verified_commit: Unknown
---

# Project State

## Current phase

TODO

## Now

TODO: Keep only current facts and links to their sources. Record superseded details in the owning plan or operations record before replacing this summary.

## Next action

TODO: Link the priority plan snapshot, or state the next action if no plan exists. For waiting/idle, set work_status and add Resume when.

## Blocked or awaiting

Unknown — inventory blockers and dependencies.

## Active work

Unknown — inventory active plans.

## Environment divergence

Unknown — environments have not been compared.

## Last verified

Unknown — link the latest verification record for the task and environment when available.

## Decisions and review conditions

Unknown — identify applicable decisions, their assumptions and review conditions.
"""

LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")  # Controlled template destinations only.


def scaffold(root: Path, with_project_state: bool = False, selected: list[str] | None = None) -> int:
    layout = Layout.load(root)
    requested = list(selected or [])
    if with_project_state:
        requested.append("project-state")
    if requested:
        artifacts = dict(layout.artifacts)
        for role in requested:
            artifacts.setdefault(role, ARTIFACT_PATHS[role])
        layout = Layout(root, artifacts, layout.exclude)
    root.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    # Explicit selection persists so later checks can detect a deleted artifact.
    if requested:
        config = root / CONFIG_NAME
        data: dict[str, dict[str, str] | list[str]] = {"artifacts": layout.artifacts}
        if layout.exclude:
            data["exclude"] = layout.exclude
        content = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if not config.exists() or config.read_text(encoding="utf-8") != content:
            config.write_text(content, encoding="utf-8")
            created.append(config)
    for canonical in layout.directories():
        path = layout.path(canonical)
        if not path.exists():
            path.mkdir(parents=True)
            created.append(path)
    templates = dict(TEMPLATES)
    templates["docs/PROJECT_STATE.md"] = PROJECT_STATE_TEMPLATE
    if "project-state" in layout.artifacts:
        templates["AGENTS.md"] = AGENTS_TEMPLATE.replace(
            "## Documentation map\n\n", "## Documentation map\n\n" + PROJECT_STATE_LINK
        )
    for canonical in layout.files():
        path = layout.path(canonical)
        if path.exists() or path.is_symlink():
            continue
        # Rewrite template links relative to the selected destination, omitting
        # navigation entries for roles the project has not adopted.
        lines = []
        for line in templates[canonical].splitlines(keepends=True):
            targets = LINK_RE.findall(line)
            omit = False
            for target in targets:
                source_target = (Path(canonical).parent / target).as_posix()
                if not layout.includes(source_target):
                    omit = True
                    break
                mapped = os.path.relpath(layout.path(source_target), path.parent).replace(os.sep, "/")
                line = line.replace("](" + target + ")", "](" + quote(mapped, safe="/") + ")")
            if not omit:
                lines.append(line)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(lines), encoding="utf-8")
        created.append(path)
    # Existing Markdown remains unchanged. Surface the required follow-up even
    # when its author uses a different heading or navigation format.
    if "project-state" in layout.artifacts:
        agents = root / "AGENTS.md"
        state = layout.path("docs/PROJECT_STATE.md")
        if not (agents.is_file() and _has_local_link(root, agents, state)):
            target = layout.relative("docs/PROJECT_STATE.md")
            print(f"ACTION_REQUIRED: add a link from AGENTS.md to {target}; existing Markdown was preserved")
            print(f"- [Current project state]({quote(target, safe='/')})")
    for path in created:
        print(f"CREATED_OR_UPDATED: {path.relative_to(root)}")
    if not created:
        print("No changes: all selected scaffold paths already exist.")
    print("Next: replace TODO/TBD placeholders with verified project facts, then run check --strict.")
    return 0


# -- Markdown & Frontmatter Parsing ------------------------------------------

_FRONTMATTER_RE = re.compile(r"\A---\n(.*?)^---(?:\n|$)", re.MULTILINE | re.DOTALL)
_FRONTMATTER_COMMENT_RE = re.compile(r"\s+#")
_CHECKED_FRONTMATTER_FIELDS = {
    "doc_type",
    "status",
    "last_reviewed",
    "owner",
    "updated_at",
    "observed_at",
    "observation_max_age_days",
    "verified_commit",
    "work_status",
    "superseded_by",
    "deprecation_reason",
}
_READABLE_LINK_RE = re.compile(r"!?\[([^\]\n]*)\]\((?:\\.|[^()\\\n]|\((?:\\.|[^()\\\n])*\))*\)")


def _split_frontmatter(text: str) -> tuple[str | None, str]:
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    match = _FRONTMATTER_RE.match(text)
    return (match[1], text[match.end():]) if match else (None, text)


class FrontmatterScalarError(NamedTuple):
    line: int
    field: str
    reason: str


def _frontmatter_scalar(raw: str) -> str:
    value = raw.lstrip()
    if value.startswith(("'", '"')):
        quote_char = value[0]
        end = value.find(quote_char, 1)
        if end == -1:
            kind = "single" if quote_char == "'" else "double"
            raise ValueError(f"unclosed {kind} quote")
        if quote_char == '"':
            prefix = value[:end]
            if (len(prefix) - len(prefix.rstrip("\\"))) % 2:
                raise ValueError("escaped double quotes are not supported")
        rest = value[end + 1:]
        if rest.strip() and not _FRONTMATTER_COMMENT_RE.match(rest):
            raise ValueError("expected whitespace and an inline comment after the closing quote")
        return value[1:end]

    # Match against the raw value so `key: # comment` stays distinct from `key:#tag`.
    comment = _FRONTMATTER_COMMENT_RE.search(raw)
    return (raw[:comment.start()] if comment else raw).strip()


def _parse_frontmatter(text: str) -> tuple[dict[str, str] | None, list[FrontmatterScalarError]]:
    header, _ = _split_frontmatter(text)
    if header is None:
        return None, []
    values: dict[str, str] = {}
    errors: list[FrontmatterScalarError] = []
    for number, line in enumerate(header.split("\n"), start=2):
        if line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        if not key:
            continue
        try:
            values[key] = _frontmatter_scalar(value)
        except ValueError as exc:
            values.pop(key, None)
            if key in _CHECKED_FRONTMATTER_FIELDS:
                errors.append(FrontmatterScalarError(number, key, str(exc)))
    return values, errors


def frontmatter(text: str) -> dict[str, str] | None:
    return _parse_frontmatter(text)[0]


def body_without_frontmatter(text: str) -> str:
    return _split_frontmatter(text)[1]


_CONTAINER_RE = re.compile(r"[ \t]*(?:(>)[ \t]?|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+)")
_QUOTE_RE = re.compile(r"[ \t]*>[ \t]?")
_FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
_ATX_RE = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|$)")
_SETEXT_RE = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
_INLINE_BREAK_RE = re.compile(
    r"\n(?=[ \t]*(?:>[ \t]*)*(?:\n|$|#{1,6}(?:[ \t]|$)|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+"
    r"|(?:=+|-+|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})[ \t]*(?=\n|$)))"
)
_BACKTICK_RE = re.compile(r"`+")
_ESCAPE_RE = re.compile(r"\\([" + re.escape(string.punctuation) + "])")
_INLINE_MARK_RE = re.compile(
    _ESCAPE_RE.pattern + r"|`+|!?\[|\]|<!--.*?(?:-->|\Z)|"
    r"</?[A-Za-z][A-Za-z0-9-]*(?=[\s/>])(?:[^<>\"']|\"[^\"]*\"|'[^']*')*>",
    re.DOTALL,
)


def _container_content(line: str) -> tuple[str, int]:
    quote_depth = 0
    while match := _CONTAINER_RE.match(line):
        if match[1]:
            quote_depth += 1
        line = line[match.end():]
    return line, quote_depth


def without_fenced_code(text: str) -> str:
    """Mask fenced code with spaces, keeping line breaks and character offsets."""
    result = []
    fence = ""
    quote_depth = 0
    for raw in text.splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        newline = raw[len(line):]
        if fence:
            # A closing fence belongs to the same quote container; a literal
            # quote or list marker within the code cannot introduce a closer.
            quoted = line
            for _ in range(quote_depth):
                quote = _QUOTE_RE.match(quoted)
                if not quote:
                    fence = ""  # The containing quote ended without a closer.
                    break
                quoted = quoted[quote.end():]
            else:
                line = quoted
        if fence:
            candidate = _FENCE_RE.fullmatch(line)
            if candidate and candidate[1].startswith(fence) and not candidate[2].strip():
                fence = ""
        else:
            content, quote_depth = _container_content(line)
            candidate = _FENCE_RE.fullmatch(content)
            if not candidate:
                result.append(raw)
                continue
            marker, rest = candidate.groups()
            if marker[0] == "`" and "`" in rest:
                result.append(raw)  # Backtick info strings cannot contain backticks.
                continue
            fence = marker
        result.append(" " * (len(raw) - len(newline)) + newline)
    return "".join(result)


def _atx_heading_name(content: str | None) -> str:
    return re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", content or "").strip()


class _Heading(NamedTuple):
    start: int
    end: int
    level: int
    name: str


def _contract_headings(body: str) -> Iterator[_Heading]:
    """Find ATX headings at their original positions in the Markdown body."""
    offset = 0
    for line in without_fenced_code(body).splitlines(keepends=True):
        content = line.rstrip("\r\n")
        match = _ATX_RE.fullmatch(content)
        if match:
            yield _Heading(offset, offset + len(content), len(match[1]), _atx_heading_name(match[2]))
        offset += len(line)


def heading_names(text: str) -> list[str]:
    return [heading.name for heading in _contract_headings(body_without_frontmatter(text))]


def _section_slice(body: str, heading: str, *, level: int | None = None) -> str | None:
    """Slice the unmasked body, retaining the newline after the heading."""
    name = heading.casefold()
    selected = None
    for match in _contract_headings(body):
        if selected is None:
            if (level is None or match.level == level) and match.name.casefold() == name:
                selected = match
        elif match.level <= selected.level:
            return body[selected.end:match.start]
    return body[selected.end:] if selected else None


def section_text(text: str, heading: str) -> str | None:
    section = _section_slice(body_without_frontmatter(text), heading)
    return section.strip() if section is not None else None


def readable_char_count(text: str) -> int:
    """Count non-whitespace body characters, excluding headings and inline link targets."""
    body = body_without_frontmatter(text)
    parts = []
    pos = 0
    for heading in _contract_headings(body):
        parts.append(body[pos:heading.start])
        pos = heading.end
    parts.append(body[pos:])
    visible = _READABLE_LINK_RE.sub(r"\1", "".join(parts))
    return len(re.sub(r"\s+", "", visible))


def _code_span_text(value: str) -> str:
    value = re.sub(r"\r\n?|\n", " ", value)
    if value.startswith(" ") and value.endswith(" ") and value.strip(" "):
        return value[1:-1]
    return value


def _unwrap_inline_code(value: str) -> str:
    """Unwrap only a whole code span, preserving other Markdown values verbatim."""
    stripped = value.strip()
    opening = _BACKTICK_RE.match(stripped)
    if opening:
        for run in _BACKTICK_RE.finditer(stripped, opening.end()):
            if len(run[0]) == len(opening[0]):
                if run.end() == len(stripped):
                    return _code_span_text(stripped[opening.end():run.start()])
                break  # The first same-length run ends the span.
    return value


def _bullet_match(text: str, label: str) -> re.Match[str] | None:
    return re.search(
        rf"^([ \t]*-[ \t]*){re.escape(label)}[ \t]*:[ \t]*(.*?)[ \t]*$",
        text,
        re.IGNORECASE | re.MULTILINE,
    )


def bullet_value(text: str, label: str) -> str | None:
    match = _bullet_match(text, label)
    return match[2].strip() if match else None


def _bullet_block(text: str, label: str) -> str:
    match = _bullet_match(text, label)
    if match is None:
        return ""
    # Continuations must be indented to the start of the parent bullet's text.
    indent = len(match[1].expandtabs(4))
    lines = []
    for line in text[match.end():].splitlines():
        prefix = line[:len(line) - len(line.lstrip(" \t"))]
        if line.strip() and len(prefix.expandtabs(4)) < indent:
            break
        lines.append(line)
    return "\n".join(lines)


def field_value(text: str, label: str) -> str | None:
    match = re.search(rf"^[ \t]*-?[ \t]*{re.escape(label)}[ \t]*:[ \t]*(.*?)[ \t]*$", text, re.IGNORECASE | re.MULTILINE)
    return match[1].strip() if match else None


def _inline_destination(text: str, start: int) -> tuple[str, int] | None:
    """Read an inline destination and optional title after the opening paren."""
    pos = start
    while pos < len(text) and text[pos].isspace():
        pos += 1
    if pos == len(text):
        return None
    if text[pos] == "<":
        begin = pos = pos + 1
        while pos < len(text) and text[pos] not in "<>\n":
            escape = _ESCAPE_RE.match(text, pos)
            pos = escape.end() if escape else pos + 1
        if pos == len(text) or text[pos] != ">":
            return None
        destination = text[begin:pos]
        pos += 1
    else:
        begin = pos
        depth = 0
        while pos < len(text) and not text[pos].isspace():
            escape = _ESCAPE_RE.match(text, pos)
            if escape:
                pos = escape.end()
                continue
            if text[pos] == "(":
                depth += 1
            elif text[pos] == ")":
                if not depth:
                    break
                depth -= 1
            pos += 1
        if depth:
            return None
        destination = text[begin:pos]
    before_space = pos
    while pos < len(text) and text[pos].isspace():
        pos += 1
    if pos > before_space and pos < len(text) and text[pos] in "\"'(":
        terminator = ")" if text[pos] == "(" else text[pos]
        pos += 1
        while pos < len(text) and text[pos] != terminator:
            escape = _ESCAPE_RE.match(text, pos)
            pos = escape.end() if escape else pos + 1
        pos += 1
        while pos < len(text) and text[pos].isspace():
            pos += 1
    if pos < len(text) and text[pos] == ")":
        return html.unescape(_ESCAPE_RE.sub(r"\1", destination)), pos + 1
    return None


class _InlineToken(NamedTuple):
    start: int
    end: int
    kind: str
    value: str
    target: str = ""


def _inline_tokens(
    text: str,
    *,
    code_spans: list[tuple[int, int]] | None = None,
    link_destinations: list[tuple[int, int]] | None = None,
) -> list[_InlineToken]:
    """Tokenize local structures relevant to links and heading text."""
    # Map each run to the next run of the same length so different-length
    # backticks inside a code span are literal and unmatched runs stay text.
    next_run: dict[int, re.Match[str]] = {}
    code_ends: dict[int, re.Match[str]] = {}
    for run in reversed(list(_BACKTICK_RE.finditer(text))):
        size = len(run[0])
        if size in next_run:
            code_ends[run.start()] = next_run[size]
        # A backslash can escape the first backtick of an opening run. If
        # that happens, the remaining backticks can still open a code span.
        if size - 1 in next_run:
            code_ends[run.start() + 1] = next_run[size - 1]
        next_run[size] = run

    tokens: list[_InlineToken] = []
    labels: list[tuple[re.Match[str], int]] = []
    pos = 0
    while match := _INLINE_MARK_RE.search(text, pos):
        mark = match[0]
        start, pos = match.span()
        if mark[0] == "\\":
            tokens.append(_InlineToken(start, pos, "literal", mark[1:]))
        elif mark[0] == "`":
            close = code_ends.get(start)
            if close is not None:
                value = _code_span_text(text[pos:close.start()])
                pos = close.end()
                tokens.append(_InlineToken(start, pos, "literal", value))
                if code_spans is not None:
                    code_spans.append((start, pos))
        elif mark[0] == "<":
            kind = "comment" if mark.startswith("<!--") else "html"
            tokens.append(_InlineToken(start, pos, kind, mark))
        elif mark.endswith("["):
            labels.append((match, len(tokens)))
        elif labels:
            opening, token_count = labels.pop()
            if pos >= len(text) or text[pos] != "(":
                continue
            link = _inline_destination(text, pos + 1)
            if link is not None:
                target, pos = link
                kind = "image" if opening[0] == "![" else "link"
                if kind == "link":
                    # Markdown permits linked images, but not nested links.
                    labels = [entry for entry in labels if entry[0][0] == "!["]
                del tokens[token_count:]
                value = text[opening.end():start]
                tokens.append(_InlineToken(opening.start(), pos, kind, value, target))
                if link_destinations is not None:
                    link_destinations.append((start, pos))
    return tokens


def _markdown_body(text: str) -> str:
    return without_fenced_code(body_without_frontmatter(text))


def _inline_blocks(body: str) -> Iterator[str]:
    for block in _INLINE_BREAK_RE.split(body):
        first, newline, rest = block.partition("\n")
        if newline and _ATX_RE.fullmatch(_container_content(first)[0]):
            # An ATX heading's inline markup cannot continue on the next line.
            yield first
            yield rest
        else:
            yield block


def iter_markdown_links(text: str) -> Iterator[str]:
    """Yield inline link destinations, excluding images and code examples."""
    for block in _inline_blocks(_markdown_body(text)):
        for token in _inline_tokens(block):
            if token.kind == "link" and token.target:
                yield token.target


def resolve_local_link(root: Path, source: Path, target: str) -> tuple[Path, str | None] | None:
    """Resolve an href and its decoded fragment, or return None for nonlocal URLs."""
    try:
        url = urlsplit(target)
        if url.scheme or url.netloc:
            return None
        path = unquote(url.path)
        fragment = unquote(url.fragment) if "#" in target else None
        if not path:
            resolved = source.resolve()
        elif path.startswith("/"):
            resolved = (root / path.lstrip("/")).resolve()
        else:
            resolved = (source.parent / path).resolve()
        return resolved, fragment
    except (OSError, RuntimeError, ValueError):
        return None


def _local_link_targets(root: Path, source: Path, text: str) -> set[tuple[Path, str | None]]:
    targets = set()
    for raw_target in iter_markdown_links(text):
        link = resolve_local_link(root, source, raw_target)
        if link is not None and link[0].is_relative_to(root):
            targets.add(link)
    return targets


def _has_local_link(root: Path, source: Path, target: Path) -> bool:
    text = source.read_text(encoding="utf-8", errors="replace")
    resolved = target.resolve()
    return any(path == resolved for path, _ in _local_link_targets(root.resolve(), source, text))


def _markdown_headings(body: str) -> Iterator[str]:
    paragraph: list[str] = []
    for raw in body.splitlines():
        line, _ = _container_content(raw)
        atx = _ATX_RE.fullmatch(line)
        if atx:
            yield _atx_heading_name(atx[2])
            paragraph.clear()
        elif paragraph and _SETEXT_RE.fullmatch(line):
            yield " ".join(paragraph)
            paragraph.clear()
        elif not line.strip() or line.startswith(("    ", "\t")):
            paragraph.clear()
        else:
            paragraph.append(line.strip())


_EMPHASIS_UNDERSCORES_RE = re.compile(r"(?<!\w)(_+)(?![_\s])(.+?)(?<![_\s])\1(?!\w)", re.DOTALL)


def _heading_text(text: str) -> str:
    parts = []
    pos = 0
    for token in _inline_tokens(text):
        parts.append(html.unescape(text[pos:token.start]))
        if token.kind == "literal":
            # Protect literal underscores from being read as emphasis.
            parts.append(token.value.replace("_", "\0"))
        elif token.kind == "link":
            parts.append(_heading_text(token.value).replace("_", "\0"))
        pos = token.end
    parts.append(html.unescape(text[pos:]))
    value = "".join(parts)
    while (unmarked := _EMPHASIS_UNDERSCORES_RE.sub(r"\2", value)) != value:
        value = unmarked
    return value.replace("\0", "_")


class _ExplicitAnchors(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.anchors: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self.anchors.update(value for name, value in attrs if name in {"id", "name"} and value)


def _markdown_anchors(text: str) -> set[str]:
    body = _markdown_body(text)
    explicit = _ExplicitAnchors()
    for block in _inline_blocks(body):
        for token in _inline_tokens(block):
            if token.kind == "html":
                explicit.feed(token.value)

    headings: set[str] = set()
    next_suffix: dict[str, int] = {}
    for heading in _markdown_headings(body):
        base = "".join(
            "-" if char == " " else char
            for char in _heading_text(heading).strip().lower()
            if char in " _-" or (
                unicodedata.category(char)[0] in "LMN"
                # Variation selectors are not visible on their own.
                and not ("\ufe00" <= char <= "\ufe0f" or "\U000e0100" <= char <= "\U000e01ef")
            )
        )
        slug = base
        suffix = next_suffix.get(base, 1)
        while slug in headings:
            slug = f"{base}-{suffix}"
            suffix += 1
        next_suffix[base] = suffix
        headings.add(slug)
    # Explicit HTML anchors do not participate in heading deduplication.
    return headings | explicit.anchors


# -- Document & Contract Checks ----------------------------------------------

DOC_TYPE_STATUSES = {
    "project-state": {"active"},
    "architecture": {"draft", "active", "deprecated"},
    "product-spec": {"draft", "active", "deprecated"},
    "operations": {"draft", "active", "deprecated"},
    "reliability": {"draft", "active", "deprecated"},
    "security": {"draft", "active", "deprecated"},
    "decision": {"proposed", "accepted", "implemented", "rejected", "superseded"},
    "plan": {"active", "blocked", "completed", "cancelled"},
    "tech-debt": {"active", "deprecated"},
}
CURRENT_OWNER_STATUSES = {"active", "blocked", "accepted", "implemented"}
HISTORICAL_STATUSES = {"completed", "cancelled", "rejected", "superseded", "deprecated"}
META_FIELDS = ("doc_type", "status", "last_reviewed")
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD)\b")
_LEGACY_COMMAND_RE = re.compile(r"^[ \t]*[-+*][ \t]+(?:Build|Test|Lint)[ \t]*:[ \t]*(.*)$", re.IGNORECASE)
# Match home paths, not repository-relative paths or variable references.
# The named script also catches nonstandard installs inside tool home directories.
_PERSONAL_SKILL_PATH_RE = re.compile(
    r"""(?<![\w./~\\$])(?:~[\\/]+|\$\{?HOME\}?[\\/]+|/root/|/(?:Users|home)/[^/\\`"'<>]+/|[A-Z]:[\\/]+Users[\\/]+[^/\\`"'<>]+[\\/]+)"""
    r"""(?:\.(?:codex|agents)[\\/]+skills(?=[\\/\s`"')\]>]|$)"""
    r"""|\.gemini[\\/]+(?:config[\\/]+)?skills(?=[\\/\s`"')\]>]|$)"""
    r"""|\.(?:codex|gemini)[\\/]+(?:[^\s`"'<>\\/]+[\\/]+)*doc_harness\.py\b)""",
    re.IGNORECASE,
)

ACTIVE_PLANS = "docs/exec-plans/active"
COMPLETED_PLANS = "docs/exec-plans/completed"
PLAN_AREAS = (ACTIVE_PLANS, COMPLETED_PLANS)
_NAVIGATION_FILENAMES = {"index.md", "readme.md", "agents.md"}

PROJECT_STATE_MAX_READABLE_CHARS = 1800
RESUME_SNAPSHOT_MAX_READABLE_CHARS = 1500

PROJECT_STATE_HEADINGS = (
    "Current phase",
    "Now",
    "Next action",
    "Blocked or awaiting",
    "Active work",
    "Environment divergence",
    "Last verified",
    "Decisions and review conditions",
)
RESUME_LABELS = (
    "Current state",
    "Next action",
    "Blocked by",
    "Awaiting",
    "Last verified",
)
VERIFICATION_LABELS = ("commit", "environment", "commands", "date")
COMPLETION_HEADINGS = (
    "Outcome",
    "Durable decisions promoted",
    "Product or architecture updates",
    "Remaining work transferred",
    "Rejected alternatives recorded",
    "Final validation",
)


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.info: list[str] = []

    def print(self) -> None:
        for label, items in (("ERROR", self.errors), ("WARN", self.warnings), ("INFO", self.info)):
            for item in items:
                print(f"{label}: {item}")
        print(
            f"SUMMARY: {len(self.errors)} error(s), "
            f"{len(self.warnings)} warning(s), {len(self.info)} info message(s)"
        )


def _placeholder_count(text: str, data: dict[str, str] | None, *, root_agents: bool = False) -> int:
    body = _markdown_body(text)
    count = sum(len(PLACEHOLDER_RE.findall(value)) for value in (data or {}).values())
    for block in _inline_blocks(body):
        if not PLACEHOLDER_RE.search(block):
            continue
        code_spans: list[tuple[int, int]] = []
        link_destinations: list[tuple[int, int]] = []
        _inline_tokens(block, code_spans=code_spans, link_destinations=link_destinations)
        skipped = sorted(
            [(start, end, True) for start, end in code_spans]
            + [(start, end, False) for start, end in link_destinations]
        )
        pos = 0
        for start, end, is_code_span in skipped:
            if start < pos:
                continue
            count += len(PLACEHOLDER_RE.findall(block, pos, start))
            if is_code_span and root_agents and _unwrap_inline_code(block[start:end]).strip() in {"TODO", "TBD"}:
                # Match a legacy scaffold command only when its entire value
                # is this span. Other code examples remain excluded.
                line_start = block.rfind("\n", 0, start) + 1
                line_end = block.find("\n", start)
                command = _LEGACY_COMMAND_RE.fullmatch(block[line_start:line_end if line_end >= 0 else None])
                if command and command[1].strip() == block[start:end]:
                    count += 1
            pos = end
        count += len(PLACEHOLDER_RE.findall(block, pos))
    return count


def check_agents(agents: Path, report: Report) -> int:
    text = agents.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    if len(lines) > 150:
        report.errors.append(f"AGENTS.md is {len(lines)} lines; keep the root map at or below 150")
    elif len(lines) > 120:
        report.warnings.append(f"AGENTS.md is {len(lines)} lines; consider moving detail into docs/")
    else:
        report.info.append(f"AGENTS.md length is {len(lines)} lines")
    for line_number, line in enumerate(lines, start=1):
        if _PERSONAL_SKILL_PATH_RE.search(line):
            report.warnings.append(
                f"AGENTS.md:{line_number}: hardcoded personal skill path; "
                "use a repository-relative path or DOC_HARNESS_SKILL_DIR"
            )
    count = _placeholder_count(text, frontmatter(text), root_agents=True)
    if count:
        report.warnings.append(f"AGENTS.md contains {count} TODO/TBD placeholder(s)")
    return count


def check_links(root: Path, paths: list[Path], report: Report) -> None:
    anchors: dict[Path, set[str]] = {}
    root_path = root.resolve()
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        for target in iter_markdown_links(text):
            local = resolve_local_link(root, path, target)
            if local is None:
                continue
            resolved, fragment = local
            if not resolved.is_relative_to(root_path):
                report.warnings.append(f"{path.relative_to(root)} links outside repository: {target}")
            elif not resolved.exists():
                report.errors.append(f"broken link in {path.relative_to(root)}: {target}")
            elif fragment and resolved.suffix.lower() == ".md" and resolved.is_file():
                if resolved not in anchors:
                    anchors[resolved] = _markdown_anchors(resolved.read_text(encoding="utf-8", errors="replace"))
                if fragment not in anchors[resolved]:
                    report.warnings.append(f"broken anchor in {path.relative_to(root)}: {target}")


def metadata_paths(root: Path, layout: Layout) -> list[Path]:
    paths: set[Path] = set()
    for relative in (
        "ARCHITECTURE.md",
        "docs/PROJECT_STATE.md",
        "docs/RELIABILITY.md",
        "docs/SECURITY.md",
        "docs/exec-plans/tech-debt-tracker.md",
    ):
        path = layout.path(relative)
        if layout.includes(relative) and path.is_file():
            paths.add(path)
    for relative in (
        "docs/design-docs",
        "docs/product-specs",
        "docs/operations",
    ):
        directory = layout.path(relative)
        if not layout.includes(relative) or not directory.is_dir():
            continue
        for path in directory.rglob("*.md"):
            if path.name.lower() not in _NAVIGATION_FILENAMES and path.is_file():
                paths.add(path)
    for area in PLAN_AREAS:
        paths.update(plan_files(root, area, layout))
    return sorted(paths)


def expected_doc_type(root: Path, path: Path, layout: Layout) -> str | None:
    relative = path.relative_to(root).as_posix()
    for role, mapped in sorted(layout.artifacts.items(), key=lambda item: -len(item[1])):
        if relative == mapped or (role in DIRECTORY_ROLES and relative.startswith(mapped + "/")):
            relative = ARTIFACT_PATHS[role] + relative[len(mapped):]
            break
    if relative == "ARCHITECTURE.md":
        return "architecture"
    if relative == "docs/PROJECT_STATE.md":
        return "project-state"
    if relative == "docs/RELIABILITY.md":
        return "reliability"
    if relative == "docs/SECURITY.md":
        return "security"
    if relative == "docs/exec-plans/tech-debt-tracker.md":
        return "tech-debt"
    if relative.startswith("docs/design-docs/"):
        return "decision"
    if relative.startswith("docs/product-specs/"):
        return "product-spec"
    if Path(relative).parent.as_posix() in PLAN_AREAS and path.name.lower() not in _NAVIGATION_FILENAMES:
        return "plan"
    if relative.startswith("docs/operations/"):
        return "operations"
    return None


def check_date(
    path: Path, root: Path, value: str, stale_days: int | None, report: Report,
    field: str = "last_reviewed",
) -> None:
    display = path.relative_to(root)
    if value in ("", "TBD", "TODO"):
        report.warnings.append(f"{display} has no verified {field} date")
        return
    if value == "Unknown":
        report.info.append(f"{display} {field} is Unknown; freshness has not been established")
        return
    try:
        if field == "observed_at" and "T" in value:
            date = dt.datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        else:
            date = dt.date.fromisoformat(value)
    except ValueError:
        report.warnings.append(f"{display} has invalid {field} date: {value}")
        return
    age = (dt.date.today() - date).days
    if age < 0:
        report.warnings.append(f"{display} has future {field} date: {value}")
    elif stale_days is not None and age > stale_days:
        report.warnings.append(f"{display} {field} is {age} days old (limit {stale_days})")


def freshness_limit(data: dict[str, str], field: str, default: int, display: Path, report: Report) -> int:
    if field not in data:
        return default
    try:
        value = int(data[field])
        if value <= 0:
            raise ValueError
    except ValueError:
        report.errors.append(f"{display} {field} must be a positive integer")
        return default
    return value


def check_freshness(
    root: Path, path: Path, data: dict[str, str], report: Report, stale_days: int, malformed: set[str],
) -> None:
    doc_type = data.get("doc_type")
    status = data.get("status")
    stall_checked = (
        status == "draft"
        or (doc_type == "plan" and status in {"active", "blocked"})
        or (doc_type == "project-state" and status == "active"
            and "work_status" not in malformed and data.get("work_status") != "idle")
        or (doc_type == "decision" and status in {"proposed", "accepted"})
    )
    stall_limit = stale_days if stall_checked and not {"doc_type", "status"} & malformed else None
    uses_progress_date = doc_type in {"plan", "project-state"}
    has_progress_date = uses_progress_date and ("updated_at" in data or "updated_at" in malformed)
    # Validate both dates when present, but use the work-state date for stall checks.
    if "last_reviewed" not in malformed:
        check_date(
            path, root, data.get("last_reviewed", ""), None if has_progress_date else stall_limit, report,
        )
    if has_progress_date and "updated_at" not in malformed:
        check_date(path, root, data["updated_at"], stall_limit, report, "updated_at")

    # An observation expires independently of the document's work or review dates.
    if "observed_at" in data or "observation_max_age_days" in data:
        observation_limit = freshness_limit(
            data, "observation_max_age_days", stale_days, path.relative_to(root), report,
        )
        if "observed_at" not in malformed:
            if status in HISTORICAL_STATUSES or {"observation_max_age_days", "status"} & malformed:
                observation_limit = None
            check_date(path, root, data.get("observed_at", ""), observation_limit, report, "observed_at")


def _is_placeholder(value: str) -> bool:
    normalized = value.strip().casefold()
    return (
        not normalized
        or normalized in {"none", "todo", "tbd", "n/a", "unknown", "not applicable"}
        or "继续开发" in value
        or "continue development" in normalized
        or bool(PLACEHOLDER_RE.search(value))
    )


def check_replacement(root: Path, path: Path, data: dict[str, str], report: Report, malformed: set[str]) -> None:
    if data.get("status") not in {"deprecated", "superseded"}:
        return
    replacement = data.get("superseded_by", "")
    display = path.relative_to(root)
    if data.get("status") == "deprecated":
        reason = data.get("deprecation_reason", "")
        if "deprecation_reason" not in malformed and _is_placeholder(reason):
            report.errors.append(f"{display} is deprecated but has no deprecation_reason")
        if not replacement:
            return
    if "superseded_by" in malformed:
        return
    if not replacement or replacement in {"TBD", "None", "Unknown", "Not applicable"}:
        report.errors.append(f"{display} is {data.get('status')} but has no superseded_by target")
        return
    target = (root / replacement).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError:
        report.errors.append(f"{display} has superseded_by outside repository: {replacement}")
        return
    if target == path.resolve():
        report.errors.append(f"{display} cannot supersede itself")
    elif not target.is_file():
        report.errors.append(f"{display} has missing superseded_by target: {replacement}")


def check_metadata(root: Path, report: Report, stale_days: int, layout: Layout) -> None:
    for path in metadata_paths(root, layout):
        text = path.read_text(encoding="utf-8", errors="replace")
        data, scalar_errors = _parse_frontmatter(text)
        display = path.relative_to(root)
        if data is None:
            report.warnings.append(f"{display} has no YAML frontmatter")
            continue
        malformed = {error.field for error in scalar_errors}
        for error in scalar_errors:
            report.errors.append(f"{display}:{error.line}: malformed frontmatter field {error.field}: {error.reason}")
        for field in META_FIELDS:
            if field not in malformed and not data.get(field):
                report.warnings.append(f"{display} is missing metadata: {field}")

        doc_type = data.get("doc_type", "")
        expected = expected_doc_type(root, path, layout)
        if "doc_type" not in malformed and expected and doc_type and doc_type != expected:
            report.errors.append(f"{display} has doc_type {doc_type}; expected {expected}")
        if "doc_type" not in malformed and doc_type and doc_type not in DOC_TYPE_STATUSES:
            report.errors.append(f"{display} has unknown doc_type: {doc_type}")
        status = data.get("status", "")
        allowed = DOC_TYPE_STATUSES.get(doc_type)
        if not {"doc_type", "status"} & malformed and allowed is not None and status not in allowed:
            report.errors.append(
                f"{display} has invalid status {status or '<missing>'} for {doc_type}; "
                f"expected one of {', '.join(sorted(allowed))}"
            )
        if (
            "owner" in data
            and status in CURRENT_OWNER_STATUSES
            and data["owner"].strip().casefold() in {"", "tbd", "todo", "unknown", "none", "not applicable"}
        ):
            report.warnings.append(f"{display} is current work or authority but owner is {data['owner'] or 'empty'}")
        check_freshness(root, path, data, report, stale_days, malformed)
        if doc_type == "project-state" and "verified_commit" not in malformed:
            commit = data.get("verified_commit", "")
            if commit == "Unknown":
                report.info.append(f"{display} verified_commit is Unknown; no verified revision claimed")
            elif _is_placeholder(commit):
                report.warnings.append(f"{display} has no verified_commit")
        check_replacement(root, path, data, report, malformed)

        if status in CURRENT_OWNER_STATUSES:
            placeholders = _placeholder_count(text, data)
            if placeholders:
                report.warnings.append(f"{display} is current but contains {placeholders} TODO/TBD placeholder(s)")


def is_placeholder_action(value: str) -> bool:
    return _is_placeholder(_unwrap_inline_code(value))


def plan_files(root: Path, area: str, layout: Layout) -> list[Path]:
    directory = layout.path(area)
    if not layout.includes(area) or not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.glob("*.md")
        if path.is_file() and path.name.lower() not in _NAVIGATION_FILENAMES
    )


def check_nested_plan_declarations(root: Path, paths: list[Path], report: Report, layout: Layout) -> None:
    for area in PLAN_AREAS:
        if not layout.includes(area):
            continue
        directory = layout.path(area)
        for path in paths:
            if path.parent == directory or not path.is_relative_to(directory):
                continue
            data = frontmatter(path.read_text(encoding="utf-8", errors="replace")) or {}
            if data.get("doc_type") == "plan":
                report.warnings.append(
                    f"{path.relative_to(root)} declares doc_type: plan; "
                    f"move it directly under {directory.relative_to(root)}/"
                )


def check_resume_snapshot(root: Path, path: Path, report: Report) -> None:
    text = path.read_text(encoding="utf-8", errors="replace")
    display = path.relative_to(root)
    snapshot = _section_slice(body_without_frontmatter(text), "Resume snapshot")
    if snapshot is None:
        report.errors.append(f"{display} is active work but has no Resume snapshot")
        return
    readable_chars = readable_char_count(snapshot)
    if readable_chars > RESUME_SNAPSHOT_MAX_READABLE_CHARS:
        report.warnings.append(
            f"{display} Resume snapshot has {readable_chars} readable characters "
            f"(limit {RESUME_SNAPSHOT_MAX_READABLE_CHARS}). Demote prior rounds to dated "
            "Progress/Discoveries/Validation entries and keep only current state and latest verification in Resume snapshot."
        )
    fields = without_fenced_code(snapshot)
    for label in RESUME_LABELS:
        if bullet_value(fields, label) is None:
            report.errors.append(f"{display} Resume snapshot is missing label: {label}")
    next_action = bullet_value(fields, "Next action")
    if next_action is not None and is_placeholder_action(next_action):
        report.errors.append(f"{display} Resume snapshot has a missing or placeholder Next action")
    data = frontmatter(text) or {}
    if data.get("status") == "blocked":
        resume = bullet_value(fields, "Resume when") or ""
        blockers = [bullet_value(fields, label) or "" for label in ("Blocked by", "Awaiting")]
        if is_placeholder_action(resume):
            report.errors.append(f"{display} blocked plan needs a Resume when condition")
        if all(is_placeholder_action(value) for value in blockers):
            report.errors.append(f"{display} blocked plan needs a blocker or waiting object")
    verification = _bullet_block(fields, "Last verified")
    for label in VERIFICATION_LABELS:
        value = field_value(verification, label)
        if value is None:
            report.errors.append(f"{display} Resume snapshot Last verified is missing: {label}")
            continue
        value = _unwrap_inline_code(value).strip()
        if value.casefold() in {"", "tbd", "todo", "none"}:
            report.warnings.append(f"{display} Resume snapshot Last verified has no value for: {label}")
        elif value == "Unknown":
            report.info.append(f"{display} Resume snapshot {label} is Unknown; evidence is incomplete")


def check_completion_notes(root: Path, path: Path, report: Report) -> None:
    text = path.read_text(encoding="utf-8", errors="replace")
    display = path.relative_to(root)
    completion = _section_slice(body_without_frontmatter(text), "Completion notes")
    if completion is None:
        report.errors.append(f"{display} is completed or cancelled but has no Completion notes")
        return
    names = {name.casefold() for name in heading_names(completion)}
    for heading in COMPLETION_HEADINGS:
        if heading.casefold() not in names:
            report.errors.append(f"{display} Completion notes is missing heading: {heading}")
            continue
        content = section_text(completion, heading)
        if content is not None and not content.strip():
            report.errors.append(f"{display} Completion notes has empty section: {heading}")


def check_plan_contracts(root: Path, report: Report, layout: Layout) -> list[Path]:
    active = plan_files(root, ACTIVE_PLANS, layout)
    completed = plan_files(root, COMPLETED_PLANS, layout)
    for path in active:
        data, scalar_errors = _parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        status = (data or {}).get("status")
        if status not in {"active", "blocked"} and not any(error.field == "status" for error in scalar_errors):
            report.errors.append(
                f"{path.relative_to(root)} is in active/ but status is {status or 'missing'}"
            )
        check_resume_snapshot(root, path, report)
    for path in completed:
        data, scalar_errors = _parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        status = (data or {}).get("status")
        if status not in {"completed", "cancelled"} and not any(error.field == "status" for error in scalar_errors):
            report.errors.append(
                f"{path.relative_to(root)} is in completed/ but status is {status or 'missing'}"
            )
        check_completion_notes(root, path, report)
    return active


def _active_work_section(text: str) -> str:
    return _section_slice(body_without_frontmatter(text), "Active work", level=2) or ""


def _check_active_plan_reachability(
    root: Path, state: Path, text: str, active_plans: list[Path], report: Report, layout: Layout
) -> None:
    repo = root.resolve()
    links = _local_link_targets(repo, state, _active_work_section(text))
    reachable = {target for target, _ in links}
    index = layout.path("docs/exec-plans/active/index.md")
    via_index = (index.resolve(), None) in links
    if via_index and index.is_file():
        index_text = index.read_text(encoding="utf-8", errors="replace")
        reachable.update(target for target, _ in _local_link_targets(repo, index, index_text))

    missing = [str(plan.relative_to(root)) for plan in active_plans if plan.resolve() not in reachable]
    if missing:
        index_display = index.relative_to(root)
        if via_index:
            detail = f"{index_display} is missing real Markdown links to those plans"
        else:
            detail = f"link to each plan directly or add a fragment-free link to {index_display} with plan links"
        report.warnings.append(
            f"{state.relative_to(root)} ## Active work has unreachable active plans: {', '.join(missing)}; {detail}"
        )


def check_project_state(root: Path, active_plans: list[Path], report: Report, layout: Layout) -> None:
    path = layout.path("docs/PROJECT_STATE.md")
    display = layout.relative("docs/PROJECT_STATE.md")
    selected = "project-state" in layout.artifacts
    if active_plans and (not selected or not path.is_file()):
        report.errors.append(f"active execution plans require {display} (select the project-state role)")
        return
    if not selected or not path.is_file():
        return

    agents = root / "AGENTS.md"
    if agents.is_file() and not _has_local_link(root, agents, path):
        report.errors.append(f"AGENTS.md does not link {display}")

    text = path.read_text(encoding="utf-8", errors="replace")
    if len(text.splitlines()) > 100:
        report.warnings.append(
            f"{display} is {len(text.splitlines())} lines; keep the state capsule at or below 100"
        )
    readable_chars = readable_char_count(text)
    if readable_chars > PROJECT_STATE_MAX_READABLE_CHARS:
        report.warnings.append(
            f"{display} has {readable_chars} readable characters (limit {PROJECT_STATE_MAX_READABLE_CHARS}). "
            "Replace superseded summaries and demote historical rounds to plans or operations records."
        )
    for heading in PROJECT_STATE_HEADINGS:
        content = section_text(text, heading)
        if content is None and heading == "Decisions and review conditions":
            content = section_text(text, "Do not reopen")  # Legacy title; retain existing documents.
        if content is None:
            report.errors.append(f"{display} is missing heading: {heading}")
        elif not content.strip():
            report.errors.append(f"{display} has empty section: {heading}")
    if active_plans:
        _check_active_plan_reachability(root, path, text, active_plans, report, layout)
    data, scalar_errors = _parse_frontmatter(text)
    if any(error.field == "work_status" for error in scalar_errors):
        return  # check_metadata reports the malformed scalar.
    work_status = (data or {}).get("work_status", "active")
    if work_status not in {"active", "waiting", "idle"}:
        report.errors.append(f"{display} has invalid work_status: {work_status}")
    next_action = section_text(text, "Next action")
    if work_status == "idle":
        if active_plans:
            report.errors.append(f"{display} cannot be idle while active or blocked plans exist")
        if _unwrap_inline_code(next_action or "").strip().casefold() != "none":
            report.errors.append(f"{display} idle state must record Next action: None")
        active_work = section_text(text, "Active work") or ""
        if _unwrap_inline_code(active_work).strip().casefold() != "none":
            report.errors.append(f"{display} idle state must record Active work: None")
    elif next_action is not None and is_placeholder_action(next_action):
        report.errors.append(f"{display} has a missing or placeholder Next action")
    if work_status in {"waiting", "idle"}:
        if is_placeholder_action(section_text(text, "Resume when") or ""):
            report.errors.append(f"{display} {work_status} state needs a Resume when condition")
    if work_status == "waiting" and is_placeholder_action(section_text(text, "Blocked or awaiting") or ""):
        report.errors.append(f"{display} waiting state needs a blocker or waiting object")


def check_decision_contracts(root: Path, report: Report, layout: Layout) -> None:
    for path in metadata_paths(root, layout):
        text = path.read_text(encoding="utf-8", errors="replace")
        data = frontmatter(text) or {}
        if data.get("doc_type") != "decision":
            continue
        if section_text(text, "Alternatives considered") is None:
            report.warnings.append(f"{path.relative_to(root)} decision has no Alternatives considered section")


def check_indexes(root: Path, report: Report, layout: Layout) -> None:
    repo = root.resolve()
    for area in (
        "docs/design-docs",
        "docs/product-specs",
        *PLAN_AREAS,
    ):
        if not layout.includes(area):
            continue
        directory = layout.path(area)
        index = directory / "index.md"
        if not directory.is_dir() or not index.is_file():
            continue
        index_text = index.read_text(encoding="utf-8", errors="replace")
        linked = {target for target, _ in _local_link_targets(repo, index, index_text)}
        for path in sorted(directory.glob("*.md")):
            if path.name.lower() in _NAVIGATION_FILENAMES or not path.is_file():
                continue
            if path.resolve() not in linked:
                report.warnings.append(
                    f"{path.relative_to(root)} is missing a real Markdown link in {index.relative_to(root)}"
                )


def audit(root: Path, strict: bool, stale_days: int) -> int:
    report = Report()
    if not root.is_dir():
        print(f"ERROR: repository root does not exist: {root}", file=sys.stderr)
        return 2

    try:
        layout = Layout.load(root)
    except (ValueError, OSError) as exc:
        print(f"ERROR: invalid {CONFIG_NAME}: {exc}", file=sys.stderr)
        return 2
    for canonical in layout.files():
        if not layout.path(canonical).is_file():
            report.errors.append(f"missing required file: {layout.relative(canonical)}")
    for canonical in layout.directories():
        if not layout.path(canonical).is_dir():
            report.errors.append(f"missing required directory: {layout.relative(canonical)}")

    agents = root / "AGENTS.md"
    placeholders = check_agents(agents, report) if agents.is_file() else 0

    paths = markdown_files(root, layout)
    check_links(root, paths, report)
    check_metadata(root, report, stale_days, layout)
    check_nested_plan_declarations(root, paths, report, layout)
    active_plans = check_plan_contracts(root, report, layout)
    check_project_state(root, active_plans, report, layout)
    check_decision_contracts(root, report, layout)
    check_indexes(root, report, layout)

    for path in paths:
        if path != agents:
            text = path.read_text(encoding="utf-8", errors="replace")
            placeholders += _placeholder_count(text, frontmatter(text))
    if placeholders:
        report.info.append(f"found {placeholders} TODO/TBD placeholder(s) requiring project knowledge")

    report.info.append(
        f"Scanned {len(paths)} Markdown files. Structural checks cover local link targets and Markdown anchors, "
        "index entries, metadata, dates, states and required sections."
    )
    report.print()
    if report.errors or (strict and report.warnings):
        return 1
    return 0


# -- CLI Entrypoint ----------------------------------------------------------

def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        description="Scaffold or audit resumable repository documentation for AI development."
    )
    sub = result.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="Create selected missing Markdown; preserve existing Markdown and persist explicit artifact selection")
    init.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root")
    init.add_argument("--with", dest="selected", action="append", choices=sorted(ARTIFACT_PATHS), help="Adopt an optional role at its default path; repeatable and saved in doc-harness.json")
    init.add_argument(
        "--with-project-state",
        action="store_true",
        help="Select project-state; link it in a new AGENTS.md, or report a required link for an existing entry",
    )
    check = sub.add_parser(
        "check", help="Audit structure, links, lifecycle, resumability, metadata, and freshness"
    )
    check.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root")
    check.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    check.add_argument(
        "--stale-days", type=int, default=90,
        help=(
            "Age limit in days for active/blocked plans, non-idle active project-state, "
            "proposed/accepted decisions, and drafts. Also the default observed_at age limit "
            "for non-historical documents without observation_max_age_days (default: 90)."
        ),
    )
    return result


def main() -> int:
    args = parser().parse_args()
    root = args.root.expanduser().resolve()
    if args.command == "init":
        try:
            return scaffold(root, args.with_project_state, args.selected)
        except (ValueError, OSError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    return audit(root, args.strict, args.stale_days)


if __name__ == "__main__":
    raise SystemExit(main())
