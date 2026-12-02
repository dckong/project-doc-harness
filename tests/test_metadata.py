from __future__ import annotations

import datetime as dt

from support import ResumableRepoTestCase, doc_harness, metadata


class MetadataAndLifecycleTests(ResumableRepoTestCase):
    def old_metadata(self, doc_type: str, status: str, extra: str = "") -> str:
        old = (dt.date.today() - dt.timedelta(days=120)).isoformat()
        return metadata(doc_type, status, extra).replace(dt.date.today().isoformat(), old)

    def test_required_metadata_fields_are_reported_when_missing(self) -> None:
        self.fixture.write("ARCHITECTURE.md", "---\nsummary: Architecture map\n---\n# System\n")
        self.assert_strict_warnings(
            "ARCHITECTURE.md is missing metadata: doc_type",
            "ARCHITECTURE.md is missing metadata: status",
            "ARCHITECTURE.md is missing metadata: last_reviewed",
            "ARCHITECTURE.md has no verified last_reviewed date",
        )

    def test_doc_type_matches_artifact_and_status_belongs_to_doc_type(self) -> None:
        for kind, status, expected in (
            ("plan", "active", "has doc_type plan; expected architecture"),
            ("invalid", "active", "has unknown doc_type: invalid"),
            ("architecture", "implemented", "has invalid status implemented for architecture"),
            ("architecture", "`active`", "has invalid status `active` for architecture"),
        ):
            with self.subTest(kind=kind, status=status):
                self.fixture.write("ARCHITECTURE.md", metadata(kind, status) + "# System\n")
                result, output = self.audit(strict=False)
                self.assertEqual(result, 1, output)
                self.assertIn(expected, output)

    def test_quoted_fields_with_inline_comments_pass_metadata_checks(self) -> None:
        today = dt.date.today().isoformat()
        self.write(
            "ARCHITECTURE.md",
            "---\n"
            "doc_type: 'architecture' # TODO is an example\n"
            'status: "active" # TBD is an example\n'
            f"last_reviewed: '{today}' # verified\n"
            "# Comment with a colon: TODO TBD\n"
            "source: https://example.test:8443/guide#source # reference\n"
            "---\n# System\n\nUse `TODO` and `TBD` as examples.\n",
        )
        output = self.assert_strict_warnings()
        self.assertNotIn("TODO/TBD placeholder(s)", output)

    def test_unchecked_frontmatter_fields_with_yaml_quoting_do_not_error(self) -> None:
        today = dt.date.today().isoformat()
        self.write(
            "ARCHITECTURE.md",
            "---\n"
            "doc_type: architecture\n"
            "status: active\n"
            f"last_reviewed: {today}\n"
            'title: "He said \\"hi\\""\n'
            "summary: 'it''s fine'\n"
            "---\n# System\n",
        )
        self.assert_strict_warnings()

    def test_malformed_scalar_errors_identify_line_and_field_without_cascading(self) -> None:
        today = dt.date.today().isoformat()
        fields = {
            "doc_type": "architecture",
            "status": "active",
            "last_reviewed": today,
        }
        for field, malformed, reason, line in (
            ("doc_type", '"architecture', "unclosed double quote", 2),
            ("status", "'active' trailing text", "after the closing quote", 3),
            ("last_reviewed", f"'{today}", "unclosed single quote", 4),
            ("last_reviewed", f'"{today}"#not-a-comment', "after the closing quote", 4),
            ("last_reviewed", '"' + today + r'\"', "escaped double quotes are not supported", 4),
        ):
            with self.subTest(field=field, malformed=malformed):
                values = dict(fields, **{field: malformed})
                header = "\n".join(f"{key}: {value}" for key, value in values.items())
                self.write("ARCHITECTURE.md", f"---\n{header}\n---\n\n# System\n")
                result, output = self.audit(strict=False)
                self.assertEqual(result, 1, output)
                self.assertIn("1 error(s), 0 warning(s)", output)
                self.assertRegex(output, rf"(?m)^ERROR: ARCHITECTURE\.md:{line}: .*{field}.*{reason}")

    def test_current_placeholders_include_parsed_scalar_values_and_prose_only(self) -> None:
        self.write(
            "ARCHITECTURE.md",
            metadata("architecture", "active", (
                'summary: "Resolve TODO # and TBD" # TODO is an example\n'
                "# Note: TBD is an example\n"
            )) + "# Guide\n\n"
            "TODO, real prose. `TBD` and `` TODO `` are code examples.\n\n"
            r"Escaped opening tick is prose: \`TBD." "\n\n"
            "~~~example\nTODO TBD\n~~~\n",
        )
        output = self.assert_strict_warnings("ARCHITECTURE.md is current but contains 4 TODO/TBD placeholder(s)")
        self.assertIn("INFO: found 4 TODO/TBD placeholder(s)", output)
        self.assertEqual(self.audit(strict=False)[0], 0)

    def test_historical_placeholders_are_informational_only(self) -> None:
        self.write(
            "ARCHITECTURE.md",
            metadata("architecture", "deprecated", "deprecation_reason: Permanently retired\n")
            + "# Archived system\n\nTODO was never implemented.\n",
        )
        output = self.assert_strict_warnings()
        self.assertIn("INFO: found 1 TODO/TBD placeholder(s)", output)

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
