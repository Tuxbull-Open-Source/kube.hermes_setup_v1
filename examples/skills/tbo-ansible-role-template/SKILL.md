---
name: tbo-ansible-role-template
description: Build and test fact-selected role task implementations.
version: 0.1.0
author: Chris Ruettimann (joe-speedboat), Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [ansible, roles, dispatch]
---

# OS-aware role scaffold

Use for a reusable role, not for enabling Ansible, installing dependencies, or running against managed targets. Place Ansible workloads using `tbo-ansible` when enabled. The [example role](templates/example_role) has no packages, service changes or credentials. Its only managed artifact is an explicitly supplied output file; exercise it in a fresh local fixture, not an existing checkout or production path.

## Procedure

1. Identify the role name consumers actually use, supported OS facts and independent logical steps. Copy the scaffold under `roles/<consumed-name>/`. Preserve the two dispatcher files, `tasks/main.yml` and `tasks/include-file.yml`, unless changing the dispatch contract. Keep role defaults, metadata, handler behavior, public variables and supported-platform documentation aligned as you replace the example tasks.
2. Give each step a two-digit prefix and stable basename. The dispatcher discovers numbered YAML implementations, sorts distinct basenames and selects exactly one file per basename. Search order: distribution with full version, with major version, then distribution alone; for Rocky/AlmaLinux/RedHat also `rhelAll` full, major, then bare; then OS family; then `shared`. A more specific file **replaces**, never augments, its namesake. Use a distinct basename for work that always runs.
3. Keep shared tasks portable. Put package managers, service paths and platform checks in OS-specific directories; keep feature toggles separate from OS selection. Every discovered basename must resolve for every supported platform. A feature flag inside a missing file cannot supply a fallback. Fail clearly before changes on unsupported combinations.
4. Test using the reviewed controller if already available, explicit localhost-only inventory/connection, no privilege escalation, `gather_facts: false`, and synthetic `ansible_facts` for selection. Give `example_output` a fresh fixture path. Syntax-check first, run twice, inspect the **actual file contents** and require zero changes on the second pass. Do not confuse simulated OS facts with a real installation.

## Verification

Expected marker: Ubuntu via Debian family → `debian`; Rocky 9 via distribution-major override → `rocky-9`; AlmaLinux via `rhelAll` → `rhel`; unmatched distribution and family via shared → `generic`. All then run the separately numbered shared write step. In a real role, independently test its promised effects and idempotency; state which versions, packages and services were **not** exercised. This scaffold never authorizes provisioning or remote execution.

[Source credit and license](references/NOTICE.md).
