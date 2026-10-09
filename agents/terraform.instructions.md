# Infrastructure Instructions

For Terraform changes:

- Prefer reusable modules.
- Avoid hard-coded values.
- Preserve idempotency.
- Document breaking changes.
- Consider rollback scenarios.

Do not:

- Modify state files.
- Introduce environment-specific logic.
