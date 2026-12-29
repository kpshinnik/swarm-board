# How each tool works with the board

Read this when you connect a tool, when an agent does not hear the others, or before you promise the user
what a mixed swarm can do.

- [What works where](#what-works-where)
- [Notes for each tool](#notes-for-each-tool)
- [What the hooks do](#what-the-hooks-do)
- [Settings](#settings)
- [When something is off](#when-something-is-off)
- [A tool that is not on the list](#a-tool-that-is-not-on-the-list)

## What works where

| Tool | News without asking | Edit of a reserved file | Name on the board | Tested |
|---|---|---|---|---|
| Claude Code | at start, with your prompt, with every tool result; subagents too | refused | by session; subagents sign with `--as` | live, 2.1.358 |
| Codex | the same | refused, `apply_patch` and shell | by thread, subagents too | live, 0.180.0-alpha.5.1 |
| OpenCode | at start and with every tool result | refused | by session, subagents too | live, 1.18.25 |
| Gemini CLI | at start, with your prompt, with every tool result | refused | signs with `--as` | against the documented hook format |
| Grok Build, desktop (formerly Cursor) | at start and with every tool result | refused | signs with `--as` | against the documented hook format |
| Grok Build, terminal | only when something important waits: the next call pauses once and shows it | refused | signs with `--as` | against the documented hook format |
| goose | the same as the Grok terminal | refused | signs with `--as` | against the documented hook format |
| Anything with a shell | when it runs a board command | only `claim` protects | signs with `--as` | commands only |

"Live" means that real agents in this tool worked on one board together with the others. "Against the documented
hook format" means that the tests feed the hook the input that the tool's documentation describes and check the
answer, but no real session of that tool was run. Run `doctor` after the first session: it shows whether hooks
have fired.

## Notes for each tool

**Claude Code.** Files: `.claude/settings.json`, `.claude/hooks/swarm-board.py`, `.claude/rules/swarm-board.md`. All
subagents of a session share one shell environment, so the hook requires each of them to sign with the name it was
given and refuses a wrong one. `--allow-cli` adds the permission rule `Bash(python3 .swarm/board.py *)`; it takes
effect after the person has accepted the trust dialog for this folder.

**Codex.** Files: `.codex/hooks.json`, `.codex/hooks/swarm-board.py`, `AGENTS.md`. Project hooks run only in a trusted
project and only after a person approves them: open `codex` in the project, type `/hooks`, approve. Changing or
updating the hook asks for approval again. In the `workspace-write` sandbox Codex cannot write to `.git`, so it cannot
commit on its own: let another agent or the person commit, or approve the commit. In a linked worktree the board is
outside the sandbox: start Codex with `--add-dir /path/to/main/checkout/.swarm`.

**OpenCode.** Files: `.opencode/plugins/swarm-board.js`, `.opencode/swarm-board.py`, `AGENTS.md`. The plugin puts the
agent's name into the shell as `SWARM_AGENT`, so commands need no signature.

**Gemini CLI.** Files: `.gemini/settings.json`, `.gemini/hooks/swarm-board.py`, `GEMINI.md`. Gemini warns before it runs
new or changed project hooks. `settings.json` with comments is left untouched, and the installer says so.

**Grok Build.** Uses the files of Claude Code: `init --for grok` writes those. In the desktop app the switch "Include
Third-Party Plugins, Skills, and Other Configs" must be on (it is by default). In the terminal version a person
approves project hooks once: `/hooks-trust`.

**goose.** Files: `.agents/plugins/swarm-board/`. goose has no way to hand a hook's text to the model except in a
refusal. So the first command of a session is paused once with the briefing, and later a call is paused only when a
question, a decision or a blocker is waiting. The same call goes through when it is repeated.

## What the hooks do

| Moment | What happens |
|---|---|
| Session or subagent starts, is resumed or compacted | The agent gets a name and a short briefing: goal, who is here, the last six decisions and how to see earlier ones, the main rules, messages it has not read |
| Before an edit | The file is reserved for this agent until it stops, at most until 10 minutes after its last edit; if someone else holds it, the edit is refused with the name of the holder and what to do instead |
| Before an edit, a commit or a push | If an unread question, decision or blocker is waiting, the call pauses once and shows it |
| Before a shell command | Refused if it plainly writes to a reserved file. `cd`, `git -C`, redirections, `bash -c` and the exact targets of `cp` and `mv` are followed, whatever is computed at run time is not |
| Before a git command that reaches everyone's files (`add -A`, `commit -a`, `stash`, `reset --hard`, `checkout .`, `clean`, switching branches) | Refused if it would hit uncommitted work of another agent, or the files of the board. A file belongs to whoever has claimed it, otherwise to whoever wrote it last and has not committed it since |
| After any tool call | New messages and changes are added to the result, about 1,500 characters at most. What is shortened names the command for the rest |
| Before the agent stops | One reminder if it still owns a task, holds files or owes an answer (not in OpenCode: its plugins cannot keep a session going) |
| Session ends, or 45 minutes of silence | Files are released, unfinished tasks go back to the queue. While the whole computer sleeps the clock stands still (macOS, Linux) |

One hook call takes about 50 ms with a recent Python and about 110 ms with the system Python 3.9 of macOS. If
anything goes wrong inside a hook, it stays silent and the tool goes on.

## Settings

`.swarm/config.json`, shared through git:

| Key | Default | Meaning |
|---|---|---|
| `lease` | 20 | minutes a claim lives without a sign of life from its owner |
| `auto_lease` | 10 | minutes a file reserved by editing it stays reserved after the last edit |
| `stale` | 45 | minutes of silence before an agent counts as gone |
| `enforce` | `block` | `warn` lets the edit through and tells both sides, `off` does nothing |
| `git_guard` | `true` | the check of shell commands and tree-wide git commands |
| `lang` | `en` | `ru` for the page for people in Russian |

A value that makes no sense is replaced by the default, and `doctor` says which one.

Environment: `SWARM_BOARD_ROOT` points to the board from anywhere, `SWARM_AGENT` names the caller,
`SWARM_BOARD_GUARD=off` switches the shell check off for one session, `SWARM_BOARD_DEBUG=1` shows errors of a hook.

## When something is off

Start with `python3 .swarm/board.py doctor`. It checks Python, the database, that the hooks match `board.py`, and
when hooks last fired in each tool.

| You see | Reason and cure |
|---|---|
| "no working hooks yet" for a tool that is running | Codex and the Grok terminal wait for a person: `/hooks`, `/hooks-trust`. Others: restart the session, hooks are read at the start |
| "board.py is not the version this hook was installed with" | Someone changed or updated `.swarm/board.py`. If it was you: `python3 .swarm/board.py install TOOL`. If nobody did, look at the change first: hooks run it on the user's machine |
| "The board is read-only from here" | A sandbox. Codex: `--add-dir PATH/.swarm`. A read-only session can still use `status`, `log`, `task` |
| "The board does not know who is calling" | `join` once, then `--as NAME` |
| A file is held by an agent that has crashed | Nothing to do: the claim expires. In a hurry, the person can run `leave --as NAME` for it |
| Refused, though the agent must edit this very file | `ask` the holder to release it. The holder runs `release PATH` with the path as it was reserved: whoever holds `src` lets go of all of `src` and then claims the part that is still needed |
| "would take away the board itself" | `.swarm/` or the hooks are not in git yet. Commit them, or leave them out of the command as the message says |
| "there is no board on `BRANCH`" | Switching would remove the board from under everyone. Use a worktree, or bring the board to that branch first |
| "The board database is damaged" | `init --fresh` puts the file aside in `.swarm/archive/` and starts an empty board |
| "has N characters, the board takes M here" | Nothing is cut silently. Put the text into a file and name the file |
| "not plain JSON" on install | The settings file has comments. Add the hook by hand from a fresh folder (`init` there shows it), or remove the comments |
| Two agents do the same thing | One of them works around the board. Check that its instructions contain the block from `AGENTS.md` |

## A tool that is not on the list

Every agent with a shell can use the board: give it the text from `python3 .swarm/board.py invite`.

If the tool has hooks, connect them to `python3 .swarm/board.py hook claude`. The hook reads one JSON object from
stdin and understands both `snake_case` and `camelCase` names: `hook_event_name`, `session_id`, `cwd`, `tool_name`,
`tool_input` with `file_path` or `command`. It answers `snake_case` in the format of Claude Code hooks and `camelCase` in
that of the Grok terminal (`{"decision": "deny", "reason": "..."}`), and stays silent when everything is fine.
