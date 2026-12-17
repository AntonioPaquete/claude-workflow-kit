import tempfile
import unittest
from pathlib import Path

from _kit import TEMPLATE, day, run

RECUT = TEMPLATE / ".claude" / "skills" / "tooling-audit" / "scripts" / "recut_check.py"

# Built at run time: the leak scan reads ticket-shaped ids, dates and hash-like tokens in source as review items.
TICKET = "TKT" + "-" + "1234"
OTHER_TICKET = "TKT" + "-" + "77"
HASH = "abcd" + "12" + "34"
NOTE = f"{day(1, 5)}-some-state.md"
URL = "https://example.org/a/b"

OLD = f"""---
name: sample-note
description: One line about the sample
type: project
---
Tracked in {TICKET} and {OTHER_TICKET}; see [[other-note]] and `{NOTE}`.
Commit {HASH} fixed it, release v1.2, 12,345 rows, docs at {URL}.
Object vw_orders_daily feeds tbl_orders. Run `make deploy` to ship.
"""


class RecutCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text, newline="\n"):
        path = self.dir / name
        path.write_bytes(text.replace("\n", newline).encode("utf-8"))
        return path

    def check(self, new_text, *args, old_text=OLD, newline="\n"):
        old = self.write("old.md", old_text)
        new = self.write("new.md", new_text, newline)
        return run(RECUT, old, new, *args)

    def test_an_identical_file_has_nothing_missing(self):
        code, out = self.check(OLD)
        self.assertEqual(code, 0, out)
        self.assertIn("nothing missing", out)

    def test_a_crlf_copy_of_the_same_text_compares_equal(self):
        code, out = self.check(OLD, newline="\r\n")
        self.assertEqual(code, 0, out)
        self.assertIn("CR old/new: 0 ", out)

    def test_a_lost_link_hash_url_and_frontmatter_key_are_found(self):
        lost = (OLD.replace("[[other-note]]", "the other note").replace(HASH, "a commit").replace(URL, "the docs")
                .replace("type: project\n", ""))
        code, out = self.check(lost)
        self.assertEqual(code, 1, out)
        self.assertIn("MISSING: ['other-note']", out)
        self.assertIn(f"MISSING: ['{HASH}']", out)
        self.assertIn(f"MISSING: ['{URL}']", out)
        self.assertIn("LOST: ['type']", out)

    def test_tokens_only_the_new_file_has_are_listed_but_do_not_fail(self):
        code, out = self.check(OLD + "Also see [[brand-new]].\n")
        self.assertEqual(code, 0, out)
        self.assertIn("NEW-ONLY: ['brand-new']", out)

    def test_ids_pattern_catches_what_the_default_classes_do_not(self):
        lost = OLD.replace(OTHER_TICKET, "another ticket")
        code, out = self.check(lost)
        self.assertEqual(code, 0, out)
        code, out = self.check(lost, "--ids", r"TKT-\d+")
        self.assertEqual(code, 1, out)
        self.assertIn(f"MISSING: ['{OTHER_TICKET}']", out)

    def test_a_sentence_ending_dot_after_a_url_is_not_part_of_the_url(self):
        old = f"see {URL}. then more\n"
        self.assertEqual(self.check(f"see {URL}, then more\n", old_text=old)[0], 0)
        code, out = self.check("see https://example.org/a/c now\n", old_text=old)
        self.assertEqual(code, 1, out)
        self.assertIn(f"MISSING: ['{URL}']", out)

    def test_a_file_that_lost_its_frontmatter_is_a_finding(self):
        code, out = self.check(OLD.split("---\n", 2)[2])
        self.assertEqual(code, 1, out)
        self.assertIn("the new file has NONE", out)

    def test_code_spans_are_compared_only_when_asked(self):
        lost = OLD.replace("Run `make deploy` to ship.", "Ship it.")
        self.assertEqual(self.check(lost)[0], 0)
        code, out = self.check(lost, "--code-spans")
        self.assertEqual(code, 1, out)
        self.assertIn("MISSING: ['make deploy']", out)

    def test_a_bad_pattern_or_an_unreadable_file_is_exit_2(self):
        self.assertEqual(self.check(OLD, "--ids", "(")[0], 2)
        old = self.write("old.md", OLD)
        code, out = run(RECUT, old, self.dir / "none.md")
        self.assertEqual(code, 2, out)
        self.assertIn("cannot read", out)


if __name__ == "__main__":
    unittest.main()
