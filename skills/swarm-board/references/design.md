# Why the board works this way

Read this when someone asks "why not just a shared file", "why refuse edits", "how many agents", or when you want to
change the rules. Each choice below answers a failure that others have described or that showed up in tests.

## What goes wrong without a board

- **Two agents on one code task do worse than one.** In CooperBench (over 600 tasks) a pair of agents that had to
  coordinate succeeded about 30% less often than one agent that did both parts. The authors point at late, vague or
  wrong messages, at broken promises and at wrong beliefs about the partner's plans. [1]
- **Errors spread.** A study of 260 configurations measured how much an error in one agent's trace grows: 17.2 times
  for independent agents, 7.8 for decentralized ones that talk to each other, 4.4 with a central coordinator, against
  1.0 for a single agent. The authors add that this alone does not explain who succeeds: once the cost of coordination is
  counted, that cost explains more. Hence short news and few messages. [2]
- **Equal agents and one shared file did not work at Cursor.** They let agents coordinate through a file with locks.
  Locks were held too long or never released, twenty agents slowed down to the speed of two or three, and some agents
  changed the file without a lock. Without anyone in charge, agents chose small safe changes and nobody owned the hard
  ones. [3]
- **Failures are mostly about organization, not intelligence.** The MAST study sorted more than 1,600 traces of seven
  frameworks into 14 kinds of failure in three groups: the design of the system, agents out of step with each other, and
  the verification of results. [4]

## What the board does about it

| Failure | Answer |
|---|---|
| Agents do not look at the shared state | Hooks bring news to them. A rule that depends on memory gets forgotten; a message in the tool result does not |
| Locks held forever | Claims are leases: they renew while the owner works and expire when it goes silent |
| "Is it free?" and "I take it" are two steps, so two agents win | One SQLite transaction. A test starts 12 processes at once and exactly one gets the file |
| A queue at the lock | A refused agent is told to take other work and hears when the path is free. All or nothing for a claim of several paths, so agents cannot block each other in a circle |
| Agents corrupt the coordination file | Nobody edits it. Commands change the database, `BOARD.md` is only a printout |
| The same work done twice | `next` hands out each task once and reserves its files in the same step |
| "Done" that is not done | A result is required. If the task has an acceptance check, so is what was run and what it showed |
| Nobody takes the hard task | `next` goes in order, tasks have owners, and the rules ask to split a hard task instead of passing it by |
| Decisions stay in one chat | `decide` is shown to everyone, including those who join later |
| A message from another agent used as permission | Rules and briefings say what a board message is worth. Secrets are refused, control and invisible characters are removed |
| `git add -A` in a shared checkout | The hook stops it while it would take along unfinished files of others, and names the files and their owners |
| `git reset --hard`, `git stash`, `git clean` throw away the work of others | The same check, by the state of the files in git and not by the clock: work of yesterday counts until it is committed |
| The board disappears with a `git clean` or a change of the branch, and nobody notices | The hook refuses a command that would remove the board or its hooks |

## Choices that could have gone the other way

**A file instead of a server.** SQLite needs no installation, no port and nothing that has to be kept running, and works
inside the sandboxes of Codex and Claude Code. The price: one machine. Write-ahead logging is left off on purpose, so
that a read-only session can still read the board.

**Refusing edits instead of only warning.** Advice alone is not enough: in Cursor's experiment agents ignored the lock.
But a wrong refusal stops useful work, so anything unclear is let through, reservations are short, and `--enforce warn`
turns refusals into messages.

**A flat board, with a lead.** The evidence favors a coordinator over a crowd of equals [2][3]. The board does not force
a hierarchy, but the skill asks the agent that deploys it to cut the work, settle shared decisions and check the
whole at the end. For a standing hierarchy with roles, see
[agent-company](https://github.com/kpshinnik/agent-company).

**Separate files over clever merging.** Cognition's summary of what works in practice is that writing stays in one hand
while other agents contribute reading and judgement [5]. One owner per task and per file is the closest a swarm gets
to that.

**Short messages.** Everything added to an agent's context is paid for on every following step. News is limited to about
1,500 characters. Questions and decisions come first, and whatever is shortened names the command for the rest: the
exception that matters often stands at the end of a text.

## How many agents

Anthropic reports that its research system with several agents beat a single one by 90.2% on an internal test and used
about 15 times more tokens than a chat [6]. The gain came from tasks that spread out: many sources, independent
questions. For most code there are fewer parts that can really run at the same time. The study of 260 configurations saw
from +80.8% on a financial analysis task to -70.0% on a sequential planning task, and no gain on average [2].

So: start with three to five agents, count the parts that touch different files, and do not run more agents than that.

## When something else fits better

- One tool, one session, short life: the tool's own subagents or teams (Claude Code agent teams, messages between
  subagents in the Grok terminal). No board needed.
- Agents on several machines, mail-like threads, a web interface: MCP Agent Mail, which runs as a server.
- A long-lived issue graph with history in git: Beads.
- Dozens of agents under supervision: Gas Town, or an orchestrator of your own.

## Sources

1. CooperBench: Why Coding Agents Cannot be Your Teammates Yet. https://arxiv.org/abs/2601.13295
2. Towards a Science of Scaling Agent Systems. https://arxiv.org/abs/2512.08296
3. Cursor, Scaling long-running autonomous coding. https://cursor.com/blog/scaling-agents
4. Why Do Multi-Agent LLM Systems Fail? https://arxiv.org/abs/2503.13657
5. Cognition, Multi-Agents: What's Actually Working. https://cognition.com/blog/multi-agents-working
6. Anthropic, How we built our multi-agent research system.
   https://www.anthropic.com/engineering/multi-agent-research-system

MCP Agent Mail: https://github.com/Dicklesworthstone/mcp_agent_mail_rust. Beads: https://github.com/gastownhall/beads.
Gas Town: https://github.com/gastownhall/gastown.
