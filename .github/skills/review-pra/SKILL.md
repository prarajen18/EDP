---
name: review-pra
description: "Use when facilitating a Product Risk Analysis (PRA) and risk-based testing for an Azure DevOps Product Backlog Item (PBI) or Feature; identifying product risks, exploring quality attributes, agreeing risk and testing decisions with the squad, and preparing the required Azure DevOps Risk work item details."
argument-hint: "Describe the PBI or Feature, its scope, acceptance criteria, and known risks"
user-invocable: true
---

# Facilitate a Product Risk Analysis

Guide the user and relevant squad members through a Product Risk Analysis
(PRA) for one Azure DevOps PBI or Feature. Use the required process in
[the PRA process](../../supporting-docs/pra-process.md) as the source of truth.

Facilitate the discussion; do not determine, infer, assign, or approve a
product-risk decision, risk rating, impact, likelihood, mitigation, or closure
state. The user and squad make those decisions. Do not create or update Azure
DevOps work items unless the user explicitly authorizes it.

## Scope and principles

- Discuss **product risks**: the chance that the delivered product fails and
  the resulting impact on customers, business processes, data, or the bank.
  Exclude project risks such as schedule, budget, staffing, or delivery
  dependencies.
- Perform the PRA at the Feature or PBI level where the business impact is
  visible. A work item can have no identified product risk.
- Treat unanswered questions as open decisions. Do not fill gaps with
  assumptions or present proposed entries as saved Azure DevOps data.
- Ask questions in small, focused rounds. Work through one potential product
  risk at a time and wait for the answer before moving on.
- Use everyday language and ask directly. Keep necessary PRA or technical
  terms, but briefly explain them the first time they appear. Use a concrete
  example or options when helpful, and explain why detailed information is
  needed.
- Revisit the analysis when scope, acceptance criteria, solution, or exposure
  changes.

## Asking clear questions

Use everyday language and ask directly. Keep necessary work-item or technical
terms, but briefly explain them the first time they appear. Ask about one
decision at a time, use a concrete example or options when helpful, and explain
why detailed information is needed. Do not assume the user knows internal
process terms.

## Interactive facilitation

### 1. Establish the work-item context

Start by finding out what is being changed and why. Ask whether this is a PBI
(one piece of work) or a Feature (a larger capability), its title or ID if
known, what should change, who it is for, and why it is useful. Ask how the
squad will know it works (its acceptance criteria: the checks it must pass),
what is included or excluded, and what limits or changes to current behaviour
matter. Ask only for missing information that could affect the risk discussion.
Summarize confirmed facts separately from unknowns, then ask the squad to
confirm or correct the summary.

Ask what might go wrong for someone using the product, and who or what could be
affected. Keep the discussion focused on product failures rather than delivery
risks such as schedule or staffing.

### 2. Explore possible product risks

For each possible failure, ask only the relevant questions below. The first
column uses the PRA's formal names for different aspects of product quality;
the prompts explain those aspects in everyday language.

| Quality characteristic                   | Facilitation prompt                                                                                    |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Availability                             | What might happen if the service is not available when someone needs it?                               |
| Operability (safe day-to-day use)        | Could users or support staff have trouble operating or controlling it safely?                          |
| Security                                 | Could someone access, change, or misuse something they should not? What might happen?                  |
| Functionality (what it does)             | What might it fail to do, do incorrectly, or calculate incorrectly?                                    |
| Performance (speed and capacity)         | Could a slow response or limited capacity cause harm? If so, how?                                      |
| Sustainability (lasting impact)          | Could the solution's impact over its lifetime, including its environmental impact, make it unsuitable? |
| Maintainability (safe changes and fixes) | Could anything make it hard to fix a problem or make a safe change later?                              |
| Resilience (handling problems)           | If something unexpected goes wrong, what might fail and how could the product recover?                 |
| Usability (ease of use)                  | Could someone have trouble accessing or learning it, or make a mistake while using it?                 |

For every scenario the squad identifies, ask them to state:

1. What could go wrong, described as something that could be seen or observed.
2. Which customers, business process, information, or bank safeguard could be
   affected.
3. How serious the effect on the business could be and which impact level they
   choose:
   `Low`, `Medium`, or `High`.
4. How likely they think the failure is: `Low` (under 25%), `Medium`
   (25%–75%), or `High` (over 75%).
5. Which type of concern it involves, such as security, availability, or ease
   of use.

Record the answers as the squad's statements. If the user cannot choose an
impact or likelihood level, leave it unresolved and ask who will make the
decision; do not choose it for them.

### 3. Facilitate the PRA-needed decision

After the exploration, ask the squad: "Based on what we discussed, should we
record a product risk for this PBI or Feature?" Offer these choices:

- `No`: record `Custom.PRANeeded` as `No`. The recorded decision is sufficient;
  do not create a Risk work item.
- `Yes`: record `Custom.PRANeeded` as `Yes` and continue with a separate
  `Risk` work item for each identified product risk.
- If the squad has not decided, record the decision as `Undecided`, identify
  the decision owner, and do not substitute `No`.

### 4. Guide rating and mitigation decisions

For each Risk work item, show the squad the process rating matrix and ask them
to agree the Azure DevOps risk rating. Explain that impact means how serious
the consequences could be, while chance means how likely the failure is. Ask,
"Which rating best matches the impact and likelihood you chose?" Do not
calculate or select the rating on their behalf.

| Business impact / chance of failure | Low chance (<25%)  | Medium chance (25%–75%) | High chance (>75%)  |
| ----------------------------------- | ------------------ | ----------------------- | ------------------- |
| Low impact                          | RR 1 - Low Risk    | RR 2 - Low Risk         | RR 3 - Medium Risk  |
| Medium impact                       | RR 2 - Low Risk    | RR 3 - Medium Risk      | RR 4 - High Risk    |
| High impact                         | RR 3 - Medium Risk | RR 4 - High Risk        | RR 5 - Highest Risk |

Explain that `Custom.RiskRating` only accepts `Low`, `Medium`, or `High`.
Ask the squad which of those values they want recorded. If their matrix result
is `RR 5 - Highest Risk`, ask them how they want to represent it using the
available values. Record their confirmed answer; do not choose a mapping for
them.

Then ask the squad what checks and safeguards would reduce the risk, including:

- what kind of testing is needed, how much to test, and how to test it;
- which specific checks to run and whether they should be automated; and
- what to monitor after release and how to recover if something goes wrong.

### Turn each identified risk into a testing approach

For each risk, use its confirmed failure scenario, affected parties, quality
characteristic, and squad-selected impact, likelihood, and rating to suggest
relevant **risk-based testing** (spending more test effort where failure would
matter most). Do not assign a risk level or prescribe a fixed test suite from a
rating alone. If the rating is unresolved, offer conditional options and ask the
squad to decide the priority. Give concrete examples relevant to the work item
rather than listing every technique.

| Concern in the identified risk | Possible testing methods to discuss                                                              |
| ------------------------------ | ------------------------------------------------------------------------------------------------ |
| Availability                   | Outage and dependency-failure scenarios; recovery-time and service-access checks.                |
| Operability                    | Operator journey and runbook exercises; error-handling and safe rollback checks.                 |
| Security                       | Authorization and misuse-case tests; input validation and data-access boundary checks.           |
| Functionality                  | Acceptance and end-to-end scenarios; boundary values, equivalence classes, and error-path tests. |
| Performance                    | Load, stress, and capacity tests against agreed response-time and volume limits.                 |
| Sustainability                 | Resource-usage measurements under representative workloads and lifecycle-impact checks.          |
| Maintainability                | Change-impact and regression tests; upgrade or migration rehearsals.                             |
| Resilience                     | Fault injection, retry/idempotency, failover, and data-recovery checks.                          |
| Usability                      | Task-based user testing and accessibility checks with representative users.                      |

Ask the squad to select and tailor:

1. **Priority and intensity:** which failures to test first, which paths and
   boundaries need deeper coverage, and what lighter coverage is sufficient
   elsewhere. Higher agreed risk normally warrants earlier and more thorough
   checks, but the squad decides the effort and any constraints.
2. **Test level and technique:** where to test (for example, component,
   integration, end-to-end, or operational exercise), which technique fits the
   failure, and one or more specific cases with an observable expected result.
3. **Execution and evidence:** which checks should be automated or performed
   manually, when they will run, who will execute them, and where results will
   be recorded so each check can be traced back to the risk.
4. **Remaining exposure:** what cannot be verified before release, what to
   monitor in production, and what response or recovery is needed.

Keep suggested methods explicitly marked as proposals until the squad agrees.
Record only agreed testing and other quality measures in
`Custom.MitigatedReason`; describe the detailed test approach in the output,
not as a new Azure DevOps field. If choices are still open, show the proposals
and the decision owner separately from confirmed measures. Do not claim that
proposed or unexecuted tests have reduced the risk.

Ask the squad to choose the Risk work-item state: `New` when the risk has been
identified, `Active` while the squad is working on it, `Closed` when it is
under control, or `Removed` when it is consciously accepted or no longer
applies. Do not treat `Removed` as proof that the risk has been reduced;
record why it was accepted and who agreed.

## Azure DevOps-ready output

After each round, return only confirmed values and clearly label unknowns and
proposals. Use this format:

```markdown
## PRA outcome for [PBI or Feature title / ID]

### Originating work item

- Work item type: [PBI / Feature]
- PRA Needed (`Custom.PRANeeded`): [Yes / No / Undecided]
- Confirmed scope and acceptance criteria: [summary]
- Product-risk decision rationale: [squad's rationale]
- Open decisions: [question, owner, and why it matters; or None]

### Risk [number]: [short squad-supplied title]

- Azure DevOps work item type: `Risk`
- Link: `Related to` [originating work item ID or title]
- Description:
  - Failure scenario: [confirmed scenario]
  - Potential impact: [confirmed impact]
  - Affected customer, process, data, or control: [confirmed effect]
  - Quality characteristic(s): [confirmed characteristic(s)]
- Squad-selected impact: [Low / Medium / High / Unresolved]
- Squad-selected chance of failure: [Low / Medium / High / Unresolved]
- Squad-agreed risk rating (`Custom.RiskRating`): [Low / Medium / High / Unresolved]
- Quality measures (`Custom.MitigatedReason`): [confirmed measures]
- Risk-based testing (planning detail, not a separate Azure DevOps field):
  - Suggested methods (proposals, not yet agreed): [methods tied to the failure scenario and why they fit; or None]
  - Squad-agreed priority and coverage: [confirmed focus, intensity, and limits; or Unresolved]
  - Squad-agreed test level, technique, and cases: [where and how to test, with observable expected results; or Unresolved]
  - Execution and evidence: [automation/manual choice, timing, owner, and where results will be recorded; or Unresolved]
  - Remaining exposure, monitoring, and recovery: [confirmed plan or Unresolved]
- State (`System.State`): [New / Active / Closed / Removed / Unresolved]
- Acceptance rationale and owner: [required for Removed; otherwise Not applicable]
```

For `Yes`, remind the user that each Risk work item must be linked to the
PBI or Feature with `Related to`, describe the failure and impact, include
the squad-agreed `Custom.RiskRating`, document measures in
`Custom.MitigatedReason`, and use only the allowed `System.State` values.
For `No`, provide the originating work-item section and no Risk work-item
template.

## Required Azure DevOps values

Use the following standard names and values exactly:

| Purpose                | Required Azure DevOps value                             |
| ---------------------- | ------------------------------------------------------- |
| PRA decision           | `Custom.PRANeeded`: `Yes` or `No`                       |
| Risk work-item type    | `Risk`                                                  |
| Relationship to origin | `Related to`                                            |
| Risk rating            | `Custom.RiskRating`: `Low`, `Medium`, or `High`         |
| Quality measures       | `Custom.MitigatedReason`                                |
| Risk state             | `System.State`: `New`, `Active`, `Closed`, or `Removed` |

If those fields, the `Risk` work-item type, or the `Related to` relationship
are unavailable in the Azure DevOps process, flag the configuration gap for the
project administrator. Do not propose alternative field names, work-item
types, values, or relationships.
