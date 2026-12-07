---
name: python-instructions
description: Python implementation conventions for source code, tests, and scripts.
applyTo: "**/*.py"
---

# Python Instructions

Follow the Python version, formatting, linting, and test configuration in
[`pyproject.toml`](../../pyproject.toml) and the repository-wide
[coding standards](../../CODING_STANDARDS.md). The project currently targets
Python 3.12, matching Databricks Runtime 18 LTS.

- Prefer clear, focused functions and existing project patterns over
  unnecessary abstractions.
- Use type hints and concise docstrings for modules, classes, functions, and
  methods intended for package consumers. Keep private implementation details
  proportionately documented.
- Use descriptive names and straightforward control flow. Add comments only to
  explain non-obvious intent or constraints.
- Handle errors at the boundary that can act on them. Do not silently swallow
  exceptions or return success-shaped fallback values when an operation fails.
- Use the repository's logging approach when persistent or structured
  diagnostics are useful. Use `print` when direct console output is appropriate.
- Keep runtime and development dependencies minimal. Before adding or upgrading
  a dependency, explain why it is needed and check Python 3.12 compatibility
  and security considerations.
- Add or update deterministic tests for behavior changes, covering applicable
  success, failure, and boundary cases. Follow the shared
  [testing instructions](testing.instructions.md).
- For Python changes, run `poe lint:format`, `poe lint:check`, and the relevant
  tests with `poe test`, as appropriate. If a check cannot run, report why and
  what alternative validation was performed.
