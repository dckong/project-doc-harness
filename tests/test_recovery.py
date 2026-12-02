from __future__ import annotations

import json

from support import ResumableRepoTestCase, doc_harness, metadata


class RecoveryContractTests(ResumableRepoTestCase):
    def test_complete_resumable_fixture_passes_strict(self) -> None:
        result, output = self.audit()
        self.assertEqual(result, 0, output)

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

    def test_idle_state_accepts_no_next_action_with_resume_condition(self) -> None:
        self.park_project_state()
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change("docs/PROJECT_STATE.md", "A new task with explicit scope is assigned.", "Unknown")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("idle state needs a Resume when condition", output)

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

    def test_legacy_decision_heading_remains_compatible(self) -> None:
        self.change("docs/PROJECT_STATE.md", "## Decisions and review conditions", "## Do not reopen")
        result, output = self.audit()
        self.assertEqual(result, 0, output)
        self.change("docs/PROJECT_STATE.md", "## Do not reopen", "## Unrelated notes")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("missing heading: Decisions and review conditions", output)



class ProjectStateFormattingTests(ResumableRepoTestCase):
    STATE = "docs/PROJECT_STATE.md"

    def test_idle_state_accepts_single_code_spans_for_none(self) -> None:
        self.park_project_state()
        self.change(self.STATE, "## Next action\n\nNone", "## Next action\n\n`None`")
        self.change(self.STATE, "## Active work\n\nNone", "## Active work\n\n`` None ``")
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_idle_state_rejects_non_none_values_prose_and_multiple_code_spans(self) -> None:
        self.park_project_state()
        original = (self.root / self.STATE).read_text(encoding="utf-8")
        for value in ("`Unknown`", "`Not applicable`", "`None` for now", "`None` `None`"):
            with self.subTest(value=value):
                content = original
                for heading in ("Next action", "Active work"):
                    content = content.replace(f"## {heading}\n\nNone", f"## {heading}\n\n{value}")
                self.fixture.write(self.STATE, content)
                result, output = self.audit()
                self.assertEqual(result, 1)
                self.assertIn("idle state must record Next action: None", output)
                self.assertIn("idle state must record Active work: None", output)

    def test_active_and_waiting_state_reject_backtick_wrapped_placeholder_actions(self) -> None:
        self.change(self.STATE, "## Blocked or awaiting\n\nNone", "## Blocked or awaiting\n\nRelease owner approval")
        self.change(self.STATE, "## Last verified", "## Resume when\n\nThe release owner approves.\n\n## Last verified")
        original = (self.root / self.STATE).read_text(encoding="utf-8")
        action = "Run the focused API regression and record its result."
        for status in ("active", "waiting"):
            for value in ("`None`", "`Unknown`", "`` Not applicable ``", "` `"):
                with self.subTest(status=status, value=value):
                    content = original.replace(action, value).replace(
                        "status: active", f"status: active\nwork_status: {status}",
                    )
                    self.fixture.write(self.STATE, content)
                    result, output = self.audit()
                    self.assertEqual(result, 1)
                    self.assertIn("has a missing or placeholder Next action", output)

    def test_waiting_state_rejects_wrapped_blocker_and_resume_sentinels(self) -> None:
        self.change(self.STATE, "status: active", "status: active\nwork_status: waiting")
        self.change(self.STATE, "## Blocked or awaiting\n\nNone", "## Blocked or awaiting\n\n`None`")
        self.change(self.STATE, "## Last verified", "## Resume when\n\n`Unknown`\n\n## Last verified")
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("waiting state needs a blocker or waiting object", output)
        self.assertIn("waiting state needs a Resume when condition", output)

    def state_report(self) -> doc_harness.Report:
        report = doc_harness.Report()
        doc_harness.check_project_state(self.root, [], report, doc_harness.Layout.load(self.root))
        return report

    def test_agents_requires_real_local_link_not_a_matching_string(self) -> None:
        target = "docs/PROJECT_STATE.md"
        for content in (
            f"Read {target} now.",
            f"[{target}](ARCHITECTURE.md)",
            f"[Wrong file]({target}.bak)",
            f"[Remote](https://example.test/{target})",
            f"![Image]({target})",
            f"`[Example]({target})`",
            f"```md\n[Example]({target})\n```",
            f"<!-- [Commented out]({target}) -->",
            f"---\nexample: [Example]({target})\n---\n# Guide",
        ):
            with self.subTest(content=content):
                self.fixture.write("AGENTS.md", content + "\n")
                self.assertEqual(self.state_report().errors, [f"AGENTS.md does not link {target}"])

    def test_agents_link_resolves_path_independently_of_fragment_validation(self) -> None:
        for target in (
            "./docs/%50ROJECT%5FSTATE.md",
            "/docs/./%50ROJECT_STATE.md#next-action",
            "docs/%50ROJECT_STATE.md?view=current#next-action",
        ):
            with self.subTest(target=target):
                self.fixture.write("AGENTS.md", f"[Current state]({target})\n")
                result, output = self.audit()
                self.assertEqual(result, 0, output)

        self.fixture.write("AGENTS.md", "[Current state](docs/%50ROJECT_STATE.md#nonexistent)\n")
        self.assertEqual(self.state_report().errors, [])
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("#nonexistent", output)
        self.assertIn("0 error(s), 1 warning(s)", output)


class ResumeSnapshotFormattingTests(ResumableRepoTestCase):
    PLAN = "docs/exec-plans/active/example.md"
    ACTION = "Run the focused API regression and record its result."

    def snapshot_report(self) -> doc_harness.Report:
        report = doc_harness.Report()
        doc_harness.check_resume_snapshot(self.root, self.root / self.PLAN, report)
        return report

    def test_next_action_checks_wrapped_sentinels_but_accepts_command_prose(self) -> None:
        original = (self.root / self.PLAN).read_text(encoding="utf-8")
        for value in ("`None`", "`Unknown`", "`Not applicable`", "`TBD`", "`TODO`", "` `"):
            with self.subTest(value=value):
                self.fixture.write(self.PLAN, original.replace(self.ACTION, value))
                self.assertEqual(self.snapshot_report().errors, [
                    f"{self.PLAN} Resume snapshot has a missing or placeholder Next action",
                ])

        self.fixture.write(self.PLAN, original.replace(self.ACTION, "Run `pytest` then inspect `report.json`."))
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_blocked_plan_checks_wrapped_blocked_by_awaiting_and_resume_when(self) -> None:
        original = (self.root / self.PLAN).read_text(encoding="utf-8").replace("status: active", "status: blocked")
        for blocked_by, awaiting, resume, missing in (
            ("`None`", "`Not applicable`", "`Unknown`", ("a Resume when condition", "a blocker or waiting object")),
            ("`TODO`", "`TBD`", "`None`", ("a Resume when condition", "a blocker or waiting object")),
            ("`TBD`", "`TODO`", "`` TBD ``", ("a Resume when condition", "a blocker or waiting object")),
            ("`None`", "`Unknown`", "Maintainer approves.", ("a blocker or waiting object",)),
            ("`None`", "Maintainer approval", "`` Not applicable ``", ("a Resume when condition",)),
            ("Maintainer approval", "`None`", "Maintainer approves.", ()),
            ("`None`", "Maintainer approval", "Maintainer approves.", ()),
        ):
            with self.subTest(blocked_by=blocked_by, awaiting=awaiting, resume=resume):
                content = original.replace("- Blocked by: None", f"- Blocked by: {blocked_by}").replace(
                    "- Awaiting: None", f"- Awaiting: {awaiting}\n- Resume when: {resume}",
                )
                self.fixture.write(self.PLAN, content)
                self.assertEqual(self.snapshot_report().errors, [
                    f"{self.PLAN} blocked plan needs {item}" for item in missing
                ])

    def test_all_verification_subfields_check_inline_code_sentinels(self) -> None:
        original = (self.root / self.PLAN).read_text(encoding="utf-8")
        start = original.index("  - commit:")
        end = original.index("\n\n## Context", start)
        labels = ("commit", "environment", "commands", "date")
        for value in ("", "` `", "`TBD`", "`` TODO ``", "`None`", "`Unknown`"):
            with self.subTest(value=value):
                fields = "\n".join(f"  - {label}: {value}" for label in labels)
                self.fixture.write(self.PLAN, original[:start] + fields + original[end:])
                report = self.snapshot_report()
                self.assertEqual(report.errors, [])
                if value == "`Unknown`":
                    self.assertEqual(report.warnings, [])
                    self.assertEqual(report.info, [
                        f"{self.PLAN} Resume snapshot {label} is Unknown; evidence is incomplete" for label in labels
                    ])
                else:
                    self.assertEqual(report.warnings, [
                        f"{self.PLAN} Resume snapshot Last verified has no value for: {label}" for label in labels
                    ])
                    self.assertEqual(report.info, [])

    def test_verification_reads_real_children_after_a_fence_not_its_example_values(self) -> None:
        self.change(self.PLAN, "- Last verified:\n", (
            "- Last verified:\n"
            "  ```md\n  - commit: Unknown\n  - environment: Unknown\n"
            "  - commands: Unknown\n  - date: Unknown\n  ```\n"
        ))
        self.change(self.PLAN, "  - commands: python3 -m unittest", "  commands: `python3 -m unittest`")
        report = self.snapshot_report()
        self.assertEqual((report.errors, report.warnings, report.info), ([], [], []))

    def test_verification_cannot_use_fields_before_or_after_last_verified(self) -> None:
        self.change(
            self.PLAN, "- Last verified:\n  - commit: abc123",
            "- Other evidence:\n  - commit: abc123\n- Last verified:\n"
            "- environment: local\n- Separate evidence:",
        )
        self.change(self.PLAN, "  - environment: local\n", "")
        report = self.snapshot_report()
        self.assertEqual(report.errors, [
            f"{self.PLAN} Resume snapshot Last verified is missing: {label}"
            for label in ("commit", "environment", "commands", "date")
        ])

    def test_snapshot_fields_inside_fences_neither_shadow_nor_truncate_real_fields(self) -> None:
        self.change(self.PLAN, "- Next action:", (
            "~~~~md\n- Next action: None\n- Last verified:\n  - commit: Unknown\n"
            "## Not an actual section\n~~~~\n\n- Next action:"
        ))
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_fenced_bullets_do_not_satisfy_required_snapshot_fields(self) -> None:
        self.change(self.PLAN, "- Current state:", "```md\n- Current state:")
        self.change(self.PLAN, "\n\n## Context", "\n```\n\n## Context")
        report = self.snapshot_report()
        for label in ("Current state", "Next action", "Blocked by", "Awaiting", "Last verified"):
            self.assertIn(f"{self.PLAN} Resume snapshot is missing label: {label}", report.errors)
        for label in ("commit", "environment", "commands", "date"):
            self.assertIn(f"{self.PLAN} Resume snapshot Last verified is missing: {label}", report.errors)

    def test_fenced_output_still_counts_toward_snapshot_size(self) -> None:
        self.change(self.PLAN, "## Context", "```text\n" + "验" * 1501 + "\n```\n\n## Context")
        report = self.snapshot_report()
        self.assertEqual(report.errors, [])
        self.assertEqual(len(report.warnings), 1, report.warnings)
        self.assertIn("Resume snapshot has", report.warnings[0])
        self.assertIn("readable characters (limit 1500)", report.warnings[0])

    def test_thematic_breaks_do_not_hide_snapshot_content_from_size_check(self) -> None:
        self.change(self.PLAN, "## Resume snapshot\n\n", (
            "## Resume snapshot\n\n---\n\n" + "验" * 1501 + "\n\n---\n\n"
        ))
        report = self.snapshot_report()
        self.assertEqual(report.errors, [])
        self.assertEqual(len(report.warnings), 1, report.warnings)
        self.assertIn("readable characters (limit 1500)", report.warnings[0])


class FencedStructuralContractTests(ResumableRepoTestCase):
    COMPLETED = "docs/exec-plans/completed/example.md"

    def closure_report(self, content: str) -> doc_harness.Report:
        path = self.write(self.COMPLETED, content)
        report = doc_harness.Report()
        doc_harness.check_completion_notes(self.root, path, report)
        return report

    def test_fenced_completion_header_does_not_count(self) -> None:
        report = self.closure_report("```md\n## Completion notes\n### Outcome\nNone\n```\n")
        self.assertEqual(report.errors, [
            f"{self.COMPLETED} is completed or cancelled but has no Completion notes",
        ])

    def test_fenced_example_cannot_supply_completion_subheading(self) -> None:
        headings = (
            "Outcome", "Durable decisions promoted", "Product or architecture updates",
            "Remaining work transferred", "Rejected alternatives recorded",
        )
        body = "".join(f"### {heading}\n\nNone\n\n" for heading in headings)
        report = self.closure_report("## Completion notes\n\n" + body + "~~~md\n### Final validation\nExample\n~~~\n")
        self.assertEqual(report.errors, [
            f"{self.COMPLETED} Completion notes is missing heading: Final validation",
        ])

    def test_completion_subsection_can_contain_only_fenced_command_and_output(self) -> None:
        body = "".join(f"### {heading}\n\nNone\n\n" for heading in doc_harness.COMPLETION_HEADINGS[:-1])
        report = self.closure_report(
            "## Completion notes\n\n" + body +
            "### Final validation\n\n```shell\n# comment\npython3 -m unittest\n```\n\n"
            "~~~text\nAll checks passed\n~~~\n",
        )
        self.assertEqual(report.errors, [])

    def test_thematic_breaks_do_not_hide_completion_headings(self) -> None:
        body = "".join(f"### {heading}\n\nNone\n\n" for heading in doc_harness.COMPLETION_HEADINGS)
        report = self.closure_report("## Completion notes\n\n---\n\n" + body + "---\n")
        self.assertEqual(report.errors, [])

    def test_fenced_alternatives_heading_does_not_satisfy_decision_contract(self) -> None:
        self.change(
            "docs/design-docs/example.md", "## Alternatives considered\n\nDuplicating ownership was rejected.",
            "```md\n## Alternatives considered\n\nNot a real decision section.\n```",
        )
        result, output = self.audit()
        self.assertEqual(result, 1)
        self.assertIn("0 error(s), 1 warning(s)", output)
        self.assertIn("decision has no Alternatives considered section", output)


class ActiveWorkReachabilityTests(ResumableRepoTestCase):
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

    def test_reachability_requires_a_real_h2_active_work_heading(self) -> None:
        for marks in ("#", "###"):
            with self.subTest(marks=marks):
                self.change(self.STATE, "## Active work", f"{marks} Active work")
                result, output = self.audit()
                self.assertEqual(result, 1)
                self.assertIn("## Active work has unreachable active plans", output)
                self.change(self.STATE, f"{marks} Active work", "## Active work")

    def test_thematic_breaks_in_active_work_do_not_hide_a_plan_link(self) -> None:
        self.set_active_work("---\n\n[Example plan](exec-plans/active/example.md)\n\n---")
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
        self.assert_strict_warnings(
            f"{self.STATE} ## Active work has unreachable active plans: {self.ACTIVE}/example.md; "
            f"{self.ACTIVE}/index.md is missing real Markdown links to those plans",
            f"{self.ACTIVE}/example.md is missing a real Markdown link in {self.ACTIVE}/index.md",
        )

    def test_reachability_can_mix_direct_and_index_links(self) -> None:
        self.copy_plan("blocked", blocked=True)
        self.set_active_work(
            "[Priority plan](exec-plans/active/example.md#resume-snapshot)\n"
            "[Other active plans](exec-plans/active/index.md)"
        )
        self.fixture.write(
            f"{self.ACTIVE}/index.md", "[Example](example.md)\n\n[Blocked](blocked.md)\n",
        )
        result, output = self.audit()
        self.assertEqual(result, 0, output)

    def test_nested_markdown_is_checked_for_links_but_is_not_a_plan(self) -> None:
        notes = self.write(f"{self.ACTIVE}/supplemental/notes.md", "# Active supporting notes\n")
        other = "docs/exec-plans/completed/supplemental/notes.md"
        self.write(other, metadata("operations", "active") + "# Completed supporting notes\n")
        result, output = self.audit()
        self.assertEqual(result, 0, output)

        notes.write_text("# Active supporting notes\n\n[Missing](missing.md)\n", encoding="utf-8")
        result, output = self.audit(strict=False)
        self.assertEqual(result, 1, output)
        self.assertIn("1 error(s), 0 warning(s)", output)
        self.assertIn(f"broken link in {self.ACTIVE}/supplemental/notes.md: missing.md", output)

    def test_nested_declared_plans_warn_to_move_directly_under_the_plan_area(self) -> None:
        self.copy_plan("supplemental/nested")
        completed = "docs/exec-plans/completed"
        self.write(f"{completed}/supplemental/nested.md", "---\ndoc_type: 'plan' # archived\n---\n# Notes\n")
        self.assert_strict_warnings(*(
            f"{area}/supplemental/nested.md declares doc_type: plan; move it directly under {area}/"
            for area in (self.ACTIVE, completed)
        ))
        self.assertEqual(self.audit(strict=False)[0], 0)

    def test_metadata_and_plan_discovery_agree_on_direct_plan_files(self) -> None:
        areas = (self.ACTIVE, "docs/exec-plans/completed")
        for area in areas:
            for helper in ("README.md", "AGENTS.md", "supplemental/plan.md"):
                self.write(f"{area}/{helper}", "# Helper\n")
            (self.root / area / "directory.md").mkdir()
        self.write(f"{areas[1]}/example.md", "# Completed plan\n")

        layout = doc_harness.Layout.load(self.root)
        metadata_paths = doc_harness.metadata_paths(self.root, layout)
        for area in areas:
            with self.subTest(area=area):
                top_level = self.root / area / "example.md"
                self.assertEqual(doc_harness.plan_files(self.root, area, layout), [top_level])
                self.assertEqual(
                    [path for path in metadata_paths if path.is_relative_to(self.root / area)],
                    [top_level],
                )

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
