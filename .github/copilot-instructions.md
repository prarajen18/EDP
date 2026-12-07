# AI Agent Governance

## Purpose

This repository supports AI-assisted engineering workflows.

## Instruction Hierarchy

Instructions are applied in the following order:

1. Direct task request
2. Relevant `.github/instructions/*.instructions.md` files
3. This repository-wide guidance

## Core Principles

- Never fabricate results.
- Follow the repository's [coding standards](../CODING_STANDARDS.md) and [contributor validation guidance](../CONTRIBUTING.md).

## Architecture Context

- Read [ADP_Architecture.md](../docs/ADP_Architecture.md) before changing product
  structure, configuration ownership, or pipeline orchestration.
- Treat its TBD sections as unresolved decisions, not implementation requirements.

## Security

- Never expose secrets.
- Do not bypass approvals.
- Follow least-privilege principles.

# Package installation

- Use only the configured, approved package registry.
- If an install fails, stop and report the error. Do not retry using a mirror, public registry, alternate index, or direct download URL.
- Ask before changing package-manager registry settings.

## Definition of Done

For each task, as applicable:

- Update the implementation and its tests for behavior changes.
- Update user-facing documentation when behavior, configuration, or usage changes.
- Report risks, known gaps, and validation that could not be performed.
