from __future__ import annotations

import unittest

from support import TemporaryRepoTestCase, doc_harness


class FrontmatterTests(unittest.TestCase):
    def test_shared_splitter_preserves_scalar_text_and_normalizes_crlf(self) -> None:
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                source = newline.join((
                    "---", "status: `active`", "url: https://example.test/", "---",
                    "", "# Body", "Text.", "",
                ))
                self.assertEqual(doc_harness.frontmatter(source), {
                    "status": "`active`", "url": "https://example.test/",
                })
                self.assertEqual(doc_harness.body_without_frontmatter(source), "\n# Body\nText.\n")

    def test_scalar_quotes_and_comments_preserve_hashes_fragments_and_colons(self) -> None:
        source = (
            "---\n"
            "# Ignored comment: not a field\n"
            "doc_type: 'architecture' # doc type\n"
            'summary: "a # b: c"\t# comment\n'
            "url: https://example.test:8443/a#fragment # note\n"
            "tag: # comment only\n"
            "literal:#TODO\n"
            "---\n# Title\n"
        )
        self.assertEqual(doc_harness.frontmatter(source), {
            "doc_type": "architecture",
            "summary": "a # b: c",
            "url": "https://example.test:8443/a#fragment",
            "tag": "",
            "literal": "#TODO",
        })

    def test_closing_delimiter_at_eof_with_or_without_metadata(self) -> None:
        for source, expected in (
            ("---\nstatus: active\n---", {"status": "active"}),
            ("---\r\nstatus: active\r\n---", {"status": "active"}),
            ("---\n---", {}),
            ("---\r\n---", {}),
        ):
            with self.subTest(source=source):
                self.assertEqual(doc_harness.frontmatter(source), expected)
                self.assertEqual(doc_harness.body_without_frontmatter(source), "")
                self.assertEqual(doc_harness.readable_char_count(source), 0)

    def test_unclosed_or_noninitial_frontmatter_is_not_removed(self) -> None:
        for source in ("---\r\nstatus: active\r\n# Body", "# Body\r\n---\r\nkey: value\r\n---"):
            with self.subTest(source=source):
                self.assertIsNone(doc_harness.frontmatter(source))
                self.assertEqual(doc_harness.body_without_frontmatter(source), source.replace("\r\n", "\n"))

    def test_utf8_bom_before_frontmatter_is_stripped(self) -> None:
        source = "\ufeff---\r\ndoc_type: architecture\r\nstatus: active\r\n---\r\n# Body\r\n"
        self.assertEqual(doc_harness.frontmatter(source), {"doc_type": "architecture", "status": "active"})
        self.assertEqual(doc_harness.body_without_frontmatter(source), "# Body\n")


class InlineCodeSpanTests(unittest.TestCase):
    def test_placeholder_scanner_counts_only_prose_outside_valid_code_spans(self) -> None:
        for source, expected in (
            (r"\`TODO\` and TBD", 2),
            (r"\``TODO` and TBD", 1),
            (r"`TODO\` and TBD", 1),
            (r"\\`TODO` and TBD", 1),
            ("[Code `TODO`](a.md) and TBD", 1),
            ("[guide](docs/TODO.md) and ![chart](img/TBD.png)", 0),
            ("[TODO list](docs/TODO.md)", 1),
            ("[`TODO` list](docs/TODO.md \"TBD title\")", 0),
            ("This `is\nTODO` then TBD", 1),
            ("# Unclosed `\nTODO`", 1),
            ("Unclosed `\n---\nTODO`", 1),
            ("`TODO\n\nTBD`", 2),
            ("``TODO` and TBD", 2),
            ("```md\nTODO and TBD\n```\n\nTODO", 1),
        ):
            with self.subTest(source=source):
                self.assertEqual(doc_harness._placeholder_count(source, None), expected)

    def test_unwraps_only_the_whole_code_span_and_normalizes_its_contents(self) -> None:
        for source, expected in (
            ("  `None`\t", "None"),
            ("`` Unknown ``", "Unknown"),
            ("``one ` two``", "one ` two"),
            ("`one `` two`", "one `` two"),
            ("`  two  `", " two "),
            ("`only trailing `", "only trailing "),
            ("` only leading`", " only leading"),
            ("`   `", "   "),
            ("`\ttext\t`", "\ttext\t"),
            ("`one\r\ntwo\nthree\rfour`", "one two three four"),
            (r"`one \ two`", r"one \ two"),
        ):
            with self.subTest(source=source):
                self.assertEqual(doc_harness._unwrap_inline_code(source), expected)

    def test_leaves_prose_multiple_spans_and_invalid_delimiters_unchanged(self) -> None:
        for source in (
            "Run `pytest` now", "  Run `pytest` now  ", "`one` `two`", "`one` and `two`",
            "``one`", "`one``", "`one", "``", r"\`one`", "``one `` two``",
        ):
            with self.subTest(source=source):
                self.assertEqual(doc_harness._unwrap_inline_code(source), source)


class SectionExtractionTests(unittest.TestCase):
    def test_heading_discovery_skips_frontmatter_and_fenced_examples(self) -> None:
        content = (
            "~~~md\n# comment\n## Unrelated\n## Target\n~~~\n\n"
            "实际内容\n\n### Child\nChild content.\n\n"
            "````sh\n## Also code\n```\n# Still code\n````\n"
        )
        source = (
            "---\n# Metadata-only heading\n~~~\n---\n"
            "# Title\n\n```md\n## Target\nWrong body\n```\n\n"
            "## Target ##\n\n" + content + "\n## Following\nNot part of Target.\n"
        )
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                text = source.replace("\n", newline)
                self.assertEqual(doc_harness.heading_names(text), ["Title", "Target", "Child", "Following"])
                self.assertEqual(doc_harness.section_text(text, "target"), content.strip())
                self.assertIsNone(doc_harness.section_text(text, "Metadata-only heading"))
                self.assertIsNone(doc_harness.section_text(text, "Unrelated"))

    def test_unclosed_fence_masks_headings_through_eof_but_is_returned_in_body(self) -> None:
        content = "```sh\npytest -q\n# comment\n## Not a real section"
        text = "## Final validation\n\n" + content
        self.assertEqual(doc_harness.heading_names(text), ["Final validation"])
        self.assertEqual(doc_harness.section_text(text, "Final validation"), content)

    def test_unclosed_fence_in_blockquote_stops_masking_at_container_end(self) -> None:
        quoted = "> ```md\n> ## Not a real section"
        text = f"## Commands\n\n{quoted}\n\n## Notes\n\nReal notes."
        self.assertEqual(doc_harness.heading_names(text), ["Commands", "Notes"])
        self.assertEqual(doc_harness.section_text(text, "Commands"), quoted)
        self.assertEqual(doc_harness.section_text(text, "Notes"), "Real notes.")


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

    def test_keeps_atx_like_fenced_command_content(self) -> None:
        text = "## Final validation\n\n```sh\n# actual command comment\npytest -q\n```"
        self.assertEqual(doc_harness.readable_char_count(text), len("```sh#actualcommandcommentpytest-q```"))


class MarkdownLinkTests(TemporaryRepoTestCase):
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

    def test_unclosed_fence_in_blockquote_does_not_hide_later_links(self) -> None:
        report = self.links(
            "> ```md\n> [Quoted example](ignored.md)\n\n[Real link](checked-after-quote.md)\n"
        )
        self.assertEqual(len(report.errors), 1, report.errors)
        self.assertIn("checked-after-quote.md", report.errors[0])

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

    def test_crlf_frontmatter_examples_do_not_affect_real_links_or_anchors(self) -> None:
        self.write("guide/headings.md", "---\r\n# False anchor\r\n~~~md\r\n---\r\n# Actual anchor\r\n")
        report = self.links(
            "---\r\nexample: [Ignored](missing.md)\r\n~~~md\r\n---\r\n"
            "[Real](headings.md#actual-anchor)\r\n[False](headings.md#false-anchor)\r\n"
        )
        self.assertEqual(report.errors, [])
        self.assertEqual(len(report.warnings), 1, report.warnings)
        self.assertIn("#false-anchor", report.warnings[0])

    def test_existing_non_markdown_file_fragments_are_not_validated(self) -> None:
        self.write("guide/worker.py", "# Only a comment\n")
        report = self.links("[Code lines](worker.py#L10-L20)\n")
        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, [])
