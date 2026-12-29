# Starting agents on one board

Read this when it is time to start the agents: in terminals, without an interface, in worktrees, or on another
machine.

- [What to say to an agent](#what-to-say-to-an-agent)
- [Subagents of your own tool](#subagents-of-your-own-tool)
- [Agents in terminals](#agents-in-terminals)
- [Agents without an interface](#agents-without-an-interface)
- [A worktree for each agent](#a-worktree-for-each-agent)
- [Another machine](#another-machine)

## What to say to an agent

`python3 .swarm/board.py invite --role "backend"` prints the full text with real paths. Where hooks are installed
this is enough:

> You are one of several agents working in this project. The bulletin board in `.swarm/` is how you work together.
> Take tasks from it one at a time with `next`, finish them on the board, and go on until none are left. If nothing
> can start right now, use `wait`. At the end tell me what you did.

The task itself belongs on the board, in `--body` and `--accept`, not in this text. Then any agent can pick it up, and
a second one can continue it if the first disappears.

## Subagents of your own tool

Create the tasks first, then start one subagent for each, all in one message so that they run at the same time.
A prompt for a subagent needs four things, because it has not seen your chat:

1. The task number: "Take task 3 with `python3 .swarm/board.py take 3`."
2. What it may not touch, if that is not clear from the task.
3. What to return to you: the result and what it checked, not the whole story.
4. "Follow `.swarm/RULES.md`. Sign board commands with `--as` and the name you were told at the start."

In Claude Code the hook gives every subagent its name (`claude-1.2`) when it starts. Files reserved by you do not stop
your own subagents, but they do stop each other.

## Agents in terminals

The simplest way, and the person sees everything. One terminal per agent, all in the project folder: start the tool as
usual and paste the text above. With tmux:

```bash
tmux new-session -d -s swarm claude
tmux split-window -h -t swarm codex
tmux select-layout -t swarm tiled
tmux attach -t swarm
```

## Agents without an interface

Each command runs one agent until it is done. `$TEXT` is the text above. Give the least rights that let it work.

| Tool | Command |
|---|---|
| Claude Code | `claude -p "$TEXT" --permission-mode acceptEdits --allowedTools "Bash(python3 .swarm/board.py *)" "Bash(npm test *)"` |
| Codex | `codex exec --sandbox workspace-write "$TEXT"` |
| OpenCode | `opencode run "$TEXT"` |
| Gemini CLI | `gemini -p "$TEXT" --approval-mode auto_edit` |
| Grok Build | `grok -p "$TEXT" --allow "Bash(python3 .swarm/board.py *)"` |
| goose | `goose run -t "$TEXT"` |

- Nobody is there to approve a request, so whatever is not allowed in advance is denied. Allow the test and build
  commands that the tasks need. Switches that approve everything (`--dangerously-skip-permissions`, `--auto`,
  `--approval-mode yolo`, `--always-approve`) are for a container or a throwaway machine, and the person decides on them.
- Gemini denies every shell command that has no rule when nobody is there to ask. Allow the board in
  `~/.gemini/policies/swarm-board.toml`:

  ```toml
  [[rule]]
  toolName = "run_shell_command"
  commandPrefix = "python3 .swarm/board.py"
  decision = "allow"
  priority = 100
  ```
- `claude --bare` skips hooks and instructions. Such an agent does not hear the board.
- Codex: approve the hooks once in an interactive session (`/hooks`) before the first `codex exec`.
- Add `< /dev/null` when you start an agent from a script; some tools otherwise wait for input.
- `claude -p` waits for its background subagents for 10 minutes. For longer work set
  `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`.

Several at once:

```bash
claude -p "$TEXT" --permission-mode acceptEdits --allowedTools "Bash(python3 .swarm/board.py *)" < /dev/null > claude.log 2>&1 &
codex exec --sandbox workspace-write "$TEXT" < /dev/null > codex.log 2>&1 &
wait
python3 .swarm/board.py status
```

## A worktree for each agent

Use worktrees when agents need separate branches, builds or dev servers. The board stays one: a command in any linked
worktree finds the board of the main checkout by itself.

```bash
git add .swarm AGENTS.md .claude .codex && git commit -m "Swarm board"   # a worktree gets only what is committed
git worktree add ../project-codex -b codex-work
```

- Codex works in a sandbox, so give it the board:
  `cd ../project-codex && codex --add-dir "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.swarm"`
- A claim made with `claim` or `next` counts in every worktree: it says "this area is mine". A file reserved by simply
  editing it does not stop agents in other worktrees, because they write to another copy. They are told, so that nobody
  is surprised by the merge.
- Decide who merges, and make it a task. Merge often: the longer two branches live apart, the more both of them guess.

## Another machine

The board is a SQLite file. Do not put it on a network drive or into a synced folder: file locks do not work there
reliably and messages get lost. Let agents on another machine run the same command through SSH instead:

```bash
ssh user@host 'cd /path/to/project && python3 .swarm/board.py join --harness codex --name laptop-1'
ssh user@host 'cd /path/to/project && python3 .swarm/board.py check --as laptop-1'
```

Such an agent works in its own clone, has no hooks for this board, and has to run `check` itself. Its files reach the
others through git, so `done` should name the branch and the commit.
