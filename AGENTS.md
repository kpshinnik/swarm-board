# For agents

You are reading this either because someone asked you to install the skill, or because you are changing this repository.

## Installing the skill and setting up a board

1. Check that `python3 --version` is 3.8 or newer.
2. Install the skill. Pick the first line that works for the tool you run in:
   - `npx skills add kpshinnik/swarm-board --yes` (project) or with `--global` (all projects)
   - `gh skill install kpshinnik/swarm-board swarm-board --agent claude-code`: put the name of your own tool there (`codex`, `opencode`,
     `gemini-cli`, `goose`). Without it the skill lands in `.agents/skills/`, where Claude Code does not look
   - copy `skills/swarm-board/` from a clone into `.claude/skills/` (Claude Code, Grok Build) or `.agents/skills/` (Codex,
     OpenCode, goose, Gemini CLI)
   - no skills in your tool: use the clone as it is, step 4 needs only the script
3. Read `skills/swarm-board/SKILL.md`. It is written for you.
4. In the user's project, not in this repository:
   `python3 PATH-TO-SKILL/scripts/board.py init --goal "..." --for claude,codex` with the tools the user named.
5. Tell the user which files were added, that the hooks are programs that run on their machine, and that Codex and the
   Grok terminal ask for approval of the hooks once (`/hooks`, `/hooks-trust`).
6. Check with `python3 .swarm/board.py doctor`.

A board is already there (`.swarm/` in the project)? Do not install anything. Run `python3 .swarm/board.py check` and
follow `.swarm/RULES.md`.

## Changing this repository

- `skills/swarm-board/` is the whole skill. `scripts/board.py` is one file on purpose: it is copied into projects.
  Standard library only, Python 3.8 and up.
- Run `python3 -m unittest discover -s tests` before and after a change. It takes about 25 seconds. A correction comes
  with a test that fails without it.
- A hook must never break the tool that calls it: on any error stay silent and exit with 0. Exit code 2 means "block"
  for every supported tool.
- Texts that agents read (refusals, briefings, rules) say what happened, who is involved and what to do next. Keep them
  short: they are paid for in every context they reach.
- The version is in `board.py`, `SKILL.md` and `.claude-plugin/plugin.json`. A test compares them.
- A new tool needs: its event names in `EVENTS`, where it accepts context in `CONTEXT`, its answer format in
  `Hook.answer`, an installer, a test with a payload from its documentation, and an honest row in the tables.
