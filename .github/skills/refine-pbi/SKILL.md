---
name: refine-pbi
description: "Use when refining, drafting, or reviewing a Product Backlog Item (PBI): an implementable, estimable slice of work. Covers reuse, scope, detailed acceptance criteria, controls, and Product Risk Analysis (PRA)."
argument-hint: "Describe the PBI and any existing context"
user-invocable: true
---

# Refine a PBI

Help the user turn an idea or existing Product Backlog Item (PBI) into one
bounded, implementable, and estimable slice of work. Use this skill only for a
PBI. For an Epic or Feature, use the corresponding refinement skill; when the
work-item type is unknown, use [help-refine](../help-refine/SKILL.md).

Facilitate decisions; do not invent business rules, approvals, or risk ratings.
Use the user's supplied material and relevant existing work-item context as
input. Do not create or update Azure DevOps work items without explicit
authorization.

## Asking clear questions

Use everyday language and ask directly. Keep necessary work-item or technical
terms, but briefly explain them the first time they appear. Ask about one
decision at a time, use a concrete example or options when helpful, and explain
why detailed information is needed. Do not assume the user knows internal
process terms.

## Refinement loop

1. Restate the PBI goal, intended users, business value, parent Feature when
   known, current behavior, and known constraints in a short working draft.
   Distinguish facts from assumptions.
2. Check whether other teams have already created relevant code, tools, or
   documentation before defining a new solution. Follow the reuse decision
   below; ask the user for links or owners of sources you cannot access.
3. Identify the most consequential unknowns. Ask up to four specific questions
   at a time, grouped by decision, and wait for answers before revising the
   draft. Offer concrete options where useful, but allow the user to choose
   another answer or say "unknown". Do not repeat answered questions.
4. Test whether the PBI can be implemented and verified independently:
   in-scope and out-of-scope behavior, trigger and inputs, outputs and
   consumers, dependencies, failure and edge cases, permissions,
   nonfunctional expectations, rollout, and measurable success. Ask only
   questions relevant to the PBI; surface any omission that would materially
   change implementation or testing.
5. Explicitly check security (identities, authorization, secrets, abuse
   cases), data privacy (classification, personal data, retention, access),
   compliance (applicable policies, audit evidence, approvals), and
   operational concerns (availability, monitoring, recovery). Ask who owns a
   decision when a policy or control is uncertain. Do not assert that a
   regulatory requirement applies without confirmation.
6. When the PBI scope, acceptance criteria, and relevant controls are
   sufficiently refined, invoke and follow the
   [review-pra skill](../review-pra/SKILL.md). Pass it the confirmed draft,
   including the PBI title or ID, parent Feature when known, scope, business
   value, users, acceptance criteria, known constraints, and identified
   product-failure scenarios. The PRA skill is the sole risk facilitation
   workflow; do not duplicate it.
7. Revise the draft and state what changed, what remains unanswered, and why
   it matters. Continue until the PBI is bounded enough to estimate, implement,
   and verify, or until the user chooses to stop. If a material answer is
   unavailable, record an owner and decision needed; mark the PBI **Not ready**
   rather than silently filling the gap.

## Reuse before build

Ask which teams may have worked on the topic and whether their code (libraries,
modules, scripts, pipelines), tools (services, templates, dashboards), or
documentation (designs, runbooks, guides) already addresses any part of the
need. Search sources available in the current context (such as the repository,
supplied work items, and linked documentation); ask the user to check
inaccessible team repositories, Azure DevOps projects, Confluence spaces, and
shared tools, or identify an owner who can. Record which sources were checked
and which remain unverified. Never equate "not found" with "does not exist"
when a source was not searched.

For each plausible match, capture its link or ID, owning team, current status,
and which part of the need it meets as-is or could meet if adapted. Ask what
gap remains, including access, maintenance, support, security, and compliance
constraints on reuse. Agree with the user on **reuse**, **adapt**, or **build
new** for each relevant part, with a brief reason; new work should cover only
the remaining gap. If an existing asset or work item fully addresses the need,
suggest using it or linking to it rather than duplicating the PBI; confirm with
the user before changing its scope. If discovery is blocked or the choice is
unresolved, name the source or owner to check and keep the PBI **Not ready**.

## PRA handoff

Once the PBI is refined, invoke the [review-pra skill](../review-pra/SKILL.md)
with the confirmed working draft. That skill is the sole PRA facilitation
workflow: it guides the squad's product-risk decision, uses the PRA process,
and returns the required Azure DevOps details. Do not assign a PRA decision or
risk rating before the squad has completed that workflow.

If refinement stops before the handoff, record PRA as **Pending review-pra**
with the reason, outstanding information, and decision owner. Do not use a
blank field or treat pending PRA work as a `No` decision.

## Deliverable after each round

Keep a compact working draft with:

- **Intent and boundaries:** user, value, current and desired behavior, in
  scope, out of scope, and dependencies.
- **Reuse decision:** sources and teams checked, relevant code, tools, or
  documentation, gaps, and the agreed reuse/adapt/build choice or an open
  decision.
- **Acceptance criteria:** observable outcomes for happy path, errors,
  authorization, and relevant nonfunctional or compliance cases; phrase them
  as verifiable conditions rather than implementation tasks.
- **PRA:** `Pending review-pra` until refinement is complete. After the
  [review-pra skill](../review-pra/SKILL.md) finishes, incorporate its
  confirmed Azure DevOps-ready output, clearly distinguishing proposed values
  from values recorded in Azure DevOps.
- **Open decisions:** precise question, why it blocks readiness, and owner if known.
- **Readiness:** `Ready` only when scope, acceptance criteria, relevant
  controls, reuse choice, and PRA decision are resolved; otherwise `Not ready`
  with next questions.

When refinement finishes, invoke the [review-pra skill](../review-pra/SKILL.md)
before outputting the completed PBI details using the template below.
Incorporate its output into the PRA section. Fill sections from confirmed
answers; use "Not provided" for missing optional links and "Unknown -
[decision/owner]" for unresolved material details. Do not invent steps,
stakeholders, or references. Keep open decisions separate from agreed facts
and mark the item **Not ready** if material details remain unresolved. Never
imply that a proposed PRA entry or work-item link has already been saved.

## Final PBI template

**Title:** [Concise PBI name]

**Goal of this PBI:** [Parent Feature name or "Not provided"; requester;
intended user; why it is needed; desired outcome and business value]

**Context & history:** [Current behavior, relevant prior work and decisions,
dependencies; include links or IDs when supplied]

**Existing work & reuse decision:** [Teams and sources checked and not yet
checked; matching code, tools, or documentation with links and owners; reuse,
adapt, or build new for each relevant part and the reason; remaining gap]

**Scope:** [In scope; out of scope; assumptions and constraints]

**Steps:** [Ordered work needed to deliver the outcome; describe the work at a
useful level without inventing an implementation]

1. [First step]
2. [Next step]

**Stakeholders (external):** [Names or roles, their interest, and required
input or approval; "None identified" if explicitly confirmed]

**Unknowns / Risks:** [Open questions with decision owners; dependencies and
delivery risks; product risks and impact, clearly distinguished]

**PRA:** [`Custom.PRANeeded`: Yes / No / Undecided; if Yes, proposed or
existing Related Risk work item, failure and impact, squad-agreed rating,
mitigation and testing/monitoring measures; identify any Azure DevOps updates
still needed]

**Our knowledge:** [Confirmed facts, evidence, technical constraints, security,
privacy, compliance, and operational decisions]

**Report / dashboard link:** [URL or Not provided]

**Confluence page:** [URL or Not provided]

**Synapse screenshots / code snippets:** [References or Not provided]

**Others:** [Other relevant references or Not provided]

**Readiness:** [Ready / Not ready, with the remaining decisions and owners if
not ready]

**Acceptance criteria:** [Numbered, verifiable outcomes covering the relevant
success, error, access, and quality cases]
