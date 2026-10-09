# AI Agent Governance

## Purpose

This repository supports AI-assisted engineering workflows.

## Instruction Hierarchy

Instructions are applied in the following order:

1. Direct task request
2. Relevant *.instructions.md files
3. AGENTS.md

## Task handoff document

Every task goes through a written handoff document. If the current agent can't finish (context
limit, crash, rate limit, user switches agents), another agent can pick it up from the document
without repeating the work.

- **Before making any changes**, create `AGENT_TASK.md` in the repo root. If one already exists,
  a previous agent didn't finish: read it, confirm with the user that it's the same task, and carry
  on from the first unchecked item instead of starting again.
- **Keep it up to date as you work.** Tick off each item as soon as it's done, not in a batch at
  the end. Write down decisions and findings as you make them. The document should always match
  the real state of the working tree.
- **Don't commit it.** It's scratch state for one task and doesn't belong in git history.
- **Delete it once the task is finished**: every item is checked, the build passes, the relevant
  tests pass, and the the work is done. If the user stops the task partway,
  leave the file in place.


Use this structure:

```markdown
# Task: <short title>

## Request
<The user's request, quoted or closely paraphrased, including any constraints they gave.>

## Context
- Branch: <branch name>
- Relevant files: <paths, with a note on why each matters>
- Key findings: <non-obvious things learned while exploring, e.g. APIs checked, gotchas hit>

## Decisions
- <Decision made, and why. Include anything the user approved or rejected.>

## Checklist
- [x] <Completed step>
- [ ] <Next step — specific enough that another agent can do it without asking>
- [ ] Build passes (`BuildProject`)
- [ ] Relevant tests pass
- [ ] Delete this file

## Current state / next step
<What's in progress right now, anything half-done in the working tree, and exactly what to do
next. Note any failing build or test output.>
```

## Core Principles

- Minimize scope of changes.
- Explain significant decisions.
- Prefer existing repository patterns.
- Never fabricate results.

## Security

- Never expose secrets.
- Do not bypass approvals.
- Follow least-privilege principles.

## Definition of Done

- Code updated
- Tests updated
- Documentation updated
- Risks documented