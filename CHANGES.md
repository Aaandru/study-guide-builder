# Changes

## 1.2: English by default
- The sample course, the templates and the examples are now in English. Guides are still written in your files' language.

## 1.1: the kit picks its own agents
- Every study skill starts the right agent for each job, each on a model that suits it. You only type the command.
  New agents: `course-planner`, `guide-auditor` and `review-writer`. `/study-next` now uses `chapter-writer` too.
- `_system/agent-team.json` says which model each agent uses in Claude Code, Codex and Antigravity. `sync-agents` applies
  it and now also writes `.codex/agents/`.
- In Claude Code, Sonnet writes the app questions and Haiku checks them, so the check is done by a different model.
- If a model or agents are missing, the kit moves to the next model down, or does the job in the main chat.
- `guide.py next "<course>" <ID>` returns the item you name, so two agents can work at once.

## 1.0: first public version
- Study guide, practice app and Study Hub builder for any AI agent that reads `AGENTS.md`.
- Save points for your guides live in a separate local repository inside `Courses/`.
- A leak check keeps course files, progress and keys out of this repository.
