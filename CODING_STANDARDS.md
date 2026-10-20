# Coding Standards

These standards apply to all repository contributions. Existing configuration and
area-specific guidance remain authoritative when they provide more detail.

## General Principles

- Minimize scope of changes.
- Explain significant decisions and validation limitations in the pull request
  or change description.
- Prefer existing repository patterns before adding new abstractions.
- Write self-explanatory code. Add comments only when intent cannot be made
  clear through names and structure.
- Use concise docstrings and type hints for modules, classes, functions, and
  methods intended for package consumers. Keep private implementation details
  proportionately documented.
- Do not silently ignore errors.

## Python

The Python version, Ruff settings, and Poe task definitions in
[`pyproject.toml`](pyproject.toml) are the source of truth. The current project
targets Python 3.11 and uses Ruff with 88-character lines, four-space
indentation, and double-quoted strings.

For Python changes, run:

```bash
poe lint:format
poe lint:check
```

Use the repository logging approach where structured or persistent diagnostics
are useful. `print` is permitted when direct console output is appropriate.

## Dependencies

Keep runtime and development dependencies minimal. A pull request that adds or
upgrades a dependency must explain why it is needed and confirm Python 3.11
compatibility and security considerations.

## Testing

Test changed behavior rather than implementation details. Tests must be
deterministic and cover applicable success and failure paths. Do not add an
artificial coverage target; provide meaningful coverage for the behavior you
change.

Run the relevant test suite for Python changes:

```bash
poe test
```

If a relevant check cannot run, explain why in the pull request and state what
alternative validation was performed.

## Terraform

Follow the repository's [Terraform instructions](.github/instructions/terraform.instructions.md)
and [infrastructure documentation](infra/README.md). Terraform changes must
preserve module reuse and idempotency, follow the established
product/environment configuration model without hard-coded environment values,
and never commit or modify state or credentials.

Run the relevant checks for Terraform changes:

```bash
terraform -chdir=infra/terraform fmt -check -recursive
terraform -chdir=infra/terraform init -backend=false -input=false
terraform -chdir=infra/terraform validate
```

Run the relevant module tests as well. For example, permissions-module changes
use `terraform -chdir=infra/terraform/modules/permissions test`. Identify the
appropriate test target for all other changes.

## CI/CD and Documentation

Follow the [CI/CD instructions](.github/instructions/ci-cd.instructions.md):
reuse existing pipeline patterns, keep validation repeatable, retain quality
gates, and never store secrets in source control.

Documentation must be concise, user-focused, and accurate. Include examples
when they improve comprehension, remove obsolete content, and follow the
[documentation instructions](.github/instructions/documentation.instructions.md).

Package versioning, release management, and publishing policy are outside the
scope of this document until the repository defines an authoritative process.