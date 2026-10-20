---
name: code-review
description: "Perform an extensive, evidence-driven code review. Use when reviewing a pull request, diff, commit, branch since a fixed point, feature, bug fix, data pipeline, Terraform, CI/CD workflow, tests, or documentation; identifying regressions, code-quality concerns, standards violations, specification gaps, security risks, reliability issues, and missing test coverage."
argument-hint: "Describe the change, branch, commit range, or files to review"
user-invocable: true
disable-model-invocation: false
---

# Code Review

Perform a rigorous review that finds concrete, user-impacting defects and
actionable opportunities to improve code quality. Review the proposed change
in its runtime and deployment context, not as isolated lines of code.

## Review Standard

Every review item must be:

- **Actionable:** State the defect or quality concern, why it matters, and the
  smallest credible correction.
- **Evidence-based:** Trace defect findings to a caller, consumer, contract,
  test, configuration, or execution path. For quality observations, cite the
  specific code pattern and its readability, simplicity, or maintainability
  cost. Do not present a personal style preference as a defect.
- **Scoped:** Review changed lines first, then inspect only the code needed to
  validate their effects.
- **Prioritized:** Report blocking defects before non-blocking risks, then
  quality observations. Omit quality feedback that offers no clear
  improvement.
- **Honest:** State uncertainty, assumptions, and unverified paths. Never claim
  a command, test, or environment check succeeded unless it was run.

## Feedback Types

- **Findings** identify correctness, security, reliability, compatibility, or
  test-coverage risks. They use severity labels and can block approval.
- **Quality observations** identify avoidable complexity, unclear naming,
  difficult control flow, weak module boundaries, dead code, or other concrete
  maintainability concerns even when behavior is correct. They do not use
  defect severity labels unless they also create a real defect risk.

## Inputs And Scope

1. Identify the review target: working-tree diff, pull request, commit range,
   files, or stated behavior.
2. Read repository-level guidance, contribution rules, architecture notes, and
   relevant directory-specific instructions before judging the change.
3. Establish the baseline:
   - Inspect the changed files and the relevant diff.
   - Record uncommitted or unrelated changes; do not treat them as part of the target unless asked.
   - Identify the affected interfaces: callers, inputs, outputs, schemas,
     configuration, jobs, and deployment surfaces.
4. State the intended behavior in one or two falsifiable sentences. If the
   intended behavior cannot be inferred, ask a focused question or frame it as
   an explicit assumption.

## Fixed-Point Standards And Specification Review

Use this additional two-axis process when reviewing changes since a commit,
branch, tag, merge-base, or other fixed point. Perform both axes directly in
this review; do not delegate them to other agents.

### 1. Pin The Fixed Point

1. Use the fixed point supplied by the user; otherwise compare changes from `main`.
2. Confirm the reference resolves with
   `git rev-parse <fixed-point>`.
3. Capture the comparison once with
   `git diff <fixed-point>...HEAD`, using the merge-base comparison, and list
   commits with `git log <fixed-point>..HEAD --oneline`.
4. Stop and report a bad reference or an empty diff before reviewing. Do not
   allow an ambiguous comparison to silently change the scope.

### 2. Identify The Specification

Look for the originating specification in this order:

1. Issue references in commit messages, such as `#123`, `Closes #45`, or
   `!67`, when tracker access is available.
2. A specification path supplied by the user.
3. A matching file under `docs/`, `specs/`, or `.scratch/`.
4. A focused question to the user when no source is found.

When no specification exists, state `No specification available` and skip
the Spec axis. Do not infer undocumented product requirements as specification
failures.

### 3. Identify Standards And Apply The Smell Baseline

Read every repository source of coding standards, including
`CODING_STANDARDS.md`, `CONTRIBUTING.md`, agent instructions, style guides,
architecture documents, and relevant directory-level guidance.

Apply these rules to the following code-smell baseline:

- Repository standards override the baseline. Suppress a smell where documented local practice endorses it.
- Treat each smell as a labelled judgement call, not a hard violation. Skip
  matters enforced by configured tooling.

| Possible smell         | Review signal                                                    | Proportionate remedy                                        |
| ---------------------- | ---------------------------------------------------------------- | ----------------------------------------------------------- |
| Mysterious Name        | A function, variable, or type conceals its purpose.              | Rename it; unclear naming may expose a murky design.        |
| Duplicated Code        | The same logic shape appears in multiple changed hunks or files. | Extract and reuse the shared shape.                         |
| Feature Envy           | A method reaches into another object's data more than its own.   | Move the behavior to the data it uses.                      |
| Data Clumps            | The same fields or parameters repeatedly travel together.        | Introduce a focused type or value object.                   |
| Primitive Obsession    | A primitive or string represents a meaningful domain concept.    | Give the concept a focused type.                            |
| Repeated Switches      | The same conditional cascade recurs for one type or concept.     | Use one shared dispatch mechanism or suitable polymorphism. |
| Shotgun Surgery        | A single logical change requires scattered edits.                | Gather the behavior in its owning module.                   |
| Divergent Change       | One module changes for unrelated reasons.                        | Split responsibilities by reason to change.                 |
| Speculative Generality | Hooks, parameters, or abstractions serve no current requirement. | Remove or inline until the need is real.                    |
| Message Chains         | A caller navigates a long object chain.                          | Hide the traversal behind a method at the first boundary.   |
| Middle Man             | A class or function only delegates onward.                       | Remove the indirection where it adds no meaning.            |
| Refused Bequest        | A subclass or implementation ignores most inherited behavior.    | Prefer composition or a more suitable abstraction.          |

### 4. Review Both Axes Directly

**Standards axis:** Compare each relevant diff hunk against documented
standards and the smell baseline. Cite the standards file and rule for
documented violations. Label baseline smells as `possible <smell>` and explain
the judgement; they remain quality observations unless they create a concrete
risk.

**Spec axis:** Compare the diff against the identified specification. Report
requirements that are missing or partial, out-of-scope behavior, and
requirements that appear implemented incorrectly. Cite the corresponding
specification text for every result.

Keep the axes independent. Code can satisfy the specification while violating
standards, or comply with standards while implementing the wrong behavior.

## Reviewability And Change Cohesion

- Confirm the change represents one coherent outcome. Flag unrelated refactors
  or behavior changes that obscure the risk, and recommend splitting them
  when separate verification or rollback would be clearer.
- Treat large diffs and material growth in already large files as inspection
  signals, not fixed thresholds. Check whether focused modules, helpers, or
  smaller dependent changes would make the change safer to review and revert.
- Require a change description or inferable context that explains what
  changed, why it changed, and how it was verified. Vague labels such as
  "fix" or "cleanup" are insufficient evidence of intent.

## Review Procedure

Review changed behavior end to end: map inputs, outputs, side effects, callers,
delegates, and relevant prior behavior. Verify correctness, contracts, data
integrity, retry safety, failure handling, and clear, proportionate design.
Validate outcome-focused tests, use configured mutation testing for high-risk
conditionals when practical, and run the narrowest available checks. Assess
relevant security, operational, performance, dependency, and domain-specific
risks.

Apply relevant domain checks only:
   - **Python/data pipelines:** schemas, partitioning, deduplication, late or
     null data, reruns/backfills, atomic writes or recovery, safe diagnostics,
     and deployment assumptions.
   - **Airflow/scheduled jobs:** importability, dependencies, schedule and
     catchup semantics, retries, supported data passing, alerts, and
     reprocessing.
   - **Terraform/infrastructure:** idempotency, validation, sensitive
     outputs, provider versions, naming, dependencies, parity, destructive
     replacements, state migration, least privilege, and rollback. Never
     recommend direct state-file changes.
   - **CI/CD:** triggers, conditions, inputs, variables, artifacts,
     environments, pre-deployment gates, protected secrets, ordering,
     approvals, rollback, and partial or repeated runs.
   - **Documentation/interfaces:** behavior and configuration accuracy in
     docs, examples, runbooks, and diagrams; examples must be executable or
     explicitly illustrative.

## Finding Severity

Use the highest severity justified by the likely impact and preconditions.

| Severity  | Meaning                                                                                                                                                |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `blocker` | Causes data loss or corruption, a security breach, an outage, an irreversible deployment failure, or makes the change unusable in expected conditions. |
| `high`    | Produces incorrect results, a major regression, or a serious operational failure in common or supported conditions.                                    |
| `medium`  | Creates a meaningful but bounded correctness, reliability, compatibility, or test-coverage risk.                                                       |
| `low`     | Has limited impact but is a concrete defect worth correcting.                                                                                          |

Do not inflate severity for an issue that requires unlikely conditions, is
already protected by another layer, or is only a preference.

## Feedback Format

Use this structure for every finding and quality observation:

```markdown
### [severity] or Quality: Concise, imperative title

**Location:** `path/to/file.ext:line`

Explain the failing scenario and its user, data, security, or operational impact. Cite the relevant caller, configuration, contract, or test when it establishes the behavior.

**Suggested correction/improvement:** Describe the smallest change that removes the risk or maintenance cost.
```

Use one finding per independent root cause. Group repeated instances only
when they share the same cause and correction. Reference precise locations
whenever available.

## Quality Observation Format

For an improvement that is valuable for code quality but not a defect, use this structure:

```markdown
### Quality: Concise, imperative title

**Location:** `path/to/file.ext:line`

Describe the specific readability, simplicity, or maintainability cost.
Explain how the proposed change makes the code easier to understand or evolve.

**Suggested improvement:** Describe the smallest proportionate refactoring or cleanup.
```

Keep quality observations specific and proportionate. Do not turn formatting
tastes or equivalent implementation choices into review comments.

## Review Output

For a fixed-point two-axis review, begin with these sections and do not merge or rerank results between them:

1. **Standards:** Documented-standard breaches and labelled baseline smells,
   with their standards source or smell name.
2. **Spec:** Missing, partial, incorrect, or out-of-scope requirements, or
   `No specification available`.

End the two-axis portion with one line stating the finding count and worst
issue within each axis. Then include the remaining review output below as
applicable.

Return results in this order:

1. **Findings:** Ordered by severity, each in the required format. Do not bury
   defects in a prose summary.
2. **Quality observations:** Concrete readability, simplicity, design, or
   maintainability improvements, each in the required format. Omit this section
   when none are useful.
3. **Questions and assumptions:** Only unresolved intent or environment
   details that could change the review result.
4. **Validation:** Commands run, their outcome, and checks not run.
5. **Test coverage:** Tests that protect the change and meaningful coverage
   gaps.
6. **Summary:** A short statement of the change's risk level, code-quality
   assessment, and whether findings block approval.

Use one of these explicit verdicts in the summary:

- **Approve:** No blocking findings; the change improves code health overall,
  and any residual risk is understood and acceptable.
- **Request changes:** At least one finding must be resolved before merge.
- **Needs context:** Intent, environment evidence, or validation is
  insufficient to make a reliable approval decision.

Do not block approval for personal style preferences or because the change is
not ideal. Do not approve solely because tests pass. When there are no
findings, say so explicitly and still report the validation performed and any
material test gaps or residual risk. Discuss code and evidence, not authors;
state technical disagreement directly and defer to documented requirements
and project conventions.

## Completion Checklist

- [ ] Review scope and repository guidance are understood.
- [ ] Changed behavior was traced through relevant callers, dependencies, and
  side effects.
- [ ] Correctness, contracts, error paths, and re-run behavior were considered.
- [ ] Relevant security and operational risks were assessed.
- [ ] Relevant domain-specific passes were completed.
- [ ] Tests and validation were inspected or run where possible.
- [ ] Findings are evidence-based, actionable, precise, and severity-ranked.
- [ ] Quality observations are concrete, proportionate, and separate from
  defect findings.
- [ ] For fixed-point reviews, standards and specification results are
  independently sourced and reported.
- [ ] Assumptions, validation limits, and test gaps are stated plainly.
