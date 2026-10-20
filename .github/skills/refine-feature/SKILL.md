---
name: refine-feature
description: "Use when refining, drafting, or reviewing an Azure DevOps Feature. Defines a bounded customer or business capability, its outcomes, PBI slices, controls, acceptance criteria, and Product Risk Analysis (PRA) handoff."
argument-hint: "Describe the Feature and any existing context"
user-invocable: true
---

# Refine a Feature

Help the user turn an idea or existing Feature into a bounded customer or
business capability that can be delivered through PBIs. Use this skill only for
a Feature. For an Epic or PBI, use the corresponding refinement skill; if the
work-item type is unknown, use [help-refine](../help-refine/SKILL.md).

Facilitate decisions; do not invent business rules, approvals, or risk ratings.
Use the user's supplied material and relevant existing work-item context. Do
not create or update Azure DevOps work items without explicit authorization.

## Asking clear questions

Use everyday language and ask directly. Keep necessary work-item or technical
terms, but briefly explain them the first time they appear. Ask about one
decision at a time, use a concrete example or options when helpful, and explain
why detailed information is needed. Do not assume the user knows internal
process terms.

## Refinement loop

1. Restate the Feature goal, parent Epic when known, intended users, business
   value, current behavior, and known constraints. Distinguish facts from
   assumptions.
2. Define the capability boundary: in-scope and out-of-scope outcomes,
   triggers and inputs, user-visible outputs, consumers, dependencies,
   permissions, nonfunctional expectations, rollout, and measurable success.
   Do not turn the Feature into one PBI or an implementation task list.
3. Identify the expected PBI-level deliverables. List only each potential PBI's
   name and short description, alongside dependencies or sequencing that
   prevent parallel work. Do not refine those PBIs, define their acceptance
   criteria, or prescribe their implementation; the user will refine them
   separately. Record unknown slicing decisions rather than inventing them.
4. Check whether other teams have already created relevant code, tools, or
   documentation before defining a new solution. For every plausible match,
   capture its link or ID, owner, status, coverage, gap, and agreed **reuse**,
   **adapt**, or **build new** choice. Keep the Feature **Not ready** if a
   material source is inaccessible or the choice is unresolved.
5. Explicitly check security (identities, authorization, secrets, abuse
   cases), data privacy (classification, personal data, retention, access),
   compliance (applicable policies, audit evidence, approvals), and
   operational concerns (availability, monitoring, recovery). Ask who owns a
   decision when a policy or control is uncertain. Do not assert a requirement
   without confirmation.
6. Ask up to four specific questions at a time, grouped by decision, and wait
   for answers before revising the draft. Do not repeat answered questions.
7. When the Feature scope, observable acceptance criteria, controls, and
   product-failure scenarios are sufficiently refined, invoke and follow the
   [review-pra skill](../review-pra/SKILL.md). Pass the confirmed Feature title
   or ID, parent Epic when known, scope, business value, users, acceptance
   criteria, known constraints, and identified product-failure scenarios. The
   PRA skill is the sole risk facilitation workflow; do not duplicate it.
8. Revise the draft and state what changed, what remains unanswered, and why it
   matters. Continue until the Feature can be planned and decomposed into PBIs,
   or until the user chooses to stop. If a material answer is unavailable,
   record an owner and decision needed; mark the Feature **Not ready**.

## PRA handoff

If refinement stops before the [review-pra skill](../review-pra/SKILL.md)
handoff, record PRA as **Pending review-pra** with the reason, outstanding
information, and decision owner. Do not treat pending PRA work as a `No`
decision or assign a risk rating before the squad completes that workflow.

## Deliverable after each round

Keep a compact working draft with:

- **Intent and boundaries:** parent Epic when known, users, value, current and
  desired capability, in scope, out of scope, and dependencies.
- **Deliverables:** potential PBIs, each with only a name and short
  description, plus dependencies and sequencing assumptions. Do not refine
  potential PBIs.
- **Reuse decision:** sources and teams checked, relevant assets, gaps, and the
  agreed reuse/adapt/build choice or open decision.
- **Acceptance criteria:** observable capability outcomes, including relevant
  failure, authorization, nonfunctional, and compliance cases.
- **PRA:** `Pending review-pra` until the [review-pra skill](../review-pra/SKILL.md)
  finishes; then incorporate confirmed Azure DevOps-ready output while
  distinguishing proposed values from values recorded in Azure DevOps.
- **Open decisions:** precise question, owner, and why it blocks readiness.
- **Readiness:** `Ready` only when scope, acceptance criteria, relevant
  controls, reuse choice, PBI approach, and PRA decision are resolved;
  otherwise `Not ready`.

## Final Feature template

**Title:** [Concise Feature name]

**Goal of this Feature:** [Parent Epic or "Not provided"; requester; intended
users; why it is needed; desired capability and business value]

**Context & history:** [Current behavior, relevant prior work and decisions,
dependencies; include links or IDs when supplied]

**Existing work & reuse decision:** [Teams and sources checked and not yet
checked; matching code, tools, or documentation with links and owners; reuse,
adapt, or build new for each relevant part and the remaining gap]

**Scope:** [In scope; out of scope; assumptions and constraints]

**Candidate PBIs:**
- [Potential PBI 1 name] - [Short description]
- [Potential PBI 2 name] - [Short description]

Potential PBIs are listed only to show the Feature's expected deliverables.
They require separate user-led refinement; do not provide their acceptance
criteria, implementation details, or risk decisions here.

**Dependencies and sequencing:** [Major dependencies and sequencing rationale]

**Stakeholders (external):** [Names or roles, their interest, and required
input or approval; "None identified" if explicitly confirmed]

**Unknowns / Risks:** [Open questions with decision owners; dependencies and
delivery risks; product risks and impact, clearly distinguished]

**PRA:** [`Custom.PRANeeded`: Yes / No / Undecided; if Yes, proposed or
existing Related Risk work item, failure and impact, squad-agreed rating,
mitigation and testing/monitoring measures; identify Azure DevOps updates still
needed]

**Readiness:** [Ready / Not ready, with remaining decisions and owners]

**Acceptance criteria:** [Numbered, verifiable capability outcomes covering
relevant success, error, access, and quality cases]
