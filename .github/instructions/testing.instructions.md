---
name: testing-instructions
description: This file provides instructions and best practices for writing and maintaining tests.
applyTo: "**/*.py, **/*.tf, **/*.tfvars, **/*.tftest.hcl, ci-cd/**/*.yml, ci-cd/**/*.yaml"
---

# Testing Instructions

When generating tests:

- Follow existing test patterns.
- Prefer deterministic tests.
- Avoid time-dependent assertions.
- Test behavior, not implementation details.
- Cover happy and failure paths.
- Cover boundary cases, state transitions, retries, and duplicate execution when relevant to the changed behavior.
- Follow the applicable validation commands in [CODING_STANDARDS.md](../../CODING_STANDARDS.md) and the relevant scoped instructions; run the narrowest relevant tests first and expand the run when the change warrants it.

When reporting test work, include:

- Test summary
- Coverage considerations
- Known gaps
