#!/usr/bin/env python3
"""Scan a folder, and optionally its git history, for material that must not leave it. Read-only.

  python scripts/leak_scan.py [path] [--terms FILE] [--strict] [--git] [--publish]
                              [--allow-email TEXT] [--allow-handle NAME] [--allow-auto NAME] [--no-terms]

path           folder to scan (default: the kit this script lives in)
--terms        your terms file, one term per line ('#' starts a comment): clients, companies, colleagues,
               projects, internal hosts. Default: ~/.claude-kit-terms.txt. Keep it OUTSIDE the kit and every
               project. A missing or empty terms file is an error (exit 2): without it, names aren't checked.
--no-terms     run without terms anyway (patterns and your own user and host name only)
--strict       treat REVIEW findings as failures too
--git          also check git metadata when the folder is a repository: the effective commit identity, every
               commit's author, committer and message, every change in the whole history, and the remotes
--publish      --strict plus --git: the full check to run before anything is pushed
--allow-email  accept this email (or a part of it) in git metadata; GitHub noreply addresses are always
               accepted, including noreply@github.com, the committer of merges made on the website
--allow-handle accept this GitHub handle in git metadata (identity, author, committer, remote URLs), even where
               it contains a listed term such as your own name. A name that is the handle with spaces, accents
               or other capitals (a profile name such as "Jane Doe" for JaneDoe) counts as the handle. In commit
               messages the handle is accepted only as an owner path ("JaneDoe/repo"), as GitHub writes it in
               merge messages. Files and history changes get the full check, and a longer variant still fails.
--allow-auto   don't treat this automatic value (your user, folder, host or domain name) as a term, for a
               machine whose name is an ordinary word. Generic parts such as "laptop" or "desktop" in a
               default Windows host name are skipped without it.

Terms match ignoring case and accents: the term "acmecorp" also matches "Acme-Corp", "Acme Corp" and
"a c m e c o r p". Terms shorter than eight characters only ignore - _ . between characters (so common
words never match across a space); list spaced variants such as "acme corp" as separate terms. Also
checked automatically: your OS user name, home folder, host and domain, everywhere including git metadata.

Besides terms, it looks for secrets, emails, UNC and home-folder paths, cloud hostnames,
UUIDs, and (as REVIEW findings) dates, ticket-style ids, id-shaped tokens, long hex strings and IP addresses. Binary files
are reported, searched for your terms, and archives (docx, xlsx, zip ...) are opened.

Exit code: 0 clean, 1 failures (or any finding with --strict), 2 error.
"""
import argparse
import getpass
import os
import re
import shlex
import socket
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path

DEFAULT_TERMS = Path.home() / ".claude-kit-terms.txt"
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv"}
MAX_BYTES = 2_000_000
ARCHIVE_SUFFIXES = {".zip", ".docx", ".xlsx", ".xlsm", ".pptx", ".jar", ".whl"}
SAFE_EMAIL_DOMAINS = {"example.com", "example.org", "example.net"}
SAFE_PREFIXES = {"SHA", "UTF", "ISO", "RFC", "CVE", "PEP", "MD", "TLS", "AES", "RSA"}
SAFE_IPS = {"127.0.0.1", "0.0.0.0"}
NOREPLY = "@users.noreply.github.com"
# Addresses that identify nobody: GitHub commits merges made on its website as noreply@github.com.
SAFE_EMAILS = {"noreply@github.com"}
# Parts of default machine names that identify nobody (LAPTOP-AB12CD, DESKTOP-..., WORKGROUP).
GENERIC_NAME_PARTS = {"laptop", "desktop", "localhost", "workgroup", "macbook", "admin", "users", "local"}
GIT = os.environ.get("LEAK_SCAN_GIT", "git")  # override only for testing

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
TICKET = re.compile(r"\b([A-Z]{2,10})-\d{3,6}\b")
ID_SHAPE = re.compile(r"\b(?=[A-Z0-9]*[A-Z]{2})(?=[A-Z0-9]*[0-9]{3})[A-Z][A-Z0-9]{4,}\b")
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

# (severity, rule, pattern, mask the match in the output)
RULES = (
    ("FAIL", "private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), True),
    ("FAIL", "api token", re.compile(
        r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|xox[baprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,})\b"), True),
    ("FAIL", "jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), True),
    ("FAIL", "bearer token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}"), True),
    ("FAIL", "UNC path", re.compile(r"\\\\[A-Za-z0-9_.$-]+\\[A-Za-z0-9_.$-]+"), False),
    ("FAIL", "Windows user path", re.compile(r"\b[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+", re.I), False),
    ("FAIL", "Unix user path", re.compile(r"(?<![\w.])/(?:home|Users)/[A-Za-z0-9._-]+/"), False),
    ("FAIL", "uuid", re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), False),
    ("REVIEW", "long hex string (possible token or hash)", re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32,}(?![0-9a-fA-F])"), True),
    ("FAIL", "storage host", re.compile(r"\b[a-z0-9-]+\.(?:dfs|blob|file|queue|table|web)\.core\.windows\.net\b", re.I), False),
    ("FAIL", "sharepoint or devops host", re.compile(
        r"\b[a-z0-9-]+\.sharepoint\.com\b|\bdev\.azure\.com/[A-Za-z0-9._-]+|\b[a-z0-9-]+\.visualstudio\.com\b", re.I), False),
    ("FAIL", "tenant domain", re.compile(r"\b[a-z0-9-]+\.onmicrosoft\.com\b", re.I), False),
    ("REVIEW", "date", re.compile(r"\b20\d\d-[01]\d-[0-3]\d\b"), False),
)


def fold(text):
    """Lower-case and strip accents, so 'Jose' and 'JOSÉ' compare equal."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return plain.casefold()


def term_pattern(term, flexible=True, whole=None):
    runs = re.findall(r"[a-z0-9]+", fold(term))
    if not runs:
        return None
    total = sum(len(r) for r in runs)
    gap = (r"[\W_]{0,2}" if total >= 8 else r"[-_.]?") if flexible else None
    pieces = [gap.join(re.escape(c) for c in r) if gap else re.escape(r) for r in runs]
    body = r"[\W_]{0,3}".join(pieces)
    if whole or (whole is None and total <= 4):
        body = rf"(?<![a-z0-9]){body}(?![a-z0-9])"
    return re.compile(body)


def read_terms(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def automatic_terms(allow=()):
    """Your OS user name, home folder, host and domain, derived at run time and never stored.

    Returns (values, patterns). Values in `allow` (any case) and generic name parts are left out."""
    getters = (getpass.getuser, lambda: Path.home().name, socket.gethostname,
               lambda: os.environ.get("USERDOMAIN", ""), lambda: os.environ.get("USERDNSDOMAIN", ""))
    skip = {fold(a) for a in allow} | GENERIC_NAME_PARTS
    values = set()
    for getter in getters:
        try:
            values.add(getter().strip())
        except Exception:
            pass
    kept, patterns = [], []
    for value in sorted(v for v in values if len(v) >= 4 and fold(v) not in skip):
        kept.append(value)
        patterns.append(term_pattern(value, flexible=False))
        if re.search(r"[.\-_\s]", value):
            parts = [p for p in re.split(r"[.\-_\s]+", value) if len(p) >= 5 and fold(p) not in skip]
            patterns += [term_pattern(p, flexible=False, whole=True) for p in parts]
    return kept, [p for p in patterns if p]


def shown(text, mask):
    if mask:
        return text[:4] + "..."
    return text if len(text) <= 60 else text[:57] + "..."


def valid_ip(text):
    return all(int(octet) <= 255 for octet in text.split(".")) and text not in SAFE_IPS


def term_hits(text, patterns):
    folded = fold(text)
    return [m.group(0) for pattern in patterns for m in pattern.finditer(folded)]


def scan_line(line, listed, auto):
    for severity, rule, pattern, mask in RULES:
        for match in pattern.finditer(line):
            yield severity, rule, shown(match.group(0), mask)
    for match in EMAIL.finditer(line):
        if match.group(1).lower() not in SAFE_EMAIL_DOMAINS and match.group(0).lower() not in SAFE_EMAILS:
            yield "FAIL", "email", match.group(0)
    for match in TICKET.finditer(line):
        if match.group(1) not in SAFE_PREFIXES:
            yield "REVIEW", "ticket-style id", match.group(0)
    for match in ID_SHAPE.finditer(line):
        if re.match(r"[A-Z]+", match.group(0)).group(0) not in SAFE_PREFIXES:
            yield "REVIEW", "id-shaped token", match.group(0)
    for match in IPV4.finditer(line):
        if valid_ip(match.group(0)):
            yield "REVIEW", "ip address", match.group(0)
    for hit in term_hits(line, listed):
        yield "FAIL", "listed term", hit
    for hit in term_hits(line, auto):
        yield "FAIL", "your own user, folder, host or domain name", hit


def scan_archive(path, rel, listed, auto, add):
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                where = f"{rel}!{info.filename}"
                for hit in term_hits(info.filename, listed + auto):
                    add("FAIL", "term in an archive member name", where, 0, hit)
                if info.file_size > MAX_BYTES or info.is_dir():
                    continue
                text = archive.read(info).decode("utf-8", errors="ignore")
                if info.filename.endswith(".xml"):
                    text = re.sub(r"<[^>]+>", "", text)
                for number, line in enumerate(text.splitlines(), 1):
                    for severity, rule, found in scan_line(line, listed, auto):
                        add(severity, rule, where, number, found)
    except (zipfile.BadZipFile, OSError):
        pass


def run_git(root, *args):
    command = shlex.split(GIT) + ["-C", str(root), *args]
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)
    return (done.stdout if done.returncode == 0 else None), done.stderr.strip()


def email_ok(email, allow):
    email = email.strip().lower()
    return email.endswith(NOREPLY) or email in SAFE_EMAILS or any(a.lower() in email for a in allow)


def compact(text):
    return re.sub(r"[^a-z0-9]", "", fold(text))


def without_handles(text, handles):
    """Git metadata with the allowed handles taken out. A whole value that is a handle written with spaces,
    accents or other capitals (a profile name) is taken out too."""
    if text.strip() and any(compact(text) == compact(handle) for handle in handles):
        return " "
    for handle in handles:
        text = re.sub(rf"(?<![A-Za-z0-9-]){re.escape(handle)}(?![A-Za-z0-9-])", " ", text, flags=re.IGNORECASE)
    return text


def without_owner_paths(text, handles):
    """A commit message with each allowed handle taken out where it is an owner path ("Handle/repo")."""
    for handle in handles:
        text = re.sub(rf"(?<![A-Za-z0-9-]){re.escape(handle)}(?=/)", " ", text, flags=re.IGNORECASE)
    return text


def check_git(root, listed, auto, allow, handles, add):
    if not (root / ".git").exists():
        add("REVIEW", "git checks skipped: not a git repository (run again after the first commit)", ".git", 0, "")
        return "not a git repository", []
    identity = {}
    for key in ("user.name", "user.email"):
        out, _ = run_git(root, "config", "--get", key)
        identity[key] = (out or "").strip()
    if not identity["user.email"]:
        add("FAIL", "git identity: no user.email is configured", "git config", 0, "")
    elif not email_ok(identity["user.email"], allow):
        add("FAIL", "git identity email is not a noreply address", "git config", 0, identity["user.email"])
    for value in identity.values():
        for hit in term_hits(without_handles(value, handles), listed + auto):
            add("FAIL", "listed or automatic term in the git identity", "git config", 0, hit)

    commits, status = 0, ""
    out, err = run_git(root, "log", "--all", "--format=%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%s%x1f%b%x1e")
    if out is None:
        if "does not have any commits" in err or "bad default revision" in err:
            status = "no commits yet"
        else:
            add("FAIL", "git log failed, history not checked", "git log", 0, err[:80])
    else:
        for record in out.split("\x1e"):
            fields = record.strip("\r\n").split("\x1f")
            if len(fields) < 7:
                continue
            commits += 1
            where = f"commit {fields[0][:8]}"
            author, a_email, committer, c_email, subject, body = fields[1:7]
            for who, email in (("author", a_email), ("committer", c_email)):
                if not email_ok(email, allow):
                    add("FAIL", f"commit {who} email is not a noreply address", where, 0, email)
            for label, text in (("author name", author), ("author email", a_email), ("committer name", committer),
                                ("committer email", c_email), ("message", subject + "\n" + body)):
                text = without_owner_paths(text, handles) if label == "message" else without_handles(text, handles)
                for hit in term_hits(text, listed + auto):
                    add("FAIL", f"listed or automatic term in a commit {label}", where, 0, hit)
            for line in (subject + "\n" + body).splitlines():
                for severity, rule, found in scan_line(line, [], []):
                    add(severity, f"{rule} in a commit message", where, 0, found)

        out, err = run_git(root, "log", "--all", "-p", "--no-color", "--no-ext-diff", "--format=")
        if out is None:
            add("FAIL", "git log -p failed, history changes not checked", "git log", 0, err[:80])
        else:
            path = "history"
            for line in out.splitlines():
                if line.startswith("diff --git "):
                    path = "history:" + line.rsplit(" b/", 1)[-1]
                    continue
                if line[:1] in ("+", "-", " ") and not line.startswith(("+++ ", "--- ")):
                    line = line[1:]  # drop the diff marker: a "+" before a decorator line isn't an email
                for severity, rule, found in scan_line(line, listed, auto):
                    add(severity, f"{rule} (in git history)", path, 0, found)

    out, _ = run_git(root, "remote", "-v")
    remotes = (out or "").strip().splitlines()
    for line in remotes:
        for hit in term_hits(without_handles(line, handles), listed + auto):
            add("FAIL", "listed or automatic term in a git remote", "git remote", 0, hit)
    return status or f"{commits} commit(s) checked", remotes


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", nargs="?", help="folder to scan (default: the kit this script lives in)")
    parser.add_argument("--terms", help="your terms file (default: ~/.claude-kit-terms.txt)")
    parser.add_argument("--no-terms", action="store_true", help="run without terms (patterns and your own names only)")
    parser.add_argument("--strict", action="store_true", help="treat REVIEW findings as failures too")
    parser.add_argument("--git", action="store_true", help="also check git metadata and history")
    parser.add_argument("--publish", action="store_true", help="--strict plus --git: run before anything is pushed")
    parser.add_argument("--allow-email", action="append", default=[], help="accept this email in git metadata")
    parser.add_argument("--allow-handle", action="append", default=[],
                        help="accept this GitHub handle (and a profile name that spells it) in git metadata")
    parser.add_argument("--allow-auto", action="append", default=[],
                        help="don't treat this automatic value (user, folder, host or domain name) as a term")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.publish:
        args.strict = args.git = True

    root = Path(args.path).resolve() if args.path else Path(__file__).resolve().parent.parent
    if not root.is_dir():
        print(f"not a folder: {root}")
        return 2
    terms_path = Path(args.terms).expanduser() if args.terms else (DEFAULT_TERMS if DEFAULT_TERMS.is_file() else None)
    if args.terms and not terms_path.is_file():
        print(f"terms file not found: {terms_path}")
        return 2
    terms = read_terms(terms_path) if terms_path else []
    if not terms and not args.no_terms:
        print("No terms to check. Without them the names of clients, companies, colleagues and projects")
        print("are not checked at all. Put one term per line in ~/.claude-kit-terms.txt, or pass --terms FILE.")
        print("Use --no-terms only for a run of the patterns alone.")
        return 2
    listed = [p for p in (term_pattern(t) for t in terms) if p]
    auto_values, auto = automatic_terms(args.allow_auto)

    findings = set()

    def add(severity, rule, where, number, text):
        findings.add((severity, rule, where, number, text))

    scanned = binary = 0
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if SKIP_DIRS & set(rel.parts):
            continue
        for hit in term_hits(rel.as_posix(), listed + auto):
            add("FAIL", "term in a file or folder name", rel.as_posix(), 0, hit)
        if not path.is_file():
            continue
        if path.stat().st_size > MAX_BYTES:
            add("REVIEW", "file over 2 MB, not scanned", rel.as_posix(), 0, "")
            continue
        data = path.read_bytes()
        if b"\0" in data:
            binary += 1
            add("REVIEW", "binary file, content not fully scanned", rel.as_posix(), 0, f"{len(data)} bytes")
            low = data.lower()
            for term in terms + auto_values:
                for encoding in ("utf-8", "utf-16-le"):
                    if term.lower().encode(encoding, "ignore") in low:
                        add("FAIL", "listed term inside a binary file", rel.as_posix(), 0, term)
            if path.suffix.lower() in ARCHIVE_SUFFIXES:
                scan_archive(path, rel.as_posix(), listed, auto, add)
            continue
        scanned += 1
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            for severity, rule, found in scan_line(line, listed, auto):
                add(severity, rule, rel.as_posix(), number, found)

    git_status, remotes = ("not requested", [])
    if args.git:
        git_status, remotes = check_git(root, listed, auto, args.allow_email, args.allow_handle, add)

    print(f"Scanned {scanned} text file(s) under {root} ({binary} binary)")
    print(f"Terms: {len(terms)} from {terms_path if terms_path else 'no terms file'}")
    print(f"Automatic: {', '.join(auto_values) or 'none'} (your user, folder, host and domain; --allow-auto drops one)")
    if not terms:
        print("WARNING: --no-terms, so names of clients, companies, colleagues and projects are NOT checked.")
    if args.git:
        print(f"Git: {git_status}" + (f"; remotes: {'; '.join(r.strip() for r in remotes)}" if remotes else "; no remotes"))

    order = {"FAIL": 0, "REVIEW": 1}
    for severity, rule, where, number, text in sorted(findings, key=lambda f: (order[f[0]], f[2], f[3], f[1], f[4])):
        place = f"{where}:{number}" if number else where
        print(f"  {severity:<6} {rule:<44} {place}  {text}")
    fails = sum(f[0] == "FAIL" for f in findings)
    reviews = len(findings) - fails
    print(f"\nFAIL: {fails}   REVIEW: {reviews}")
    return 1 if fails or (args.strict and reviews) else 0


if __name__ == "__main__":
    sys.exit(main())
