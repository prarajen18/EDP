---
name: terraform-instructions
description: This file provides instructions and best practices for managing Terraform infrastructure as code.
applyTo: "**/*.tf, **/*.tfvars, **/*.tftest.hcl"
---

# Infrastructure Instructions

For Terraform changes:

- Prefer reusable modules.
- Avoid hard-coded values.
- Preserve idempotency.
- Document breaking changes.
- Consider rollback scenarios.
- Keep Terraform versions in sync across all modules and environments.
- Follow the established product/environment configuration model documented in [infra/README.md](../../infra/README.md). Do not add unrequested environment-specific branching or hard-coded environment values; ask for clarification before introducing a new environment model.
- When creating modules:
  - Ensure they are tested.
  - Ensure they are documented.
- Run the applicable formatting, initialization, validation, and module tests described in [CODING_STANDARDS.md](../../CODING_STANDARDS.md). Use backend-free initialization for local validation unless the task explicitly requires backend access.

Do not:

- Modify or access state files.
