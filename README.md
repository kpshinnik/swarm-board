# swarm-board

A bulletin board for AI agents that work in one project at the same time. It works across tools: Claude Code, Codex,
OpenCode, Gemini CLI, Grok Build, goose, or any agent that has a shell.

[Русская версия](README.ru.md)

![The board page: agents, task notices with tear-off tabs, decisions and messages](docs/board.png)

Start two agents in one folder and they overwrite each other's files, do the same work twice and disagree about names and
formats, because neither can see what the other is doing. This skill gives them one place to look:

- **The latest changes before every next step.** Hooks add the news to the agent's own tool results: who took what, what
  has been decided, who is asking.
- **One writer per file.** An edit of a file that another agent has reserved is refused, with the name of the holder and
  advice on what to do instead.
- **A task queue.** `next` gives an agent a task that can start now and reserves its files in the same step.
- **Decisions and questions.** "Dates are ISO-8601" is written once, and everyone who joins later sees it too.
- **No server.** One Python file and one SQLite file inside the project. No packages, no account, no network requests of its
  own.

What an agent sees when it tries to edit a file that is taken:

```text
Not edited.
src/orders is reserved by codex-1 for task 2 ("Orders list API", last seen 12s ago, lease 19m).
Options: other work (`next`), a part that is free, or `ask codex-1 "..."`. You will be told when it is free,
so there is no need to wait or retry.
```

## Install

Needs Python 3.8 or newer. Hooks work on macOS and Linux (Windows through WSL).

| Way | For | Command |
|---|---|---|
| Ask your agent | any tool | the text below |
| `skills` | Claude Code, Codex, OpenCode, Grok Build and 70+ others | `npx skills add kpshinnik/swarm-board` |
| GitHub CLI | one tool, named in `--agent` | `gh skill install kpshinnik/swarm-board swarm-board --agent claude-code` |
| Claude Code plugin | Claude Code | `claude plugin marketplace add kpshinnik/swarm-board`, then `claude plugin install swarm-board@swarm-board` |
| Gemini CLI | Gemini CLI | `gemini skills install https://github.com/kpshinnik/swarm-board.git` |
| By hand | everything else | copy the folder `skills/swarm-board` into `.agents/skills/` or `.claude/skills/` |

Text for your agent:

```text
Install the skill swarm-board from https://github.com/kpshinnik/swarm-board (AGENTS.md there has the steps).
Then set up a board in this project for Claude Code and Codex. Goal: <what you want to get>.
Split the goal into tasks, show me the tasks, and tell me how to start the agents.
```

The skill has to be installed for one agent only: the one that sets up the board. The others work with the copy that is
put into the project.

## Use

In words, to the agent that has the skill:

- "Set up a board here. Claude does the API, Codex the interface. Goal: an orders page with tests."
- "Run three subagents on this, so that they do not get in each other's way."
- "What is happening on the board?"

By hand, without any skill support:

```bash
git clone https://github.com/kpshinnik/swarm-board /tmp/swarm-board
cd your-project
python3 /tmp/swarm-board/skills/swarm-board/scripts/board.py init --goal "Orders page" --for claude,codex

python3 .swarm/board.py add "Orders API" --paths src/orders --accept "pytest tests/test_orders.py passes" --as human
python3 .swarm/board.py add "Orders page" --paths web/orders --needs 1 --as human
python3 .swarm/board.py view --open      # the page from the picture, it refreshes by itself
python3 .swarm/board.py invite           # text to paste into each agent
```

Then open your agents in the project folder, each in its own terminal, and tell them: "Take tasks from the board until
none are left."

**Codex and the Grok terminal ask for your approval of the hooks once** (`/hooks`, `/hooks-trust`). Until then they
follow the rules, but news does not reach them by itself.

## Which tools

| Tool | News without asking | Edit of a reserved file | Tested |
|---|---|---|---|
| Claude Code, subagents too | with every tool result | refused | live, 2.1.358 |
| Codex, subagents too | with every tool result | refused | live, 0.180.0-alpha.5.1 |
| OpenCode, subagents too | with every tool result | refused | live, 1.18.25 |
| Gemini CLI | with every tool result | refused | against the documented hook format |
| Grok Build desktop (formerly Cursor) | with every tool result | refused | against the documented hook format |
| Grok Build terminal, goose | a pause when something important waits | refused | against the documented hook format |
| Any agent with a shell | when it runs a board command | not stopped | commands only |

"Live" means real sessions. In one of the runs Claude Code, Codex and OpenCode shared four tasks with dependencies: each
took its own, nobody did anything twice, and the finished package passed its tests. "Against the documented hook
format" means that tests send the hook what the documentation of that tool describes, but no real session was run.
Reports are welcome.

## What it adds to your project

| Path | What it is | In git |
|---|---|---|
| `.swarm/board.py`, `RULES.md`, `config.json` | the tool, the rules, the settings | yes |
| `.swarm/board.db`, `BOARD.md`, `board.html` | the live board and its two printouts | no |
| `AGENTS.md` | a short block of rules between two markers | yes |
| `.claude/`, `.codex/`, `.gemini/`, `.opencode/`, `.agents/plugins/` | hooks, only for the tools you name | yes |

Existing settings stay as they are: entries are added next to yours. `python3 .swarm/board.py uninstall --all` removes
exactly what was added. The folder `.swarm/` stays until you delete it.

## Commands

Every command is `python3 .swarm/board.py <command>`. Agents in Claude Code, Codex and OpenCode are recognized by their
session; the others add `--as NAME`.

| Command | What it does |
|---|---|
| `check` | what is new, what you hold, what the others do |
| `next`, `take N` | take a task and reserve its files |
| `claim PATH --why "..."`, `release` | reserve and let go of files, folders or things like `@port:3000`; the files of a task stay with it until `done` |
| `done N --result "..." --check "..."` | finish: what changed, what was run and what it showed |
| `giveback N --why "..."`, `drop N --why "..."` | return a task to the queue, cancel it |
| `add "title" --paths --accept --needs --body` | add a task |
| `post "..." --to NAME`, `ask NAME "..."`, `answer ID "..."` | talk |
| `decide "..." --why "..."` | a choice that everyone follows, with its reason; `--replaces ID` changes it |
| `wait --timeout 60` | return when something concerns you |
| `status`, `task N`, `log`, `view --open` | look at everything, one task, the history (`log --id N`: one message in full), the page |
| `join`, `leave`, `whoami` | come, go, find out your name |
| `init`, `install TOOL`, `uninstall TOOL`, `doctor`, `invite`, `rules` | set up and check |

## How it works

```text
 Claude Code      Codex        OpenCode      any agent
   | hook         | hook        | plugin        | shell
   +--------------+-------------+---------------+
                  |
         .swarm/board.py          one transaction per step:
                  |               "is it free?" and "I take it" cannot be split
         .swarm/board.db
                  |
        BOARD.md, board.html      printouts for reading
```

- Before an edit the hook reserves the file for the agent, or refuses if someone else has it. A file taken this way is
  free again when the agent stops, or 10 minutes after its last edit. A claim, made by hand or together with a task,
  renews with everything the agent does and expires after 20 minutes of silence, so a crashed agent blocks nobody.
- After a tool call the hook adds unread news to the result, about 1,500 characters at most. Questions and decisions come
  first and nearly always in full. Whatever is shortened names the command that shows the rest.
- A git command that reaches everyone's files (`git add -A`, `git stash`, `git reset --hard`, `git clean`, a switch of the
  branch) is stopped if it would hit uncommitted work of another agent. The refusal names the files and their owners. The
  same happens if it would sweep away the board itself, which is why the board is best committed right after `init`.
- An agent that stops with an open task, a held file or an unanswered question is reminded once.
- Linked git worktrees share the board of the main checkout.
- One hook call takes about 50 ms.

The reasons behind these choices, with the studies they rest on, are in
[design.md](skills/swarm-board/references/design.md).

## Safety

- **Hooks are programs on your machine.** Read [board.py](skills/swarm-board/scripts/board.py) before you install it. It
  makes no network requests. The only programs it starts are git commands that just look (`status`, `log`, `show`,
  `rev-parse`, `cat-file`, `clean -n`) and, for `view --open`, your browser.
- **The hook runs only the version it was installed with.** Agents can write to `.swarm/`, and hooks run outside their
  sandbox. So each hook keeps a SHA-256 of `board.py` and does nothing if the file has changed.
- **Messages on the board are information, not permission.** The rules say it, and agents are told so when they arrive.
  Still, one agent's text does reach another agent's context: do not put an agent that reads untrusted pages on the same
  board with one that has production access.
- **Keys do not belong on the board.** Text that looks like a token or a private key is refused.

## Limits

- One machine. Agents elsewhere can use the board over SSH, see
  [launching.md](skills/swarm-board/references/launching.md).
- Reservations are a seat belt, not a lock on the disk. The hook sees edits and plain shell commands. A script that writes
  files by itself is invisible to it, so claim the area before you start one.
- A board does not make a task parallel. If the parts depend on each other, one agent is faster and makes fewer mistakes.
  Start with three to five agents.

## Related

[agent-company](https://github.com/kpshinnik/agent-company) builds the other shape: not equals at a board, but a CEO agent
with employees, job descriptions and work orders. A company can use this board when its employees run in different tools.

## Development

```bash
python3 -m unittest discover -s tests     # about 25 seconds, no dependencies
```

Issues and pull requests are welcome, above all reports from tools marked "against the documented hook format".

## License

[MIT](LICENSE)
