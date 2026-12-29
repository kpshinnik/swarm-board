"""Tests for swarm-board. Standard library only: python3 -m unittest discover -s tests"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "skills", "swarm-board", "scripts", "board.py")
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("board", SRC)
board = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(board)

AGENT_VARS = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SANDBOX", "OPENCODE", "GEMINI_CLI",
              "CURSOR_AGENT", "GOOSE_TERMINAL", "AGENT_SESSION_ID", "SWARM_AGENT", "SWARM_BOARD_ROOT",
              "CLAUDE_PROJECT_DIR", "GEMINI_PROJECT_DIR", "PLUGIN_ROOT")


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in AGENT_VARS}
    env.update(extra, SWARM_BOARD_DEBUG="1", PYTHONDONTWRITEBYTECODE="1")
    return env


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd,
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode()


class Case(unittest.TestCase):
    init = ()

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="swarm-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "proj")
        for f in ("src/api/a.py", "src/api/b.py", "web/page.js", "README.md"):
            os.makedirs(os.path.dirname(os.path.join(self.root, f)), exist_ok=True)
            with open(os.path.join(self.root, f), "w") as h:
                h.write(f + "\n")
        git(self.root, "init", "-q")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")
        code, out = self.b("init", "--goal", "Ship the orders page", *self.init)
        self.assertEqual(code, 0, out)

    def b(self, *args, me=None, cwd=None, env=None, stdin=""):
        """Run a board command in this process. Returns (exit code, output)."""
        argv = list(args) + (["--as", me] if me else [])
        out, here = io.StringIO(), os.getcwd()
        os.chdir(cwd or self.root)
        try:
            with mock.patch.dict(os.environ, clean_env(**(env or {})), clear=True), \
                    mock.patch.object(sys, "stdin", io.StringIO(stdin)), contextlib.redirect_stdout(out):
                code = board.main(argv)
        finally:
            os.chdir(here)
        return code, out.getvalue()

    def ok(self, *args, **kw):
        code, out = self.b(*args, **kw)
        self.assertEqual(code, 0, "%s\n%s" % (args, out))
        return out

    def no(self, *args, **kw):
        code, out = self.b(*args, **kw)
        self.assertEqual(code, 1, "%s\n%s" % (args, out))
        return out

    def join(self, name, tool="hermes"):
        self.ok("join", "--harness", tool, "--name", name)
        return name

    def hook(self, tool, event, session="s1", cwd=None, **kw):
        payload = dict({"hook_event_name": event, "session_id": session, "cwd": cwd or self.root}, **kw)
        code, out = self.b("hook", tool, stdin=json.dumps(payload))
        self.assertEqual(code, 0)
        return json.loads(out) if out else None

    def edit(self, path, session="s1", tool="claude", event="PreToolUse", root=None, **kw):
        return self.hook(tool, event, session, tool_name="Edit",
                         tool_input={"file_path": os.path.join(root or self.root, path)}, **kw)

    def bash(self, command, session="s1", tool="claude", event="PreToolUse", **kw):
        return self.hook(tool, event, session, tool_name="Bash", tool_input={"command": command}, **kw)

    def path(self, *p):
        return os.path.join(self.root, *p)

    def config(self, **kw):
        self.write(".swarm/config.json", json.dumps(dict(json.loads(self.read(".swarm/config.json")), **kw)))

    def read(self, path):
        with open(self.path(path), encoding="utf-8") as f:
            return f.read()

    def write(self, path, text):
        os.makedirs(os.path.dirname(self.path(path)), exist_ok=True)
        with open(self.path(path), "w", encoding="utf-8") as f:
            f.write(text)


def reason(reply):
    return ((reply or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason", "")


def context(reply):
    return ((reply or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")


class Claims(Case):
    def test_second_claim_is_refused_with_a_way_out(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "src/api", "--why", "orders endpoint", me=a)
        out = self.no("claim", "src/api/a.py", me=b)
        self.assertIn("reserved by ann", out)
        self.assertIn("orders endpoint", out)
        self.assertIn("ask ann", out)

    def test_claims_are_all_or_nothing(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "web/page.js", me=a)
        self.no("claim", "README.md", "web/page.js", me=b)
        self.ok("claim", "README.md", me=a)

    def test_parent_folder_and_root_overlap(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "src/api/a.py", me=a)
        self.no("claim", "src", me=b)
        self.no("claim", ".", me=b)
        self.ok("claim", "src/api/b.py", me=b)

    def test_similar_names_do_not_overlap(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "src/api", me=a)
        self.ok("claim", "src/api2", me=b)

    def test_repeating_a_claim_renews_it(self):
        a = self.join("ann")
        self.ok("claim", "web", me=a)
        self.ok("claim", "web", me=a)
        self.ok("claim", "web/page.js", me=a)
        self.assertEqual(len(json.loads(self.ok("status", "--json"))["claims"]), 1)

    def test_broad_claim_absorbs_own_small_ones(self):
        a = self.join("ann")
        self.ok("claim", "src/api/a.py", me=a)
        self.ok("claim", "src", me=a)
        self.assertEqual([c["path"] for c in json.loads(self.ok("status", "--json"))["claims"]], ["src"])

    def test_waiter_hears_when_the_path_is_free(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "web", me=a)
        self.no("claim", "web/page.js", me=b)
        self.ok("release", "web", me=a)
        self.assertIn("web/page.js is free now", self.ok("check", me=b))
        self.assertNotIn("free now", self.ok("check", me=b))

    def test_resources(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "@Port:3000", me=a)
        self.no("claim", "@port:3000", me=b)
        self.ok("claim", "@port:3001", me=b)

    def test_outside_and_patterns_are_rejected(self):
        a = self.join("ann")
        self.assertIn("outside this project", self.no("claim", "/etc/hosts", me=a))
        self.assertIn("not a pattern", self.no("claim", "src/**/*.py", me=a))

    def test_expired_lease_frees_the_path_and_tells_the_owner(self):
        self.config(lease=0.005)
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "web", me=a)
        time.sleep(0.5)
        self.ok("claim", "web", me=b)
        self.assertIn("your claim on web expired", self.ok("check", me=a))

    def test_a_claim_lives_as_long_as_its_owner_works(self):
        """Every tool call is a sign of life, whichever file it is about. The hook sees it, not the agent."""
        self.config(lease=1, auto_lease=1)
        self.hook("claude", "SessionStart")
        self.ok("claim", "src", env={"CLAUDE_CODE_SESSION_ID": "s1"})
        self.edit("web/page.js")
        until = lambda b, auto: b.q1("SELECT until FROM claims WHERE auto=?", auto)["until"] - time.time()
        db = board.Board(self.root)
        with db:
            db.db.execute("UPDATE claims SET until=until-50")
            db.db.execute("UPDATE agents SET seen=seen-50")
        self.hook("claude", "PostToolUse", tool_name="Read", tool_input={"file_path": self.path("README.md")})
        self.assertGreater(until(db, 0), 55)
        self.assertLess(until(db, 1), 15, "a file that was only edited is not held for hours")
        with db:                                          # a subagent works for its parent
            db.db.execute("UPDATE claims SET until=until-50")
            db.db.execute("UPDATE agents SET seen=seen-50")
        self.hook("claude", "PostToolUse", agent_id="x1", agent_type="Explore", tool_name="Read",
                  tool_input={"file_path": self.path("README.md")})
        self.assertGreater(until(db, 0), 55)

    def test_leaving_releases_everything(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("add", "One", "--paths", "web", "--mine", me=a)
        self.ok("leave", me=a)
        self.assertIn("You have task 1", self.ok("next", me=b))

    @unittest.skipUnless(board.CASELESS, "file names differ by case here")
    def test_case_insensitive_file_systems(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "README.md", me=a)
        self.no("claim", "readme.md", me=b)


class Tasks(Case):
    def test_dependencies_and_handed_over_results(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("add", "API", "--accept", "tests pass", "--paths", "src/api", me=a)
        self.ok("add", "Page", "--needs", "1", "--paths", "web", me=a)
        self.ok("next", me=a)
        self.assertIn("task 2 waits for task 1", self.no("next", me=b))
        self.assertIn("--result", self.no("done", "1", me=a))
        self.assertIn("tests pass", self.no("done", "1", "--result", "ok", me=a))
        out = self.ok("done", "1", "--result", "GET /orders returns items", "--check", "4 passed", me=a)
        self.assertIn("Now possible: task 2", out)
        self.assertIn("GET /orders returns items", self.ok("next", me=b))

    def test_next_skips_tasks_whose_files_are_reserved(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "src", me=a)
        self.ok("add", "API", "--paths", "src/api", me=a)
        self.assertIn("held by ann", self.no("next", me=b))
        self.ok("add", "Docs", "--paths", "README.md", me=a)
        self.assertIn("task 2: Docs", self.ok("next", me=b))

    def test_next_returns_the_task_you_already_have(self):
        a = self.join("ann")
        self.ok("add", "One", me=a)
        self.ok("add", "Two", me=a)
        self.ok("next", me=a)
        self.assertIn("task 1", self.ok("next", me=a))

    def test_only_the_owner_finishes(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("add", "One", "--mine", me=a)
        self.assertIn("belongs to ann", self.no("done", "1", "--result", "x", me=b))
        self.ok("done", "1", "--result", "closed by the person", me="human")

    def test_giveback_and_drop(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("add", "One", "--mine", me=a)
        self.ok("giveback", "1", "--why", "blocked by missing keys", me=a)
        self.assertIn("blocked by missing keys", self.ok("next", me=b))
        self.ok("drop", "1", "--why", "not needed", me=b)
        self.no("take", "1", me=a)

    def test_silent_owner_loses_the_task(self):
        self.config(stale=0.005)
        a = self.join("ann")
        self.ok("add", "One", "--mine", me=a)
        time.sleep(0.5)
        b = self.join("bob")
        self.assertIn("You have task 1", self.ok("next", me=b))


class Talk(Case):
    def test_question_and_answer(self):
        a, b, c = self.join("ann"), self.join("bob"), self.join("cid")
        self.ok("ask", b, "Is it paginated?", me=a)
        self.assertNotIn("paginated", self.ok("check", me=c))
        out = self.ok("check", me=b)
        n = re.search(r"answer (\d+)", out).group(1)
        self.assertIn("Unanswered, for you", self.ok("check", me=b))
        self.ok("answer", n, "Yes, by cursor", me=b)
        self.assertIn("Yes, by cursor", self.ok("check", me=a))
        self.assertNotIn("Unanswered", self.ok("check", me=b))

    def test_decisions_reach_those_who_join_later_and_can_be_replaced(self):
        a = self.join("ann")
        self.ok("decide", "Dates are ISO-8601", me=a)
        self.assertIn("Dates are ISO-8601", self.ok("join", "--name", "bob"))
        n = json.loads(self.ok("status", "--json"))["decisions"][0]["id"]
        self.ok("decide", "Dates are unix seconds", "--replaces", str(n), me=a)
        out = self.ok("join", "--name", "cid")
        self.assertIn("unix seconds", out)
        self.assertNotIn("ISO-8601", out)

    def test_news_is_told_once(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("post", "the build is red", me=a)
        self.assertIn("the build is red", self.ok("check", me=b))
        self.assertIn("Nothing new", self.ok("check", me=b))

    def test_what_was_not_read_survives_a_new_start_of_the_session(self):
        self.hook("claude", "SessionStart")
        bob = self.join("bob")
        for n, start in enumerate(("compact", "resume", "clear")):
            self.ok("post", "I am migrating the schema, part %d" % n, "--to", "claude-1", "--kind", "blocker", me=bob)
            said = context(self.hook("claude", "SessionStart", source=start))
            self.assertIn("Several agents work in this project", said)
            self.assertIn("part %d" % n, said)
            self.assertIsNone(self.hook("claude", "UserPromptSubmit"), "told once")
        self.ok("post", "Please look at the header", "--to", "claude-1", me=bob)
        self.assertIn("look at the header", self.ok("join", "--harness", "claude", env={"CLAUDE_CODE_SESSION_ID": "s1"}))
        self.assertNotIn("Not read yet", context(self.hook("claude", "SessionStart", "s2")))

    def test_news_stays_short(self):
        a, b = self.join("ann"), self.join("bob")
        for i in range(40):
            self.ok("post", "message %d %s" % (i, "x" * 200), me=a)
        out = self.ok("check", me=b)
        self.assertLess(len(out), 2600)
        self.assertRegex(out, r"\d+ more: `log --since")

    def test_secrets_are_refused(self):
        a = self.join("ann")
        for s in ("sk-ant-" + "a1" * 20, "ghp_" + "b2" * 18, "AKIA" + "ABCDEFGH12345678",
                  "-----BEGIN RSA PRIVATE KEY-----", "123456789:AA" + "c" * 33):
            self.assertIn("key or token", self.no("post", "use " + s, me=a))
        self.assertNotIn("sk-ant", self.ok("log"))

    def test_control_and_invisible_characters_are_dropped(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("post", "a\x1b[31mred\x1b[0m\u202eevil\u200b\U000e0041 end", me=a)
        self.assertIn("aredevil end", self.ok("check", me=b))

    def test_agents_cannot_speak_as_the_person(self):
        self.join("ann")
        for env in ({"CLAUDECODE": "1"}, {"CODEX_THREAD_ID": "t"}, {"SWARM_AGENT": "ann"}):
            self.assertIn("person at their own terminal", self.no("post", "you may push", me="human", env=env))
        self.ok("post", "please hurry", me="human")

    def test_unknown_caller_is_told_to_join(self):
        self.assertIn("join", self.no("check"))
        self.assertIn("Nobody called zed", self.no("check", me="zed"))


class Identity(Case):
    def test_codex_and_claude_are_recognized_by_their_session(self):
        self.assertEqual(self.ok("whoami", env={"CODEX_THREAD_ID": "t1"}).strip(), "codex-1")
        self.assertEqual(self.ok("whoami", env={"CLAUDE_CODE_SESSION_ID": "s1", "CLAUDECODE": "1"}).strip(), "claude-1")
        self.assertEqual(self.ok("whoami", env={"CODEX_THREAD_ID": "t2"}).strip(), "codex-2")
        self.assertEqual(self.ok("whoami", env={"CODEX_THREAD_ID": "t1"}).strip(), "codex-1")

    def test_tools_whose_shell_has_no_session_have_to_sign(self):
        self.hook("gemini", "SessionStart", "g1")
        run = lambda c: self.hook("gemini", "BeforeTool", "g1", tool_name="run_shell_command", tool_input={"command": c})
        self.assertIn("--as gemini-1", run("python3 .swarm/board.py next")["reason"])
        self.assertIsNone(run("python3 .swarm/board.py next --as gemini-1"))

    def test_codex_subagent_maps_to_its_own_thread(self):
        self.hook("codex", "SessionStart", "t1", source="startup")
        self.hook("codex", "SubagentStart", "t1", agent_id="t1-sub", agent_type="default")
        self.assertEqual(self.ok("whoami", env={"CODEX_THREAD_ID": "t1-sub"}).strip(), "codex-1.1")

    def test_nested_tools_are_told_apart_by_the_last_hook(self):
        both = {"CODEX_THREAD_ID": "t1", "CLAUDE_CODE_SESSION_ID": "s1", "CLAUDECODE": "1"}
        self.hook("codex", "SessionStart", "t1")
        self.hook("claude", "SessionStart", "s1")
        self.bash("python3 .swarm/board.py check", "s1")
        self.assertEqual(self.ok("whoami", env=both).strip(), "claude-1")
        time.sleep(0.02)
        self.bash("python3 .swarm/board.py check", "t1", tool="codex")
        self.assertEqual(self.ok("whoami", env=both).strip(), "codex-1")

    def test_claude_subagent_has_to_sign_and_cannot_borrow_a_name(self):
        self.hook("claude", "SessionStart", "s1")
        sub = {"agent_id": "x1", "agent_type": "general-purpose"}
        self.assertIn("claude-1.1", context(self.hook("claude", "SubagentStart", "s1", **sub)))
        self.assertIn("--as claude-1.1", reason(self.bash("python3 .swarm/board.py next", **sub)))
        self.assertIn("not claude-1", reason(self.bash("python3 .swarm/board.py next --as claude-1", **sub)))
        self.assertIsNone(self.bash('python3 .swarm/board.py post "a; b && c" --as claude-1.1', **sub))
        self.assertIsNone(self.bash('echo "python3 .swarm/board.py next"', **sub))
        self.assertIsNone(self.bash("python3 .swarm/board.py next"))


class Hooks(Case):
    """What each tool sends and what it gets back."""

    def test_arrival_briefing(self):
        self.ok("post", "the API moved to /v2", me=self.join("ann"))
        for tool, start in (("claude", "SessionStart"), ("codex", "SessionStart"), ("gemini", "SessionStart")):
            text = context(self.hook(tool, start, "s-" + tool, source="startup"))
            self.assertIn("On it you are %s-1" % tool, text)
            self.assertIn("Ship the orders page", text)
            self.assertEqual("--as gemini-1" in text, tool == "gemini")   # its shell does not know the session
            self.assertLess(len(text), 9000)

    def test_news_rides_on_tool_results(self):
        self.hook("claude", "SessionStart")
        a = self.join("ann")
        self.ok("post", "the build is red", me=a)
        read = dict(tool_name="Read", tool_input={"file_path": self.path("README.md")})
        self.assertIn("the build is red", context(self.hook("claude", "PostToolUse", **read)))
        self.assertIsNone(self.hook("claude", "PostToolUse", **read))

    def test_edit_of_a_reserved_file_is_denied_in_every_dialect(self):
        self.ok("claim", "src/api", "--why", "orders", me=self.join("ann"))
        f = self.path("src/api/a.py")
        self.assertIn("reserved by ann", reason(self.edit("src/api/a.py")))
        patch = "*** Begin Patch\n*** Update File: src/api/a.py\n@@\n-a\n+b\n*** End Patch"
        self.assertIn("reserved by ann", reason(self.hook("codex", "PreToolUse", "c1", tool_name="apply_patch",
                                                          tool_input={"command": patch})))
        r = self.hook("gemini", "BeforeTool", "g1", tool_name="write_file", tool_input={"file_path": f})
        self.assertEqual(r["decision"], "deny")
        self.assertIn("reserved by ann", r["reason"])
        self.hook("opencode", "SessionStart", "o1")
        r = self.hook("opencode", "PreToolUse", "o1", tool_name="edit", tool_input={"filePath": f})
        self.assertIn("reserved by ann", r["deny"])
        goose = dict(tool_name="developer__write", tool_input={"path": f}, working_dir=self.root)
        self.assertIn("one-time notice", json.dumps(self.goose("PreToolUse", tool_name="shell",
                                                              tool_input={"command": "ls"})))
        r = self.goose("PreToolUse", **goose)
        self.assertEqual(r["decision"], "block")
        self.assertIn("reserved by ann", r["reason"])

    def goose(self, event, session="gs1", **kw):
        code, out = self.b("hook", "goose", stdin=json.dumps(dict(
            {"event": event, "session_id": session, "working_dir": self.root}, **kw)))
        self.assertEqual(code, 0)
        return json.loads(out) if out else None

    def test_grok_build_desktop_runs_the_claude_hooks(self):
        self.ok("claim", "web", me=self.join("ann"))
        kw = dict(conversation_id="k1", cursor_version="3.0")
        r = self.hook("claude", "sessionStart", "x", **kw)
        self.assertIn("you are cursor-1", r["additional_context"])
        r = self.hook("claude", "preToolUse", "x", tool_name="Write",
                      tool_input={"file_path": self.path("web/page.js")}, **kw)
        self.assertEqual(r["permission"], "deny")
        self.assertIn("reserved by ann", r["agent_message"])

    def test_grok_build_terminal_sends_camel_case(self):
        self.ok("claim", "web", me=self.join("ann"))
        def send(event, **kw):
            code, out = self.b("hook", "claude", stdin=json.dumps(dict(
                {"hookEventName": event, "sessionId": "g1", "cwd": self.root}, **kw)))
            return json.loads(out) if out else None
        self.assertIsNone(send("SessionStart"))
        edit = dict(toolName="search_replace", toolInput={"file_path": self.path("web/page.js")})
        r = send("PreToolUse", **edit)
        self.assertEqual(r["decision"], "deny")
        self.assertIn("reserved by ann", r["reason"])
        r = send("PreToolUse", toolName="run_terminal_command", toolInput={"command": "ls"})
        self.assertIn("one-time notice", r["reason"])
        self.assertIn("you are grok-1", r["reason"])
        self.assertIsNone(send("PreToolUse", toolName="run_terminal_command", toolInput={"command": "ls"}))

    def test_first_edit_reserves_the_file(self):
        self.assertIsNone(self.edit("web/page.js"))
        self.assertIn("reserved by claude-1", reason(self.edit("web/page.js", "s2")))
        self.assertIsNone(self.edit("README.md", "s2"))

    def test_stop_lets_go_of_files_reserved_by_editing(self):
        self.edit("web/page.js")
        self.assertIsNone(self.hook("claude", "Stop"))
        self.assertIsNone(self.edit("web/page.js", "s2"))

    def test_important_message_pauses_the_next_edit_once(self):
        self.hook("claude", "SessionStart")
        a = self.join("ann")
        self.ok("post", "just chatting", me=a)
        self.assertIsNone(self.edit("web/page.js"))
        self.ok("ask", "claude-1", "do you still need page.js?", me=a)
        self.assertIn("do you still need", reason(self.edit("web/page.js")))
        self.assertIsNone(self.edit("web/page.js"))
        self.ok("decide", "Two spaces everywhere", me=a)
        self.assertIsNone(self.bash("ls -la"))
        self.assertIn("Two spaces", reason(self.bash("cd web && git commit -m x -- page.js")))
        self.assertIsNone(self.bash("cd web && git commit -m x -- page.js"))

    def test_second_editor_of_a_file_is_told(self):
        self.hook("claude", "SessionStart", "s1")
        self.edit("web/page.js", "s1")
        self.edit("web/page.js", "s1", event="PostToolUse")
        self.hook("claude", "Stop", "s1")
        self.edit("web/page.js", "s2")
        self.edit("web/page.js", "s2", event="PostToolUse")
        self.assertIn("a file you edited too", self.ok("check", me="claude-1"))

    def test_stop_reminds_once_about_loose_ends(self):
        self.hook("claude", "SessionStart")
        self.ok("add", "One", "--mine", me="claude-1")
        r = self.hook("claude", "Stop")
        self.assertEqual(r["decision"], "block")
        self.assertIn("task 1", r["reason"])
        self.assertIsNone(self.hook("claude", "Stop"))
        self.assertIsNone(self.hook("claude", "Stop", stop_hook_active=True))
        self.ok("claim", "web", me="claude-1")
        r = self.hook("gemini", "AfterAgent", "s1")
        self.assertIsNone(r)
        self.assertIn("still hold web", self.hook("claude", "Stop")["reason"])

    def test_session_end_returns_the_task(self):
        self.hook("codex", "SessionStart", "c1")
        self.ok("add", "One", "--mine", me="codex-1")
        self.hook("codex", "SessionEnd", "c1")
        self.assertIn("You have task 1", self.ok("next", me=self.join("bob")))

    def test_subagents_share_the_parents_claim_but_not_each_others(self):
        self.hook("claude", "SessionStart")
        self.ok("claim", "src", me="claude-1")
        one, two = {"agent_id": "a", "agent_type": "x"}, {"agent_id": "b", "agent_type": "x"}
        self.hook("claude", "SubagentStart", **one)
        self.hook("claude", "SubagentStart", **two)
        self.assertIsNone(self.edit("src/api/a.py", **one))
        self.assertIn("reserved by claude-1.1", reason(self.edit("src/api/a.py", **two)))
        self.assertIsNone(self.hook("claude", "SubagentStop", **one))
        self.assertIsNone(self.edit("src/api/a.py", **two))

    def test_files_of_the_board_are_not_edited_by_hand(self):
        self.assertIn("written by the board itself", reason(self.edit(".swarm/BOARD.md")))
        self.assertIsNone(self.edit(".swarm/config.json"))

    def test_files_outside_the_project_are_none_of_our_business(self):
        self.assertIsNone(self.edit("notes.txt", root=self.tmp))

    def test_warn_mode_allows_and_tells(self):
        self.config(enforce="warn")
        self.ok("claim", "web", me=self.join("ann"))
        self.hook("claude", "SessionStart")
        self.assertIsNone(self.edit("web/page.js"))
        self.assertIn("also being changed by ann", context(self.edit("web/page.js", event="PostToolUse")))
        self.assertIsNone(self.edit("web/page.js", event="PostToolUse"))

    def test_broken_input_never_breaks_the_tool(self):
        for junk in ("", "[]", "null", "{", '{"hook_event_name": 5}', '{"session_id": "x"}'):
            r = subprocess.run([sys.executable, SRC, "hook", "claude"], input=junk.encode(), cwd=self.root,
                               env={**clean_env(), "SWARM_BOARD_DEBUG": ""}, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE)
            self.assertEqual((r.returncode, r.stdout), (0, b""), junk)

    def test_silent_where_there_is_no_board(self):
        self.assertIsNone(self.hook("claude", "SessionStart", cwd=self.tmp))


class GitGuard(Case):
    def setUp(self):
        super().setUp()
        self.hook("claude", "SessionStart", "s1")
        self.edit("src/api/a.py", "s2")                       # claude-2 has unfinished work
        self.write("src/api/a.py", "half done\n")
        self.edit("src/api/a.py", "s2", event="PostToolUse")

    def test_tree_wide_commands_are_stopped(self):
        for c in ("git add -A", "git add .", "git commit -am wip", "git stash", "git reset --hard HEAD",
                  "git checkout .", "git restore .", "git clean -fd", "git checkout other", "git switch -c new",
                  "cd web && git add -A && git commit -m x", "git -C . add --all"):
            self.assertIn("claude-2", reason(self.bash(c)), c)

    def test_careful_commands_pass(self):
        for c in ("git add web/page.js", "git commit -m 'git add -A' -- web/page.js", "git status", "git diff",
                  "git stash list", "git stash push -- web/page.js", "git checkout -- web/page.js", "git log --all",
                  "git worktree add ../w other", "git clean -n", "echo git add -A"):
            self.assertIsNone(self.bash(c), c)

    def test_own_work_only(self):
        git(self.root, "checkout", "--", "src/api/a.py")
        self.assertIsNone(self.bash("git add -A"))

    def test_add_dot_in_another_folder(self):
        self.assertIsNone(self.bash("git add .", cwd=self.path("web")))
        self.assertIn("claude-2", reason(self.bash("git add .", cwd=self.path("src"))))

    def test_shell_writes_to_reserved_files(self):
        self.ok("claim", "web", me=self.join("ann"))
        for c in ("echo x > web/page.js", "sed -i '' 's/a/b/' web/page.js", "rm -rf web", "cp README.md web/r.md",
                  "cat <<'EOF' > web/new.js\nhi\nEOF", "echo x | tee web/log"):
            self.assertIn("reserved by ann", reason(self.bash(c)), c)
        for c in ("cat web/page.js", "grep -r x web 2>/dev/null", "echo 'x > web/page.js'", "cp web/page.js /tmp/x"):
            self.assertIsNone(self.bash(c), c)

    def test_comments_and_heredocs_hide_nothing(self):
        self.ok("claim", "web", me=self.join("ann"))
        for c in ("ls  # let's look\necho x > web/page.js  # that's it", "cat <<'E'OF\nE\nEOF\nrm web/page.js",
                  "cat <<EOF\nit's\nEOF\nrm web/page.js", "echo a#b > web/page.js"):
            self.assertIn("reserved by ann", reason(self.bash(c)), c)
        for c in ("ls  # rm web/page.js", "# don't: rm web/page.js", "cat <<'EOF'\nrm web/page.js\nEOF",
                  "echo 'a # b' && ls"):
            self.assertIsNone(self.bash(c), c)

    def test_guard_can_be_switched_off(self):
        self.config(git_guard=False)
        self.assertIsNone(self.bash("git add -A"))


class Worktrees(Case):
    def setUp(self):
        super().setUp()
        self.wt = os.path.join(self.tmp, "wt")
        git(self.root, "worktree", "add", "-q", "-b", "side", self.wt)

    def test_worktree_uses_the_board_of_the_main_checkout(self):
        self.ok("claim", "src/api", me=self.join("ann"))
        self.ok("join", "--name", "bob", cwd=self.wt)
        self.assertIn("reserved by ann", self.no("claim", "src/api/a.py", me="bob", cwd=self.wt))
        self.assertFalse(os.path.exists(os.path.join(self.wt, ".swarm", "board.db")))

    def test_same_file_in_two_worktrees_is_a_merge_not_an_overwrite(self):
        self.edit("web/page.js", "s1")
        self.edit("web/page.js", "s1", event="PostToolUse")
        self.assertIsNone(self.edit("web/page.js", "s2", root=self.wt, cwd=self.wt))
        self.assertIn("in another worktree", context(self.edit("web/page.js", "s2", root=self.wt, cwd=self.wt,
                                                               event="PostToolUse")))
        self.assertIn("expect a merge", self.ok("check", me="claude-1"))

    def test_git_in_a_worktree_concerns_only_that_worktree(self):
        self.edit("src/api/a.py", "s2")
        self.write("src/api/a.py", "half done\n")
        self.edit("src/api/a.py", "s2", event="PostToolUse")
        self.assertIsNone(self.bash("git add -A", cwd=self.wt))
        self.assertIn("claude-1", reason(self.bash("git add -A", "s3")))


class Races(Case):
    """Real processes against one board."""

    def crowd(self, n, *args):
        env = clean_env()
        cmd = [sys.executable, self.path(".swarm", "board.py"), *args]
        ps = [subprocess.Popen([a.replace("{i}", str(i)) for a in cmd], cwd=self.root, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for i in range(n)]
        return [(p.communicate()[0].decode(), p.returncode) for p in ps]

    def test_joining_at_once_gives_different_names(self):
        out = self.crowd(12, "join", "--harness", "hermes")
        names = {re.search(r"you are (\S+)\.", o).group(1) for o, _ in out}
        self.assertEqual(len(names), 12)

    def test_one_winner_per_file_and_per_task(self):
        for i in range(12):
            self.join("a%d" % i)
        out = self.crowd(12, "claim", "web/page.js", "--as", "a{i}")
        self.assertEqual(sorted(c for _, c in out), [0] + [1] * 11, out)
        for i in range(5):
            self.ok("add", "Task %d" % i, me="a0")
        out = self.crowd(12, "next", "--as", "a{i}")
        got = [re.search(r"You have task (\d+)", o).group(1) for o, c in out if c == 0]
        self.assertEqual(sorted(got), ["1", "2", "3", "4", "5"], out)

    def test_no_message_is_lost(self):
        self.join("reader")
        for i in range(12):
            self.join("a%d" % i)
        self.ok("check", me="reader")
        self.assertTrue(all(c == 0 for _, c in self.crowd(12, "post", "message-{i}-end", "--as", "a{i}")))
        log = self.ok("log", "--last", "100")
        for i in range(12):
            self.assertIn("message-%d-end" % i, log)

    def test_two_hooks_on_one_file(self):
        env = clean_env()
        ps = []
        for i in range(8):
            p = subprocess.Popen([sys.executable, self.path(".swarm", "board.py"), "hook", "claude"], cwd=self.root,
                                 env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            ps.append(p)
        for i, p in enumerate(ps):
            p.stdin.write(json.dumps({"hook_event_name": "PreToolUse", "session_id": "s%d" % i, "cwd": self.root,
                                      "tool_name": "Write",
                                      "tool_input": {"file_path": self.path("web/page.js")}}).encode())
            p.stdin.close()
        out = [p.stdout.read() for p in ps]
        for p in ps:
            p.stdout.close()
            p.wait()
        self.assertEqual(sum(b"deny" not in o for o in out), 1, out)


class Setup(Case):
    def test_every_tool_gets_its_files_and_loses_only_them(self):
        mine = {"model": "opus", "hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [
            {"type": "command", "command": "npm run lint"}]}]}, "permissions": {"allow": ["Bash(ls)"]}}
        self.write(".claude/settings.json", json.dumps(mine))
        self.write("AGENTS.md", "# My project\n\nUse tabs.\n")
        tools = ("claude", "codex", "opencode", "gemini", "goose")
        for _ in range(2):                                        # twice: nothing doubles
            self.ok("install", *tools, "--allow-cli")
        cfg = json.loads(self.read(".claude/settings.json"))
        self.assertEqual(len(cfg["hooks"]["PostToolUse"]), 2)
        self.assertEqual(cfg["hooks"]["PostToolUse"][0]["hooks"][0]["command"], "npm run lint")
        self.assertEqual(cfg["permissions"]["allow"], ["Bash(ls)", "Bash(python3 .swarm/board.py *)"])
        self.assertEqual(self.read("AGENTS.md").count("swarm-board:start"), 1)
        for f in (".codex/hooks.json", ".gemini/settings.json", ".agents/plugins/swarm-board/hooks/hooks.json"):
            self.assertIn("swarm-board.py", self.read(f))
        out = self.ok("doctor")
        for t in tools:
            self.assertIn("%s: hook matches" % t, out)
        self.ok("uninstall", "--all")
        self.assertEqual(json.loads(self.read(".claude/settings.json")), mine)
        self.assertEqual(self.read("AGENTS.md"), "# My project\n\nUse tabs.\n")
        left = git(self.root, "status", "--porcelain", "-uall").split("\n")
        self.assertEqual(sorted(x[3:] for x in left if x and ".swarm/" not in x),
                         [".claude/settings.json", "AGENTS.md"])

    def test_missing_script_is_not_a_refusal(self):
        """Exit code 2 means "block" to every tool, and it is also what python returns for a missing file."""
        self.ok("install", "claude", "codex", "gemini", "goose")
        for tool in ("claude", "codex", "gemini", "goose"):
            config, shim = board.hook_layout(tool)[:2]
            cmds = {h["command"] for groups in json.loads(self.read(config))["hooks"].values()
                    for g in groups for h in g["hooks"]}
            self.assertEqual(len(cmds), 1)
            env = clean_env(CLAUDE_PROJECT_DIR=self.root, GEMINI_PROJECT_DIR=self.root,
                            PLUGIN_ROOT=self.path(".agents/plugins/swarm-board"))
            event = {"hook_event_name": "SessionStart", "event": "SessionStart", "session_id": "s", "cwd": self.root}
            run = lambda: subprocess.run(["sh", "-c", list(cmds)[0]], cwd=self.root, env=env, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, input=json.dumps(event).encode())
            r = run()
            self.assertEqual((r.returncode, r.stderr), (0, b""), tool)
            self.assertIn(tool + "-1", self.ok("status"))
            os.remove(self.path(shim))
            r = run()
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""), tool)

    def test_settings_with_comments_are_left_alone(self):
        text = '{\n  // my comment\n  "model": "x"\n}\n'
        self.write(".gemini/settings.json", text)
        self.assertIn("not plain JSON", self.no("install", "gemini"))
        self.assertEqual(self.read(".gemini/settings.json"), text)

    def fresh(self, name, files, *args):
        """Another project with these files (as bytes), and what `init` said there."""
        root = os.path.join(self.tmp, name)
        for f, raw in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, f)), exist_ok=True)
            with open(os.path.join(root, f), "wb") as out:
                out.write(raw)
        return root, self.b("init", "--here", *args, cwd=root)

    def raw(self, root, name):
        with open(os.path.join(root, name), "rb") as f:
            return f.read()

    def test_files_in_another_encoding_stay(self):
        latin, wide = "# R\u00e8gles\n- r\u00e9pondre\n".encode("latin-1"), '{"model": "opus"}'.encode("utf-16")
        for i, (name, raw) in enumerate((("AGENTS.md", latin), ("GEMINI.md", latin), (".claude/settings.json", wide),
                                         (".codex/hooks.json", wide), (".gemini/settings.json", wide))):
            root, (code, out) = self.fresh("enc%d" % i, {name: raw}, "--for", "claude,codex,gemini")
            self.assertEqual(code, 1, out)
            self.assertIn("is not UTF-8 text, so it was left alone", out)
            self.assertEqual(self.raw(root, name), raw)
            self.assertFalse(os.path.exists(os.path.join(root, ".swarm")), "nothing may be written before the refusal")

    def test_uninstall_leaves_the_files_as_they_were(self):
        agents = (b"# Mine\n", b"# Mine", b"# Mine\r\n\r\nRules\r\n", b"", b"\n\n# Mine\n\n\n", b"\xef\xbb\xbf# Mine\n")
        config = (b'{\n    "model": "opus",\n    "permissions": {"allow": ["Bash(ls:*)", "Read"]}\n}', b"{}",
                  b'{"model":"opus"}\n', b'{\r\n\t"env": {"A": "1"}\r\n}\r\n', b"{}\n", b'{"a": [1,\n 2]}')
        for i, (a, b) in enumerate(zip(agents, config)):
            files = {"AGENTS.md": a, "GEMINI.md": a, ".claude/settings.json": b, ".codex/hooks.json": b, ".gemini/settings.json": b}
            root, (code, out) = self.fresh("same%d" % i, files, "--for", "claude,codex,gemini", *(["--allow-cli"] if i % 2 else []))
            self.assertEqual(code, 0, out)
            self.assertIn(b"swarm-board:start", self.raw(root, "AGENTS.md"))
            self.assertIn("SessionStart", json.loads(self.raw(root, ".claude/settings.json").decode())["hooks"])
            here = {f: self.raw(root, f) for f in files}
            self.ok("install", "claude", "codex", "gemini", cwd=root)
            self.assertEqual({f: self.raw(root, f) for f in files}, here, "a second install changes nothing")
            self.ok("uninstall", "--all", cwd=root)
            for name, raw in files.items():
                self.assertEqual(self.raw(root, name), raw, (i, name))

    def test_uninstall_goes_on_after_a_file_it_cannot_change(self):
        self.ok("install", "claude", "codex", "opencode")
        with open(self.path(".claude/settings.json"), "a") as f:
            f.write("// broken")
        code, out = self.b("uninstall", "--all")
        self.assertEqual(code, 1)
        self.assertIn("Left: .claude/settings.json is not plain JSON", out)
        for f in (".codex", ".opencode", "AGENTS.md"):
            self.assertFalse(os.path.exists(self.path(f)), f)

    def test_a_hook_next_to_ours_stays(self):
        self.ok("install", "claude")
        d = json.loads(self.read(".claude/settings.json"))
        mine = {"type": "command", "command": "my-check"}
        d["hooks"]["PostToolUse"][0]["hooks"].append(mine)
        self.write(".claude/settings.json", json.dumps(d))
        self.ok("install", "claude")
        self.assertIn(mine, [h for g in json.loads(self.read(".claude/settings.json"))["hooks"]["PostToolUse"] for h in g["hooks"]])
        self.ok("uninstall", "claude")
        self.assertEqual(json.loads(self.read(".claude/settings.json"))["hooks"], {"PostToolUse": [
            {"matcher": "*", "hooks": [mine]}]})

    def test_a_config_with_a_mistake_is_not_replaced(self):
        text = '{"lease": 45,}'
        self.write(".swarm/config.json", text)
        self.assertIn(".swarm/config.json is not valid JSON", self.no("init"))
        self.assertEqual(self.read(".swarm/config.json"), text)

    def test_hook_runs_only_the_version_it_was_installed_with(self):
        self.ok("install", "claude")
        shim = self.path(".claude/hooks/swarm-board.py")
        go = lambda: subprocess.run([sys.executable, "-I", shim, "claude"], cwd=self.root, env=clean_env(),
                                    input=json.dumps({"hook_event_name": "SessionStart", "session_id": "s",
                                                      "cwd": self.root}).encode(), stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
        self.assertIn(b"claude-1", go().stdout)
        self.write(".swarm/board.py", self.read(".swarm/board.py") + "\nprint('changed')\n")
        r = go()
        self.assertEqual((r.returncode, r.stdout), (0, b""))
        self.assertIn(b"not the version", r.stderr)
        self.assertIn("FIX", self.b("doctor")[1])
        self.ok("init")                                           # deploys the original again and pins it
        self.assertIn(b"swarm-board", go().stdout)

    def test_init_again_keeps_the_board_and_edited_rules(self):
        self.ok("add", "Keep me", me=self.join("ann"))
        self.write(".swarm/RULES.md", "our own rules\n")
        self.assertIn("kept", self.ok("init"))
        self.assertEqual(self.read(".swarm/RULES.md"), "our own rules\n")
        self.assertIn("Keep me", self.ok("status"))
        self.ok("init", "--fresh", "--goal", "Next goal")
        self.assertNotIn("Keep me", self.ok("status"))
        self.assertEqual(len(os.listdir(self.path(".swarm/archive"))), 1)

    def test_live_state_stays_out_of_git(self):
        self.ok("view")
        self.ok("add", "x", me=self.join("ann"))
        files = git(self.root, "status", "--porcelain", "-uall")
        self.assertIn(".swarm/RULES.md", files)
        self.assertNotIn("board.db", files)
        self.assertNotIn("board.html", files)

    def test_no_board_yet(self):
        self.assertIn("There is no board", self.no("check", cwd=self.tmp))

    def test_home_folder_is_refused(self):
        self.assertIn("home folder", self.no("init", cwd=self.tmp, env={"HOME": self.tmp}))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, ".swarm")))

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "needs file permissions")
    def test_read_only_session_can_still_look(self):
        a = self.join("ann")
        self.ok("add", "Visible", me=a)
        home = self.path(".swarm")
        os.chmod(self.path(".swarm/board.db"), 0o444)
        os.chmod(home, 0o555)
        try:
            self.assertIn("Visible", self.ok("status"))
            self.ok("check", me=a)
            self.assertIn("read-only", self.no("claim", "web", me=a))
            self.assertIsNone(self.edit("web/page.js"))
        finally:
            os.chmod(home, 0o755)
            os.chmod(self.path(".swarm/board.db"), 0o644)


class Pages(Case):
    def test_board_text_is_escaped(self):
        a = self.join("ann")
        self.ok("post", "<img src=x onerror=alert(1)> | pipe", me=a)
        self.ok("add", "<b>bold</b> | title", me=a)
        self.ok("view")
        page = self.read(".swarm/board.html")
        self.assertNotIn("<img", page)
        self.assertNotIn("<b>bold", page)
        self.assertIn("&lt;b&gt;bold", page)
        self.assertIn("\\| title", self.read(".swarm/BOARD.md"))

    def test_page_follows_the_board(self):
        self.ok("init", "--lang", "ru")
        a = self.join("ann")
        self.ok("add", "Write docs", "--mine", me=a)
        page = self.read(".swarm/board.html")
        self.assertIn("Write docs", page)
        self.assertIn("Задачи", page)
        self.assertNotIn("http", page.replace("http-equiv", ""))

    def test_wait(self):
        a, b = self.join("ann"), self.join("bob")
        self.ok("claim", "web", me=a)
        self.no("claim", "web", me=b)
        self.no("wait", "--timeout", "1", me=b)
        self.ok("release", "web", me=a)
        self.assertIn("free now", self.ok("wait", "--timeout", "1", me=b))
        self.ok("add", "Docs", me=a)
        self.assertIn("Task 1 can start now", self.ok("wait", "--timeout", "1", me=b))

    def test_return_after_silence(self):
        self.config(stale=0.005)
        a = self.join("ann")
        self.ok("add", "One", "--mine", me=a)
        time.sleep(0.5)
        b = self.join("bob")
        self.ok("next", me=b)
        self.assertIn("bob has it now", self.ok("check", me=a))


class Repository(unittest.TestCase):
    """The texts promise what the program does."""

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def text(self, *p):
        with open(os.path.join(self.root, *p), encoding="utf-8") as f:
            return f.read()

    def test_one_version_everywhere(self):
        self.assertEqual(json.loads(self.text(".claude-plugin", "plugin.json"))["version"], board.VERSION)
        self.assertIn('version: "%s"' % board.VERSION, self.text("skills", "swarm-board", "SKILL.md"))

    def test_skill_header(self):
        head = self.text("skills", "swarm-board", "SKILL.md").split("---")[1]
        self.assertIn("\nname: swarm-board\n", head)
        self.assertLessEqual(len(re.search(r"^description: (.*)$", head, re.M).group(1)), 1024)
        json.loads(self.text(".claude-plugin", "marketplace.json"))

    def test_every_command_in_the_texts_exists(self):
        known = set(re.findall(r'cmd\("([a-z]+)"', self.text("skills", "swarm-board", "scripts", "board.py")))
        self.assertGreater(len(known), 25)
        for f in (("README.md",), ("README.ru.md",), ("AGENTS.md",), ("skills", "swarm-board", "SKILL.md"),
                  ("skills", "swarm-board", "references", "tools.md"),
                  ("skills", "swarm-board", "references", "launching.md")):
            for c in re.findall(r"python3 \S*board\.py ([a-z]+)", self.text(*f)):
                self.assertIn(c, known | {"hook"}, f)
        for c in known:
            self.assertRegex(self.text("README.md"), r"`%s\b" % c)

    def test_links_inside_the_repository(self):
        for d, _, files in os.walk(self.root):
            for f in files:
                if f.endswith(".md") and ".git" + os.sep not in d + os.sep:
                    for link in re.findall(r"\]\(([^)#:]+)\)", self.text(d, f)):
                        self.assertTrue(os.path.exists(os.path.join(d, link)), "%s: %s" % (f, link))


if __name__ == "__main__":
    unittest.main()
