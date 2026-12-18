import datetime
import json
import random
import tempfile
import unittest
from pathlib import Path

from _kit import TEMPLATE, load, run

try:
    import yaml
except ImportError:  # the script falls back to its own parser; only the cross-check below needs PyYAML
    yaml = None

DOCTOR = TEMPLATE / ".claude" / "skills" / "tooling-audit" / "scripts" / "doctor_scan.py"
ds = load("doctor_scan", DOCTOR)

SECRET = "Zq9" + "fake" + "Value7"  # stands in for a token or password; must never reach the output

VALID = {
    "plain": ("name: x\ndescription: Hello world", {"name": "x", "description": "Hello world"}),
    "double quoted with a colon": ('name: x\ndescription: "Use when: foo"', {"name": "x", "description": "Use when: foo"}),
    "single quoted with an escaped quote": ("name: x\ndescription: 'it''s fine'", {"name": "x", "description": "it's fine"}),
    "folded block": ("name: x\ndescription: >\n  line one\n  line two\n\n  para two\n",
                     {"name": "x", "description": "line one line two\npara two\n"}),
    "folded block, stripped": ("name: x\ndescription: >-\n  line one\n  line two\n", {"name": "x", "description": "line one line two"}),
    "literal block": ("name: x\ndescription: |\n  a\n  b\n", {"name": "x", "description": "a\nb\n"}),
    "plain value continued on the next line": ("name: x\ndescription: first part\n  second part\n",
                                               {"name": "x", "description": "first part second part"}),
    "indented block list": ('name: x\npaths:\n  - "src/**/*.py"\n  - docs/*.md\n', {"name": "x", "paths": ["src/**/*.py", "docs/*.md"]}),
    "block list at column 0": ("name: x\npaths:\n- a/**\n- b\n", {"name": "x", "paths": ["a/**", "b"]}),
    "flow list": ("name: x\npaths: [\"a/**\", 'b', c]\n", {"name": "x", "paths": ["a/**", "b", "c"]}),
    "tool list as one plain value": ("name: x\nallowed-tools: Read, Grep, Bash(git log:*)\n",
                                     {"name": "x", "allowed-tools": "Read, Grep, Bash(git log:*)"}),
    "booleans and integers": ("name: x\ndisable-model-invocation: true\nn: 5\nuser-invocable: false\n",
                              {"name": "x", "disable-model-invocation": True, "n": 5, "user-invocable": False}),
    "one level of nesting": ("name: x\nmetadata:\n  type: user\n  v: 2\n", {"name": "x", "metadata": {"type": "user", "v": 2}}),
    "trailing comment": ("name: x # a comment\ndescription: y\n", {"name": "x", "description": "y"}),
    "comment lines and blank lines": ("# top\nname: x\n\n# mid\n\ndescription: y\n", {"name": "x", "description": "y"}),
    "empty value": ("name: x\nmodel:\n", {"name": "x", "model": None}),
    "url": ("name: x\ndescription: see http://x.y/z for more\n", {"name": "x", "description": "see http://x.y/z for more"}),
    "hash sign inside a word": ("name: x\ndescription: C# and F# languages\n", {"name": "x", "description": "C# and F# languages"}),
    "escaped backslash in a quoted path": ('name: x\ndescription: "C:' + chr(92) * 2 + 'dir"\n',
                                           {"name": "x", "description": "C:" + chr(92) + "dir"}),
}
INVALID = {
    "colon and space inside a plain value": "name: x\ndescription: Use when: foo",
    "plain value ending in a colon": "name: x\ndescription: Steps:",
    "double quote never closed": 'name: x\ndescription: "unclosed',
    "single quote never closed": "name: x\ndescription: 'unclosed",
    "text after the closing quote": 'name: x\ndescription: "a" tail',
    "tab used to indent": "name: x\npaths:\n\t- a\n",
    "flow list never closed": "name: x\ndescription: [unclosed",
    "starts with @": "name: x\ndescription: @mention first",
    "starts with a backtick": "name: x\ndescription: `code` first",
    "starts with an asterisk": "name: x\ndescription: *bold* first",
    "starts with a percent sign": "name: x\ndescription: %done",
    "backslash that is not a YAML escape": 'name: x\ndescription: "C:' + chr(92) + 'dir"',
    "bare merge key": "name: x\ndescription: <<",
    "a line that is not key: value": "name: x\njust some text",
}


class Frontmatter(unittest.TestCase):
    def test_built_in_parser_reads_the_subset_skill_files_use(self):
        for label, (block, expected) in VALID.items():
            with self.subTest(case=label):
                self.assertEqual(ds.parse_subset(block), expected)

    def test_built_in_parser_accepts_every_yaml_escape_without_decoding_the_rare_ones(self):
        # hex and unicode escapes are valid YAML. The parser only checks them (it decodes \n and \t), so the
        # test asserts that the value loads and the key is there, not what the escape turns into.
        for esc in ("x41", "u00e9", "U000000e9", "0", "a", "e", "N", "_", "/"):
            with self.subTest(escape=esc):
                block = 'name: x\ndescription: "a ' + chr(92) + esc + ' b"\n'
                got = ds.parse_subset(block)
                self.assertEqual(sorted(got), ["description", "name"])
                self.assertTrue(got["description"].startswith("a ") and got["description"].endswith(" b"))

    def test_built_in_parser_rejects_what_makes_a_skill_fail_to_load(self):
        for label, block in INVALID.items():
            with self.subTest(case=label):
                with self.assertRaises(ValueError):
                    ds.parse_subset(block)

    @unittest.skipUnless(yaml, "PyYAML is not installed")
    def test_built_in_parser_agrees_with_pyyaml_on_random_values(self):
        random.seed(7)
        atoms = ["word", "Use", "when", ":", ": ", " #", "#", '"', "'", "[", "]", "{", "}", "@", "`", "*", "%", "!", "&", ",", "-", "- ",
                 "?", " ", "/", chr(92), "C:", "http://x.y", "(", ")", "<", ">", "|", "=", "~", "1", "true", "null"]
        compared = 0
        for _ in range(6000):
            value = "".join(random.choice(atoms) for _ in range(random.randint(1, 7))).strip()
            # a leading ! or & may be a valid tag or anchor (the parser flags it anyway); a flow list's inside is only checked for being closed
            if not value or value[0] in "!&{[":
                continue
            block = "name: x\ndescription: " + value
            try:
                reference = yaml.safe_load(block)
                reference = reference if isinstance(reference, dict) else None
            except Exception:
                reference = None
            try:
                got = ds.parse_subset(block)
            except ValueError:
                got = None
            compared += 1
            with self.subTest(value=value):
                self.assertEqual(got is None, reference is None, "PyYAML and the built-in parser disagree on whether this loads")
                if got is not None:
                    self.assertEqual(got.get("description"), reference.get("description"))
        self.assertGreater(compared, 3000)

    def test_a_blanket_rule_is_printed_whole(self):
        # the widest approvals are what an audit looks for, and a wildcard holds no secret
        for rule in ("Bash(*)", "Bash(:*)", "Bash", "mcp__demo__list(*)", "PowerShell(*)"):
            self.assertEqual(ds.rule_shape(rule), rule)

    def test_the_program_is_named_even_behind_a_quoted_path_with_a_space(self):
        self.assertEqual(ds.command_shape('"C:/Program Files/acme/acme.exe" --key x'), "acme.exe")
        self.assertEqual(ds.hook_shape(""), "")

    def test_project_folder_name_follows_claude_code(self):
        # every character that is not a letter or a digit becomes "-": separators, dots and the drive colon alike
        self.assertEqual(ds.project_dir_name("/srv/work/my.project"), "-srv-work-my-project")
        self.assertEqual(ds.project_dir_name("C:" + chr(92) + "work" + chr(92) + "my.project"), "C--work-my-project")


def line(**record):
    return json.dumps(record, separators=(",", ":"))  # compact, like Claude Code's own transcripts: the script matches on bytes


def stamp(days):
    moment = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=days)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")


class Scan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.project = base / "proj"
        (self.home / ".claude").mkdir(parents=True)
        (self.project / ".claude").mkdir(parents=True)
        self.env = {"USERPROFILE": str(self.home), "HOME": str(self.home)}
        folder = ds.project_dir_name(Path(str(self.project)).absolute())
        self.sessions = self.home / ".claude" / "projects" / folder
        self.sessions.mkdir(parents=True)
        self.secret_command = "git push origin " + "feature-branch"
        late, early = stamp(1), stamp(-30)
        # a session that started after the rule file below was written: it uses a skill, is denied a push, reads a matching file
        (self.sessions / "late.jsonl").write_text("\n".join([
            line(type="user", timestamp=late, message={"content": "<command-name>/demo-skill</command-name>"}),
            line(type="assistant", timestamp=late, message={"id": "m1", "usage": {
                "input_tokens": 10, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 0, "output_tokens": 50},
                "content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": self.secret_command}},
                            {"type": "tool_use", "id": "t2", "name": "Skill", "input": {"skill": "demo-skill"}},
                            {"type": "tool_use", "id": "t3", "name": "Read",
                             "input": {"file_path": str(self.project / "src" / "app.py")}}]}),
            line(type="user", timestamp=late, toolDenialKind="rule", message={"content": [
                {"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "Permission to use Bash has been denied."}]}),
            line(type="attachment", timestamp=late, attachment={"type": "nested_memory", "path": "/p/.claude/rules/demo.md"}),
            line(type="attachment", timestamp=late, attachment={"type": "skill_listing", "content": "x" * 400}),
            line(type="attachment", timestamp=late, attachment={
                "type": "hook_success", "hookEvent": "SessionStart", "hookName": "SessionStart:startup", "durationMs": 120,
                "command": "python hook.py"}),
        ]) + "\n", encoding="utf-8")
        # a session that started before the rule file existed: it can't have loaded the rule, so it must not count
        (self.sessions / "early.jsonl").write_text(line(type="assistant", timestamp=early, message={"id": "m2", "content": [
            {"type": "tool_use", "id": "t9", "name": "Read", "input": {"file_path": str(self.project / "src" / "app.py")}}]}) + "\n",
            encoding="utf-8")
        # another project's session
        other = self.home / ".claude" / "projects" / "some-other-project"
        other.mkdir()
        (other / "x.jsonl").write_text(line(type="assistant", timestamp=late, message={"id": "m3", "content": [
            {"type": "tool_use", "id": "t8", "name": "Bash", "input": {"command": "ls"}}]}) + "\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def scan(self, *args):
        code, out = run(DOCTOR, *args, env=self.env)
        self.assertEqual(code, 0, out)
        return out

    def test_cfg_reports_parse_errors_and_counts_without_printing_values(self):
        (self.project / ".claude" / "settings.json").write_text(json.dumps({
            "permissions": {"allow": ["Bash(ls:*)"], "deny": ["Bash(git push:*)", "Bash(git commit:*)"]},
            "env": {"SECRET_NAME": "secret-value"},
            "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "python hook.py"}]}]}}), encoding="utf-8")
        (self.project / ".mcp.json").write_text("{not json", encoding="utf-8")
        out = self.scan("--project", self.project, "cfg")
        self.assertIn("[project settings] ok", out)
        self.assertIn("[.mcp.json] PARSE ERROR", out)
        self.assertIn("allow/deny/ask counts: 1 2 0", out)
        self.assertIn("hook SessionStart", out)
        self.assertIn("env key names: ['SECRET_NAME']", out)
        self.assertNotIn("secret-value", out)

    def test_cfg_never_prints_a_secret_from_a_rule_or_a_hook_command(self):
        (self.project / ".claude" / "settings.local.json").write_text(json.dumps({"permissions": {"allow": [
            f'Bash(curl -H "Authorization: Bearer {SECRET}" https://example.org/*)', f"Bash(API_KEY={SECRET} make deploy)",
            f'Bash(API_KEY="two words {SECRET}" make)', f"Bash(mysql -p{SECRET} db)", f"PowerShell(login {SECRET})",
            f"WebFetch(https://example.org/?key={SECRET})", f"Other({SECRET})",
            "Bash(git log:*)", "Bash(npm run *)", "Read(./docs/**)", "WebFetch(domain:example.org)", "mcp__demo__list"]}}), encoding="utf-8")
        (self.project / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": f"curl -H 'X-Key: {SECRET}' https://example.org"},
            {"type": "command", "command": f'TOKEN={SECRET} python "$CLAUDE_PROJECT_DIR/.claude/hooks/notify.py" --key {SECRET}'}]}]}}),
            encoding="utf-8")
        out = self.scan("--project", self.project, "cfg")
        self.assertNotIn(SECRET, out)
        self.assertNotIn("two words", out)
        # what an audit needs is still there: the program, harmless rules in full, the hook's script
        for kept in ("Bash(curl ...)", "Bash(make ...)", "Bash(mysql ...)", "PowerShell(login ...)", "WebFetch(...)", "Other(...)",
                     "Bash(git log:*)", "Bash(npm run *)", "Read(./docs/**)", "WebFetch(domain:example.org)", "mcp__demo__list",
                     "cmd='curl ...'", "cmd='python ... notify.py'"):
            self.assertIn(kept, out)

    def test_transcripts_never_print_a_secret_without_examples(self):
        denied = [f"API_KEY={SECRET} curl https://example.org", f'API_KEY="two words {SECRET}" curl x', f"mysql -p{SECRET}",
                  f"login {SECRET}", f"git -c http.extraHeader={SECRET} push", f"'{SECRET}'"]
        records = [line(type="attachment", attachment={"type": "hook_success", "hookEvent": "Stop", "hookName": "Stop", "durationMs": 5,
                                                       "command": f"curl -H 'X-Key: {SECRET}' https://example.org"})]
        for i, command in enumerate(denied):
            records.append(line(type="assistant", message={"content": [
                {"type": "tool_use", "id": f"d{i}", "name": "Bash", "input": {"command": command}}]}))
            records.append(line(type="user", toolDenialKind="rule", message={"content": [
                {"type": "tool_result", "tool_use_id": f"d{i}", "is_error": True, "content": "denied"}]}))
        (self.sessions / "secrets.jsonl").write_text("\n".join(records) + "\n", encoding="utf-8")
        out = self.scan("--project", self.project, "transcripts")
        self.assertNotIn(SECRET, out)
        self.assertNotIn("two words", out)
        self.assertRegex(out, r"2\s+Bash: curl\s")
        self.assertRegex(out, r"1\s+Bash: mysql\s")

    def test_skills_flags_a_description_that_would_fail_to_load(self):
        for name, description in (("good", "Does a thing. Use when asked."), ("bad", "Use when: asked")):
            folder = self.project / ".claude" / "skills" / name
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {description}\n---\nbody\n", encoding="utf-8")
        out = self.scan("--project", self.project, "--no-yaml", "skills")  # -I hides PyYAML only when it is a user install
        self.assertIn("built-in subset parser", out)
        self.assertIn("BAD bad -> YAML-ERROR", out)
        self.assertRegex(out, r"good\s+chars=\s*\d+\s+desc=\s*\d+")
        self.assertIn("broken: 1", out)

    def test_transcripts_counts_this_project_only_and_hides_command_text_by_default(self):
        out = self.scan("--project", self.project, "transcripts")
        self.assertIn("2 sessions", out)
        self.assertIn("project dirs: 1", out)
        self.assertIn("Skill tool_use by skill: [('demo-skill', 1)]", out)
        self.assertIn("slash commands: [('demo-skill', 1)]", out)
        self.assertIn("CLI-stamped denials (excl interrupted/cancelled): 1 {'rule': 1}", out)
        self.assertIn("Bash: git push", out)
        self.assertRegex(out, r"SessionStart:startup: n=1 median=120ms")
        self.assertNotIn("feature-branch", out)
        self.assertIn("add --examples", out)

    def test_examples_prints_the_denied_command_text(self):
        out = self.scan("--project", self.project, "transcripts", "--examples")
        self.assertIn(self.secret_command, out)

    def test_all_projects_reads_every_project_and_options_work_before_or_after_the_mode(self):
        for args in (("--all-projects", "--project", self.project, "transcripts"),
                     ("transcripts", "--project", self.project, "--all-projects")):
            with self.subTest(args=[str(a) for a in args]):
                out = self.scan(*args)
                self.assertIn("3 sessions", out)
                self.assertIn("project dirs: 2", out)

    def test_a_project_without_a_transcript_folder_gets_a_clear_message(self):
        out = self.scan("--project", self.project / "nested", "transcripts")
        self.assertIn("no transcript folder named", out)
        self.assertIn("--all-projects", out)

    def test_resident_sizes_the_attachments_claude_keeps_loaded(self):
        out = self.scan("--project", self.project, "resident")
        self.assertRegex(out, r"skill_listing\s+1\s+\d+")

    def test_rules_counts_only_sessions_that_started_after_the_rule_file(self):
        rules = self.project / ".claude" / "rules"
        rules.mkdir()
        (rules / "demo.md").write_text('---\npaths:\n  - "src/**"\n---\nkeep it short\n', encoding="utf-8")
        out = self.scan("--project", self.project, "rules")
        self.assertIn("demo.md: 1 path glob(s)", out)
        self.assertIn("1 sessions started on/after it; loaded in 1 sessions (0 of them started before the cutoff)", out)
        self.assertRegex(out, r"Read/Edit/Write of a matching file\s+1 sessions, rule loaded in 1")
        # an explicit cutoff in the far past lets the old session count too
        out = self.scan("--project", self.project, "rules", "--since", "2000-01-01T00:00")
        self.assertRegex(out, r"Read/Edit/Write of a matching file\s+2 sessions, rule loaded in 1")

    def test_cost_prices_one_run_of_a_slash_command(self):
        out = self.scan("--project", self.project, "cost", "demo-skill")
        self.assertIn("== /demo-skill: 1 invocations in the 2 newest transcripts ==", out)
        self.assertIn("tool calls per run: median 3", out)
        self.assertIn("model requests per run: median 1", out)

    def test_sections_sizes_each_heading_largest_first(self):
        doc = self.project / "guide.md"
        doc.write_text("# Top\nshort\n## Big\n" + "filler line\n" * 40 + "## Small\nx\n", encoding="utf-8")
        out = self.scan("sections", doc, "2")
        self.assertIn("3 headings", out)
        self.assertLess(out.index("## Big"), out.index("## Small"))


if __name__ == "__main__":
    unittest.main()
