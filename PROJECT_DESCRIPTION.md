# kube.hermes_setup_v1 — Project Scope and Status

## Goal and document ownership

A small Kubernetes installer for the official Hermes Agent 1.x image and its native Webapp.

Repository: https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1

Greenfield implementation. [kube.hermes_setup](https://github.com/Tuxbull-Open-Source/kube.hermes_setup) is a functional reference, not a copied installer. The explicitly approved Ansible workspace templates are the exception, sourced from commit `019b9147e97c12631c25990930dc822abe2b56c7`.

**Keep this document synchronized whenever agreed scope changes or a milestone item is achieved.** Update the relevant status in the same task as the implementation. Distinguish source implementation, isolated tests, live verification and outstanding operator acceptance. Never mark an unperformed test complete. Keep detailed commands and evidence in the linked documentation rather than expanding this overview into a runbook.

## Prerequisites

- Kubernetes; k3s is the tested reference platform.
- kubectl and sufficient permissions in the operator's user context.
- Existing Ingress controller, valid certificate and DNS.
- Operator-managed Velero backup.
- Automatic storage provisioning through a StorageClass.
- For SSO: an existing OIDC provider and registered application client.

Scripts run without sudo. Missing local programs produce suitable installation commands for the operator; no automatic package installation. The installer does not provision Kubernetes, Ingress controllers, certificates, Velero or identity providers.

## Milestone 1 — Installation and optional tooling

### Operator workflow

```bash
./configure.sh
./install.sh
./doctor.sh
```

| Script | Responsibility |
| --- | --- |
| `configure.sh` | Always offer an interactive walkthrough, including for saved settings; show a summary and request save confirmation. Support partial `--from` JSON and `--non-interactive`. Never deploy. |
| `install.sh` | Validate the saved configuration, display and confirm the plan, install or apply supported changes. No feature-specific reconciliation flag. |
| `doctor.sh` | Read-only checks of configuration, resources, storage, HTTPS and the selected authentication gate. |

Input precedence: interactive answer → supported nonempty `HERMES_SETUP_*` ENV → explicit input file → saved settings → documented defaults. Noninteractive mode never prompts and fails without saving when required settings are missing or invalid. Install and doctor use saved settings, not configuration-input ENV overrides.

Configuration is protected, Git-ignored JSON under `.state/`. Internal installation identity is preserved. General destructive changes and unsupported drift are rejected. See [Operations](OPERATIONS.md) for accepted changes and flags.

### Application, storage and authentication

- Resolve the latest stable official 1.x image for a new installation and save its digest. Existing installations do not silently upgrade. The live acceptance baseline is v1.0.2.
- Separate PVCs: `home` at `/opt/data`, `workspace` directly at `/opt/data/workspace`; default capacity 10Gi each. The workspace mount is not a symlink.
- Create the Ingress route only. TLS and DNS remain operator-owned.
- Select native **username/password** or **OIDC/SSO**. No HTTP Basic Auth or additional Ingress auth layer.
- OIDC uses a registered public client with PKCE/S256 and callback `PUBLIC_URL/auth/callback`. Registration acknowledgment is not proof of a successful user login.
- Normal installation supports reviewed auth, URL, proxy, skill-approval and optional-feature changes within its documented safety checks. Auth transitions are verified against the v1.0.2 digest; storage/target/image migration is not implied.
- The walkthrough offers `10.42.0.0/24` as an explicitly labeled k3s proxy-network example, not universal autodetection. Explicit and saved values take precedence. All peers within an accepted CIDR are trusted for forwarded headers.
- Model-provider setup remains native Webapp onboarding after login, not an installer responsibility or MS1 acceptance requirement.

### Optional Ansible

Disabled by default; selectable through the same walkthrough, JSON and ENV.

- Separate `/opt/data/addon-venv`; Hermes' own Python environment is unchanged.
- Pins: uv 0.13.14, Python 3.13.18, Ansible 15.1.0, ansible-core 2.22.1 and pyvim 3.0.3.
- Actual bootstrap inputs: `lib/requirements.in` and pinned `lib/requirements.txt`, including requests, urllib3, paramiko, netaddr, jmespath, xmltodict, lxml, python-dateutil, pytz, dnspython, jsonschema, passlib, pyOpenSSL, six and psutil.
- Ansible home at `/opt/data/workspace/ansible`, initially localhost inventory only; private temp/control directories under `/opt/data/ansible`.
- Conditional create-missing seeding of `tbo-ansible`, workspace README and `AGENTS.md`. The skill explains approved Python dependency installation into the addon environment and controller-versus-target requirements.
- No automatic Galaxy dependencies, ansible-lint, remote-host execution or overwriting of user files. Matching environments are reused; incompatible/incomplete environments stop with an actionable error, not silent replacement.

This Ansible-specific seeding is included in MS1; the general profile-seeding system remains MS2. See [Ansible](docs/ANSIBLE.md).

### SSH, PATH and shell usability

- Optional SSH key generation is disabled by default and independent of Ansible. New Ed25519 keys are generated only when no existing key material prevents it; no implicit rotation or remote enrollment.
- Canonical identity: `/opt/data/.ssh/id_ed25519` and `.pub`, owned by UID/GID 10000, directory/private/public modes 0700/0600/0644. Generated automation keys have no passphrase.
- Agent-home alias: `/opt/data/home/.ssh -> ../.ssh`; one identity for passwd-home OpenSSH and agent subprocess HOME. Conflicts stop rather than merge user directories.
- Future key comments are `hermes-<namespace>`; existing comments and keys remain unchanged. This naming update is source-tested, not retroactively applied to the live key.
- With Ansible enabled, wrapper and uv directories are available in agent and login-shell PATH. Hermes' own Python remains first; `addon-venv/bin` is not globally activated.
- Create missing `.profile`, `.bash_profile` and `.bashrc` under `/opt/data/home`, preserving custom files. Include idempotent PATH defaults and exactly:

```bash
alias ll='ls -l'
alias vim=pyvim
alias cda="cd /opt/data/workspace/ansible"
```

- Create `/opt/data/.profile -> /opt/data/home/.profile` only when the regular runtime-owned source exists and the destination is absent. Existing destinations, including symlinks, remain untouched.
- Existing terminal sessions may retain an older environment; open a new session after changes. An arbitrary non-login `bash -c` does not automatically load profile files.

See [SSH](docs/SSH.md) and [Ansible shell behavior](docs/ANSIBLE.md).

### Skill-change approval

`skills_write_approval` defaults to **true**, is configurable through the walkthrough, JSON boolean and ENV, and maps to native `skills.write_approval`. Explicit false is honored.

Verified behavior: `skill_manage` stages changes for approval when true. This is **not a filesystem security boundary**: generic file and terminal tools are not covered by that upstream gate. Installer-authorized initial seeding remains separate. See [Skills](docs/SKILLS.md).

## MS1 acceptance status

Release: **v0.1.0 — MS1 reached** ([Changelog](CHANGELOG.md)).

- [x] Interactive/JSON/ENV configuration, noninteractive failure paths, precedence, cancellation and protected persistence.
- [x] Fresh stable-1.x selection and digest persistence; no implicit existing-instance upgrade.
- [x] Fresh k3s installation, separate bound home/workspace PVCs, HTTPS routing and read-only diagnostics.
- [x] Earlier live volume-persistence checks across Pod replacement; repeat configure/install/bootstrap without unintended writes.
- [x] Native password login and real-image isolated OIDC/PKCE/signature exchange.
- [x] Auth/URL/proxy changes tested on an isolated real Kubernetes API, including cancellation, concurrency and rollback attempts; simulated readiness is not live proof.
- [x] Fresh live OIDC installation: provider accepts `hermes-test`, correct callback/S256; anonymous browser renders Authelia login.
- [x] Operator-approved proxy CIDR applied to the test installation.
- [x] Fresh Ansible installation and all Python requirements checked as UID 10000; imports, dependency check, inventory, syntax and localhost ping pass.
- [x] `tbo-ansible` discovery and Ansible `AGENTS.md` loading verified; create-only and customized-file preservation tested.
- [x] SSH creation, permissions, agent-home link and repeated-bootstrap nonrotation verified. Namespace-derived naming tested for future keys.
- [x] Native agent terminal and UID-10000 login-shell PATH, aliases and pyvim verified. Live pristine shell templates corrected without restart or key changes.
- [x] Effective skill approval true and actual native skill-change staging verified in an isolated test.
- [x] Conditional profile-link creation and preservation tested; correct existing link verified live.
- [x] End-user SSO login, return to Hermes and subsequent use accepted through the operator's repeated feedback. A separate MFA challenge was not independently observed by the installer tests.
- [x] Stable proxy CIDR configured; live HTTPS and OIDC forwarding verified. The shared Ingress controller was not restarted solely for installer acceptance.

Actual Ingress-controller rescheduling remains an optional operational resilience check, not an MS1 installer blocker. Rebuilding the Hermes namespace does not itself test a Traefik restart.

**MS1 implementation and application checks are accepted as recorded above. Backup/recovery verification is assigned to MS2 and does not block MS1.** The current test deployment uses SSO with Ansible and SSH enabled. Source-only improvements must not be described as already deployed. Detailed test evidence is retained in protected, Git-ignored `.state/`; this overview does not contain credentials or private keys.

## Milestone 2 — General optional seeding and recovery verification

### Backup and recovery acceptance

- [ ] Confirm Velero coverage of both persistent volumes and recovery evidence.

Velero remains operator-managed; this milestone verifies coverage and recovery rather than adding an installer-owned backup system.

### General optional seeding

Not yet implemented as a general feature. Select initial content through `configure.sh`:

- Profiles, for example `universal-system-architect`.
- Profile-specific skills, `SOUL.md` and `USER.md`.
- Workspace templates appropriate to the selected Hermes version.

Preserve existing user content on repeated runs. MS1's Ansible-specific skill and workspace seeding does not imply completion of MS2.

## Scope boundaries

No automatic image upgrades, destructive reset/uninstall command, backup system, identity-provider administration or model-provider setup. Explicitly authorized test resets are operator actions, not an advertised installer feature. Do not equate local tests with live SSO, backup/recovery, multi-architecture or network-isolation acceptance.
