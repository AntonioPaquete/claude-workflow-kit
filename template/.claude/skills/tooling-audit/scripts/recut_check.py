"""Token diff for a re-cut: shows what a rewritten file lost. Read-only: prints, never writes a file.

Use it after you shorten or restructure a memory file, a note, a guide section or CLAUDE.md, with a backup of the old
version next to the new one. A rewrite that reads fine can still drop the one link, id, hash or number a later session needs.

Usage (from anywhere; `python3` where `python` is not on the PATH):
  python recut_check.py <old_backup> <new_file>
  python recut_check.py <old_backup> <new_file> --ids "TICKET-\\d+" --ids "\\b(?:vw|tbl)_[a-z0-9_]+\\b"

  --ids REGEX    a project-specific token to compare, such as ticket ids or object names (repeatable). A pattern with a capture
                 group compares the group, otherwise the whole match.
  --code-spans   also compare `backtick code spans` (commands, names and paths; noisy when the text is reworded)

Prints the bytes and line endings of both files, the frontmatter keys each one has (a lost or added key is a finding), whether
the new description is one line, and, for each token class, the tokens only the old file has (MISSING) and only the new one
has (NEW-ONLY). Classes: [[links]], dated note filenames (YYYY-MM-DD-...md), 7-8 character hashes that contain a digit, URLs,
numbers with thousands commas, versions such as v1.2, and every --ids pattern. Restore each MISSING token or say in your
report why it went. CRLF is normalised before comparing, so a CRLF file can be checked against its LF draft.

Exit codes: 0 nothing missing and the frontmatter keys are intact; 1 a token is missing or a frontmatter key was lost; 2 usage
error or an unreadable file.
"""
import argparse
import re
import sys

CLASSES = {
    "[[links]]": r"\[\[([^\]]+)\]\]",
    "dated note filenames": r"([0-9]{4}-[0-9]{2}-[0-9]{2}-[A-Za-z0-9._-]+\.md)",
    "hashes (7-8 hex with a digit)": r"\b(?=[0-9a-f]*\d)[0-9a-f]{7,8}\b",
    "URLs": r"https?://[^\s)>\]`\"']*[^\s)>\]`\"'.,;:!?]",  # a sentence-ending . , ; : ! ? is not part of the URL
    "comma numbers": r"\b\d{1,3}(?:,\d{3})+\b",
    "versions": r"\bv\d+\.\d+\b",
}
CODE_SPANS = r"`([^`\n]+)`"


def tokens(rx, text):
    return {(m.group(1) if m.re.groups else m.group(0)) for m in re.finditer(rx, text)}


def front(text):
    """The top-level keys of a leading --- block (a list, in file order), or None when the file has no frontmatter."""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end < 0:
        return None
    return re.findall(r"^([A-Za-z0-9_-]+):", text[4:end], re.M)


def read(path):
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        return raw, raw.decode("utf-8").replace("\r\n", "\n")
    except OSError as e:
        print("cannot read %s: %s" % (path, e), file=sys.stderr)
    except UnicodeDecodeError as e:
        print("%s is not valid UTF-8: %s" % (path, e), file=sys.stderr)
    sys.exit(2)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    ap = argparse.ArgumentParser(description="Show what a rewritten file lost. See the module docstring.")
    ap.add_argument("old", help="the backup of the version before the rewrite")
    ap.add_argument("new", help="the rewritten file")
    ap.add_argument("--ids", action="append", default=[], metavar="REGEX", help="a project-specific token pattern (repeatable)")
    ap.add_argument("--code-spans", action="store_true", help="also compare `backtick code spans`")
    args = ap.parse_args(argv)
    classes = dict(CLASSES)
    if args.code_spans:
        classes["code spans"] = CODE_SPANS
    for rx in args.ids:
        try:
            re.compile(rx)
        except re.error as e:
            ap.error("--ids %r is not a valid regular expression: %s" % (rx, e))
        classes["ids: " + rx] = rx

    ob, o = read(args.old)
    nb, n = read(args.new)
    problems = 0
    delta = len(nb) - len(ob)
    print("bytes old/new:", len(ob), len(nb), "delta", delta, "(%.0f%%)" % (100 * delta / len(ob)) if ob else "")
    print("LF old/new:", ob.count(b"\n"), nb.count(b"\n"), "| CR old/new:", ob.count(b"\r"), nb.count(b"\r"))

    fo, fn = front(o), front(n)
    if fo is None and fn is None:
        print("frontmatter: neither file has one")
    elif fn is None:
        problems += 1
        print("frontmatter: the new file has NONE (the old one had keys %s)" % fo)
    else:
        lost = [k for k in (fo or []) if k not in fn]
        added = [k for k in fn if k not in (fo or [])]
        if lost:
            problems += 1
        print("frontmatter keys old: %s | new: %s%s%s" % (fo, fn, " | LOST: %s" % lost if lost else "", " | added: %s" % added if added else ""))
        if "description" in fn:
            block = n[4:n.find("\n---", 4)]
            print("description is one line in the new file:", len(re.findall(r"^description:", block, re.M)) == 1)

    for label, rx in classes.items():
        so, sn = tokens(rx, o), tokens(rx, n)
        miss, add = sorted(so - sn), sorted(sn - so)
        print("\n%s: old %d, new %d, missing from new %d, new-only %d" % (label, len(so), len(sn), len(miss), len(add)))
        if miss:
            problems += 1
            print("  MISSING:", miss[:40], "(+%d more)" % (len(miss) - 40) if len(miss) > 40 else "")
        if add:
            print("  NEW-ONLY:", add[:20], "(+%d more)" % (len(add) - 20) if len(add) > 20 else "")
    print("\n%s" % ("nothing missing" if not problems else "%d finding(s): restore each MISSING token or say why it went" % problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
