---
name: help-refine
description: "Use when refining, drafting, or reviewing an Azure DevOps Epic, Feature, or Product Backlog Item (PBI), or when the work-item type is unknown. Identifies the level and routes to the appropriate refinement workflow."
argument-hint: "Describe the work item and any existing context"
user-invocable: true
---

# Help Refine a Backlog Item

Provide one entry point for refining an Epic, Feature, or Product Backlog Item
(PBI). Do not treat the three levels as interchangeable: their decision scope,
evidence, and readiness criteria differ. Facilitate decisions from supplied
information; do not invent business rules, approvals, or risk ratings. Do not
create or update Azure DevOps work items without explicit authorization.

## Asking clear questions

Use everyday language and ask directly. Keep necessary work-item or technical
terms, but briefly explain them the first time they appear. Ask about one
decision at a time, use a concrete example or options when helpful, and explain
why detailed information is needed. Do not assume the user knows internal
process terms.

## Route the work item

1. Establish the work-item type from supplied context. If it is unknown, ask
   the user which kind of work item they want to refine: an **Epic** (a
   strategic goal), a **Feature** (a larger capability), or a **PBI** (a
   deliverable piece of work).
2. Summarize the confirmed goal, intended users, business value, current
   behavior, known constraints, and parent or child relationships. Clearly
   separate facts from assumptions.
3. Ask which teams may have relevant code, tools, or documentation, and check
   sources available in the current context. Record checked and inaccessible
   sources. Do not equate an unsearched source with no existing solution.
4. Load the matching workflow and pass the confirmed working draft:
   - [refine-epic](../refine-epic/SKILL.md) for strategic outcomes,
     investment boundaries, and Features.
   - [refine-feature](../refine-feature/SKILL.md) for a customer or business
     capability that may span multiple PBIs.
   - [refine-pbi](../refine-pbi/SKILL.md) for one implementable, estimable
     slice of work.

## Routing boundaries

- **Epic:** a strategic, measurable outcome that groups related Features. Do
  not require implementation tasks or PBI-level acceptance criteria.
- **Feature:** a bounded customer or business capability that groups PBIs. Do
  not substitute a list of implementation tasks for observable capability
  outcomes.
- **PBI:** an independently implementable and verifiable slice that belongs to
  a Feature when applicable.

If the stated item contains multiple levels, clarify the immediate refinement
target first, record the related levels as context, and route only that target.
Use [review-pra](../review-pra/SKILL.md) only when directed by the Feature or
PBI workflow; do not run a PRA for an Epic merely because it contains work
that may later require one.
