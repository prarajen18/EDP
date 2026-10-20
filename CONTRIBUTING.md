# Contributing

This guide defines the workflow for project maintainers making changes to
ADHERENCE-ADP-Framework. See [CODING_STANDARDS.md](CODING_STANDARDS.md) for
engineering practices and the [README](README.md) for environment setup.

## Before You Start

Discuss large or breaking changes with the team before implementation.
Do not commit secrets, credentials, Terraform state, or personal data. Report
suspected vulnerabilities to the team and through the organization's established internal
security channel if the package is in production with that vulnerability.

Contributors using AI assistance must follow the repository's
[AI-agent governance](.github/copilot-instructions.md) and relevant
[scoped agent instructions](.github/instructions/).

## Branches

Create a lowercase branch using `<type>/<short-description>`. Use one of these
types:

- `feature`
- `fix`
- `docs`
- `chore`

For example: `feature/add-storage-retry`.

## Commits

Use scope-free Conventional Commit messages. The allowed commit types are:

- `feat`
- `fix`
- `docs`
- `chore`
- `ci`

For example:

```text
feat: add storage retry configuration
docs: clarify local Terraform validation
```

Use `BREAKING: summary` when a change needs migration work or could disrupt
consumers:

```text
BREAKING: rename storage connection configuration
```

Conventional Commit messages are required now. Automated commitlint validation
is planned but is not yet configured as a local or CI check.

## Pull Requests

Open pull requests against the repository's default branch. Use squash merge so
the protected branch retains one clear Conventional Commit per pull request.

Every pull request must include:

- A focused description of the change
- A linked work item when one is available
- No unresolved review conversations
- At least two approvals before merge

Repository branch protection is the enforcement mechanism for merge controls.

## Validation

Run checks relevant to the changed area before opening a pull request.

| Change area | Required validation |
| --- | --- |
| Python | `poe lint:format`, `poe lint:check`, and applicable `poe test` coverage |
| Terraform | `terraform fmt -check -recursive`, backend-free `terraform init`, `terraform validate`, and relevant module tests |
| CI/CD | Focused validation that preserves pipeline quality gates and secret handling |
| Documentation | Markdown diagnostics and verification of examples, commands, and links |

## Scope Boundaries

This guide does not define package versioning, release management, or
publishing processes. Follow the applicable organizational process when those
activities are required.