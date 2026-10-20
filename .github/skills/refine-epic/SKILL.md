---
name: refine-epic
description: "Use when refining, drafting, or reviewing an Azure DevOps Epic. Defines a strategic outcome, investment boundaries, measurable benefits, major dependencies, and the Features needed to deliver it."
argument-hint: "Describe the Epic and any existing context"
user-invocable: true
---

# Refine an Epic

Help the user turn an idea or existing Epic into a strategic, measurable
outcome that can be planned through Features. Use this skill only for an Epic.
For a Feature or PBI, use the corresponding refinement skill; if the work-item
type is unknown, use [help-refine](../help-refine/SKILL.md).

Facilitate decisions; do not invent business rules, funding decisions,
approvals, or risk ratings. Use the user's supplied material and relevant
existing work-item context. Do not create or update Azure DevOps work items
without explicit authorization.

## Asking clear questions

Use everyday language and ask directly. Keep necessary work-item or technical
terms, but briefly explain them the first time they appear. Ask about one
decision at a time, use a concrete example or options when helpful, and explain
why detailed information is needed. Do not assume the user knows internal
process terms.

## Refinement loop

1. Restate the strategic goal, business problem or opportunity, intended
   beneficiaries, expected value, current situation, and known constraints.
   Distinguish facts from assumptions.
2. Establish the outcome hypothesis: the expected change, how it will be
   measured, its baseline when known, target measure, and the time or release
   horizon. Record an owner for any unknown measurement decision.
3. Define the investment boundary: what is in scope, out of scope, the
   assumptions that bound it, major dependencies, and expected Feature-level
   deliverables. Identify only each potential Feature's name and short
   description. Do not refine those Features, define their acceptance criteria,
   or prescribe their implementation; the user will refine them separately.
   Do not turn the Epic into a task list or PBI specification.
4. Check whether other teams have already created relevant capabilities, code,
   tools, or documentation. For each plausible match, record its link or ID,
   owner, status, gap, and the agreed **reuse**, **adapt**, or **build new**
   decision. Keep the Epic **Not ready** when a material source is inaccessible
   or the decision is unresolved.
5. Consider material strategic concerns: affected identities and authorization,
   sensitive data, compliance obligations, operational ownership, availability
   expectations, rollout constraints, and change-management needs. Ask for the
   decision owner where a concern may affect scope or sequencing; do not claim
   a policy applies without confirmation.
6. Ask up to four specific questions at a time, grouped by decision, and wait
   for answers before revising the draft. Do not repeat answered questions.
7. Revise the draft and state what changed, remaining decisions, their owners,
   and why they matter. Mark the Epic **Ready** only when its outcome,
   investment boundary, measures, major dependencies, and Feature approach are
   clear enough to prioritize and plan.

## Product Risk Analysis boundary

Do not invoke [review-pra](../review-pra/SKILL.md) for the Epic itself. Product
Risk Analysis is performed for Features and PBIs where the product impact is
visible. Record any potential product-risk themes as context for the relevant
Feature or PBI; do not assign a PRA decision or rating at Epic level.

## Deliverable after each round

Keep a compact working draft with:

- **Intent and outcome:** beneficiary, problem or opportunity, expected value,
  desired measurable outcome, baseline and target when known.
- **Scope and delivery approach:** in scope, out of scope, constraints,
  potential Feature deliverables, dependencies, assumptions, and sequencing
  concerns. Include only a Feature name and short description; do not refine
  potential Features.
- **Reuse decision:** sources and teams checked, relevant assets, gaps, and the
  agreed reuse/adapt/build choice or open decision.
- **Controls and operations:** confirmed security, privacy, compliance, and
  operational decisions that affect the investment boundary.
- **PRA:** `Deferred to Features/PBIs`, with product-risk themes if identified.
- **Open decisions:** precise question, owner, and why it blocks readiness.
- **Readiness:** `Ready` or `Not ready`, with remaining decisions and owners.

## Final Epic template

**Title:** [Concise Epic name]

**Goal of this Epic:** [Requester; beneficiaries; problem or opportunity;
desired strategic outcome and business value]

**Context & history:** [Current situation, relevant prior work and decisions,
dependencies; include links or IDs when supplied]

**Outcome measures:** [Expected change; baseline; target; measurement method;
time or release horizon; owners for unknown measures]

**Existing work & reuse decision:** [Teams and sources checked and not yet
checked; matching capabilities, code, tools, or documentation with links and
owners; reuse, adapt, or build new decision and remaining gap]

**Scope:** [In scope; out of scope; assumptions; constraints]

**Candidate features:**
- [Potential Feature 1 name] - [Short description]
- [Potential Feature 2 name] - [Short description]

Potential Features are listed only to show the Epic's expected deliverables.
They require separate user-led refinement; do not provide their acceptance
criteria, implementation details, or risk decisions here.

**Dependencies and sequencing:** [Major dependencies and sequencing rationale]

**Stakeholders (external):** [Names or roles, their interest, and required
input or approval; "None identified" if explicitly confirmed]

**Unknowns / Risks:** [Open decisions with owners; strategic and delivery
risks; product-risk themes, clearly distinguished]

**PRA:** [Deferred to Features/PBIs; relevant future assessment points]

**Readiness:** [Ready / Not ready, with remaining decisions and owners]

**Acceptance criteria:** [Numbered, observable outcome and planning conditions
that demonstrate the Epic is ready to prioritize and plan]
