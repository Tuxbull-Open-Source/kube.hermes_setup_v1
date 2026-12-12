# Changelog

## v0.2.0 — MS2 reached — 2026-12-12

MS2 is complete: configuration usability, installation presentation and useful,
configuration-aware diagnostics. The operator accepted the configure/install
walkthrough, application behavior and final doctor report.

### Added and improved

- Configure is grouped into Context, Kubernetes, Application, Options,
  Authentication / SSO and Summary, with readable spacing and concise feature prompts.
- Local/SSH execution is chosen first, invalid targets are rejected immediately,
  and SSH key selection is remote-only and metadata-based.
- Bounded read-only context/class/Pod-CIDR suggestions preserve explicit inputs;
  noninteractive configuration remains offline. No hardcoded proxy-network fallback.
- OIDC registration details are presented separately, with explicit acknowledgment
  versus actual provider registration semantics.
- Install lists planned resources individually and separates execution phases.
- Doctor reports grouped OK/WARN/FAIL/SKIP checks, counts, actionable failures,
  independent-check continuation, conditional feature checks and meaningful exits.
- Doctor covers ownership, rollout/image, storage, routing, auth policy, HTTPS,
  OIDC initiation, optional addon/SSH/profile metadata and skill-write approval.
- Real Ansible version commands run as UID 10000 in a disposable HOME/config/cache
  environment; the overrestrictive audit-hook wrapper was removed.

### Validation and boundaries

- 142 local tests pass, including PTY walkthroughs, diagnostic matrices and negative paths.
- Live doctor on the designated k3s checkout: 30 OK, 0 WARN, 0 FAIL, 3 SKIP; exit 0.
- Effective agent PATH/aliases remain explicitly unverified by doctor; it does not
  source user shell profiles. Browser login/MFA and recovery are separate acceptance boundaries.
- Normal Ansible entrypoints use trusted installed package code, not a security sandbox;
  temporary diagnostic files are cleaned up and persistent settings remain unchanged.
- No automatic application upgrade, restart, password/key rotation or data migration
  is caused by updating to this installer release. Preserve the existing `.state/`.
- MS3 defines future maintenance commands, including full Velero backup and clean
  restore; MS4 covers profiles/general seeding. Neither is shipped in v0.2.0.
- The v0.1.0 milestone allocation below is historical; the current roadmap is in
  [PROJECT_DESCRIPTION.md](PROJECT_DESCRIPTION.md).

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
