---
name: ci-cd-instructions
description: This file provides instructions and best practices for CI/CD pipeline configuration and maintenance.
applyTo: "ci-cd/**/*.yml, ci-cd/**/*.yaml, .github/workflows/**/*.yml, .github/workflows/**/*.yaml"
---

# CI/CD Instructions

For CI-CD work:

- Reuse existing pipeline patterns and templates.
- Preserve existing triggers, parameters, variable names, artifact paths, and environment-selection conventions unless the task explicitly changes them.
- Keep pipelines deterministic and repeatable.
- Ensure the pipeline runs relevant validation and tests before deployment, and do not weaken or bypass quality gates.
- Keep secrets in the platform's protected variables or secret store; never commit them or echo them to logs.
- Prefer Infrastructure as Code.
- For deployment changes, consider deployment ordering, partial or repeated runs, approvals, and rollback.
- Run the focused pipeline/YAML validation available in the repository. If no automated validator applies, inspect the changed workflow inputs and paths and report the validation limitation.
