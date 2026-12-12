# Changelog

## v0.1.0 — MS1 reached — 2026-12-12

First public release of the Hermes Agent 1.x Kubernetes installer. MS1 is accepted
based on recorded k3s checks and operator feedback, including end-user SSO.

### Included

- Interactive and unattended configuration, protected local settings, reviewed
  installation changes and read-only diagnostics.
- Digest-pinned official image selection for fresh installs, separate home and
  workspace PVCs, and an operator-owned TLS/Ingress integration.
- Native password login or OIDC using a registered public client with PKCE/S256.
- Optional pinned Ansible addon and create-missing-only workspace/skill seeds;
  existing custom files and matching environments are preserved.
- Optional create-only Ed25519 identity, namespace-based comments for future keys,
  native shell PATH support, aliases and conditional profile compatibility link.
- Native skill-write approval enabled by default and explicitly configurable.

### Scope and validation

- Skill approval gates `skill_manage`, not arbitrary filesystem or terminal writes.
- No automatic upgrades, destructive reset/uninstall, provider setup, identity-provider
  administration or installer-managed backup system.
- Velero coverage/recovery acceptance and general profile seeding remain MS2.
- Local unit/PTY and isolated checks are distinct from operator acceptance. Isolated
  API readiness is simulated; no claim of CI execution or new live cluster testing
  is made by this release. See [project status](PROJECT_DESCRIPTION.md#ms1-acceptance-status).
