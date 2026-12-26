# kube.hermes_setup_v1 — MS7 release candidate (v0.7.2)

**Released baseline:** [v0.7.1](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/tag/v0.7.1).
**Current work:** [MS7 requirements](MS7_SKILL_MANAGER.md) and [acceptance record](MS7_QA.md).
The MS1–MS4 sections below describe earlier milestones, not the current release
inventory. See the [changelog](../CHANGELOG.md) for intervening releases.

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

## Breaking change and release scope

The replacement release withdraws all v0.1.x releases/tags and v0.2.0. It supports
only one home PVC at `/opt/data`, with `/opt/data/workspace` as an ordinary directory.
Legacy dual-PVC management is refused without modifying existing installations.
Set up a new deployment and transfer supported application data through Hermes
Webapp export/import; see [deployments before v0.3.0](../archive/bevore_v0.3.0_deployment.md).
No automatic conversion or deletion is provided. Operators own data preservation
and any manual fresh deployment. Never bypass refusal by removing legacy settings
or mounts.

MS1/MS2 acceptance below is historical and remains recorded; struck-through storage
claims are obsolete and do not describe the supported layout. The bounded maintenance
release does not imply acceptance of every MS3 scenario; see the verified scope below.

## Milestone 1 — Installation and optional tooling

The following retains the applicable MS1 contract and acceptance evidence.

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

Configuration is protected, Git-ignored JSON under `.state/`. Internal installation identity is preserved. General destructive changes and unsupported drift are rejected. See [Install manual](../docs/CMD_INSTALL.md) for accepted changes and flags.

### Application, storage and authentication

- Resolve the latest stable official 1.x image for a new installation and save its digest. Existing installations do not silently upgrade. The live acceptance baseline is v1.0.2.
- ~~Separate PVCs: `home` at `/opt/data`, `workspace` directly at `/opt/data/workspace`; default capacity 10Gi each. The workspace mount is not a symlink.~~
- Create the Ingress route only. TLS and DNS remain operator-owned.
- Select native **username/password** or **OIDC/SSO**. No HTTP Basic Auth or additional Ingress auth layer.
- OIDC uses a registered public client with PKCE/S256 and callback `PUBLIC_URL/auth/callback`. Registration acknowledgment is not proof of a successful user login.
- Normal installation supports reviewed auth, URL, proxy, skill-approval and optional-feature changes within its documented safety checks. Auth transitions are verified against the v1.0.2 digest; storage/target/image migration is not implied.
- Fresh interactive configuration offers only a uniquely discovered node Pod CIDR for confirmation, with no hardcoded fallback. Explicit and saved values take precedence; absent legacy trust stays unchanged. All peers within an accepted CIDR are trusted for forwarded headers; discovery does not prove the actual proxy source network.
- Model-provider setup remains native Webapp onboarding after login, not an installer responsibility or MS1 acceptance requirement.

### Optional Ansible

Disabled by default; selectable through the same walkthrough, JSON and ENV.

- Separate `/opt/data/addon-venv`; Hermes' own Python environment is unchanged.
- Pins: uv 0.13.14, Python 3.13.18, Ansible 15.1.0, ansible-core 2.22.1 and pyvim 3.0.3.
- Actual bootstrap inputs: `lib/requirements.in` and pinned `lib/requirements.txt`, including requests, urllib3, paramiko, netaddr, jmespath, xmltodict, lxml, python-dateutil, pytz, dnspython, jsonschema, passlib, pyOpenSSL, six and psutil.
- Ansible home at `/opt/data/workspace/ansible`, initially localhost inventory only; private temp/control directories under `/opt/data/ansible`.
- Conditional create-missing seeding of `tbo-ansible`, workspace README and `AGENTS.md`. The skill explains approved Python dependency installation into the addon environment and controller-versus-target requirements.
- No automatic Galaxy dependencies, ansible-lint, remote-host execution or overwriting of user files. Matching environments are reused; incompatible/incomplete environments stop with an actionable error, not silent replacement.

This Ansible-specific seeding is included in MS1; the general profile-seeding system belongs to MS4. See [Ansible](../docs/MANUAL_ANSIBLE.md).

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

See [SSH](../docs/MANUAL_SSH.md) and [Ansible shell behavior](../docs/MANUAL_ANSIBLE.md).

### Skill-change approval

`skills_write_approval` defaults to **true**, is configurable through the walkthrough, JSON boolean and ENV, and maps to native `skills.write_approval`. Explicit false is honored.

Verified behavior: `skill_manage` stages changes for approval when true. This is **not a filesystem security boundary**: generic file and terminal tools are not covered by that upstream gate. Installer-authorized initial seeding remains separate. See [Skills](../docs/MANUAL_SKILLS.md).

## MS1 acceptance status

Release: **v0.1.0 — MS1 reached** ([Changelog](../CHANGELOG.md)).

- [x] Interactive/JSON/ENV configuration, noninteractive failure paths, precedence, cancellation and protected persistence.
- [x] Fresh stable-1.x selection and digest persistence; no implicit existing-instance upgrade.
- [x] ~~Fresh k3s installation, separate bound home/workspace PVCs, HTTPS routing and read-only diagnostics.~~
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

**MS1 implementation and application checks are accepted as recorded above. Backup/recovery verification is assigned to MS3 and does not block MS1.** The current test deployment uses SSO with Ansible and SSH enabled. Source-only improvements must not be described as already deployed. Detailed test evidence is retained in protected, Git-ignored `.state/`; this overview does not contain credentials or private keys.

## Milestone 2 — Configuration usability and diagnostics

### MS2 acceptance status

Release: **v0.2.0 — MS2 reached** ([Changelog](../CHANGELOG.md)).

- [x] Grouped configure walkthrough, bounded read-only suggestions, concise option labels and readable OIDC acknowledgment implemented and operator-accepted.
- [x] Installation plan/output grouped clearly; operator accepted configuration, installation and application behavior.
- [x] Configuration-aware doctor with individual results, conditional optional-feature checks, bounded runtime probes and meaningful summary/exit status implemented and operator-accepted.
- [x] Full local suite: 142 tests. Live doctor on the designated k3s checkout: 30 OK, 0 WARN, 0 FAIL, 3 SKIP; exit 0.

MS2 is complete within the agreed boundaries. Effective agent PATH/alias verification remains a documented diagnostic limitation, not an unfinished feature. Maintenance contracts below are MS3 plans, not shipped commands; profiles and general seeding belong to MS4. This installer release does not upgrade the running Hermes application or alter persistent state.

### Configuration walkthrough improvements

The collected requirements below are implemented in source and locally regression-tested with synthetic kubectl/SSH fixtures, including real pseudo-terminal walkthroughs. **The operator has completed configuration and installation with positive application feedback and accepted the subsequent configure/install presentation revision.** Noninteractive configuration remains offline, precedence and saved formats are unchanged, and interactive discovery is read-only and bounded.

- [x] Explain Kubernetes context as the cluster/user connection, distinct from the deployment namespace.
- [x] If exactly one Kubernetes context is available, offer it as the interactive suggested value; do not silently select the target.
- [x] Display the discovery hint: `kubectl config get-contexts`.
- [x] Replace the technical prompt `Public HTTPS origin (required; TLS is operator-owned)` with `Webapp URL (required, e.g. https://hermes.example.com)`. Explain that this is the browser address used for the Ingress hostname and login redirects; DNS and a valid certificate must already be provided by the operator.

- [x] Explain StorageClass as the existing Kubernetes storage provisioner used to create persistent volumes. Replace the technical empty prompt with `Storage class for persistent data`. List available classes and mark the cluster default; offer the default, or the sole available class, as an interactive suggestion for confirmation. Show the discovery hint `kubectl get storageclass`. Do not guess when several classes exist without a default.

- [x] Explain IngressClass as the existing ingress controller that routes browser requests to the Webapp. Use the prompt `Ingress class for Webapp routing`; list available classes and mark the cluster default. If exactly one class exists, prefill its name so Enter accepts it. Otherwise offer a unique cluster default for confirmation. Always display the discovery hint `kubectl get ingressclass`, including when the value is prefilled. Require explicit selection if multiple classes have no unique default; do not install or change an ingress controller.

- [x] Shorten the trusted-proxy walkthrough to a concise prompt with a prefilled value, a README link and a discovery command. Preserve explicit ENV/input/saved values first; otherwise offer a uniquely discovered node Pod CIDR for interactive confirmation. Do not silently use the hardcoded k3s example when discovery fails or multiple networks require a decision. Show `Hint: kubectl get nodes -o custom-columns=NAME:.metadata.name,PODCIDRS:.spec.podCIDRs` and `Docs: README.md#trusted-proxy-network`. Keep the explanation about trusting other pods and verifying the actual ingress peer network in the README, not a long prompt. Node Pod CIDRs are a suggestion, not proof of the actual proxy source network.

- [x] Clarify the optional SSH transport: it is only for running kubectl on another machine, not the Webapp login or generated agent SSH identity. Use one prompt: `Where should kubectl run (local/user@host) ? [local]:`. Parentheses show accepted inputs; square brackets show the effective suggested value (`local` by default, or the configured remote target). Enter accepts that suggested value. Accept either `local` or a validated `user@host` directly; ask for the operator SSH key path only for `user@host`. Skip all SSH questions for local execution. Preserve explicit saved/input/ENV remote settings. Explain that running the installer directly on the Kubernetes administration host normally needs no additional SSH connection.

- [x] Skip the SSH identity step entirely for local kubectl: show no SSH target, example username or key-path suggestion. For remote execution, insert the actual selected `user@host` into `SSH private key file for <selected user@host> (absolute path) [<existing local key path>]:`. Prefer a valid configured path; otherwise suggest a suitable existing standard private-key file found through local metadata checks. Search the local operator's home, not a path inferred from the remote username. If no suitable key is found, show no invented default and require an explicit absolute path. Always show `Hint: ls -la ~/.ssh/` at this remote-only step. Explain briefly that the file authenticates the installer to the remote kubectl host, not the Hermes agent. Never ask for or display key contents; OpenSSH itself reads the key for authentication.

- [x] Replace `issuer (required)` with `SSO provider URL (required, e.g. https://sso.example.com):`, shown only for OIDC/SSO. Briefly explain that this is the identity provider's issuer URL, not the Hermes Webapp URL. Preserve configured values; do not invent an issuer. Show `Hint: Check your provider's OpenID Connect discovery document (.well-known/openid-configuration) and use its issuer value.` Link to the SSO setup documentation; allow provider-specific issuer paths.

- [x] Replace `client_id (required)` with `SSO application ID (required, e.g. hermes-test):`, shown only for OIDC/SSO. Explain that this is the client ID of the Hermes application registered with the SSO provider, not a username or password. Show `Hint: Use the same client ID in your SSO provider's application registration.` Preserve configured values; an example is not an automatically registered client. Display the required callback derived from the configured Webapp URL: `PUBLIC_URL/auth/callback`.

- [x] Validate SSH target syntax immediately and retry before key selection/discovery.
- [x] Present OIDC registration acknowledgment on readable separate issuer/client ID/redirect URI/Public-no-secret/S256 lines; explicitly state that configure does not register or modify the provider application. `yes` acknowledges, Enter defers; saved acknowledgment format remains stable.
- [x] Operator completed configuration and a fresh installation from the designated checkout; application feedback is positive. This confirms the previous walkthrough revision, not acceptance of the latest layout below.
- [x] Group configure into Context, Kubernetes, Application, Options, Authentication / SSO and Summary; separate questions with blank lines and use concise Ansible/agent SSH-key option labels. No default or configuration-semantic changes.
- [x] Display the install create plan with one indented resource per line, and separate confirmation, creation, readiness and result with blank lines.
- [x] Operator retested and accepted the configure/install presentation from the designated checkout. Doctor reporting is accepted as part of MS2 below.

### Configuration-aware doctor diagnostics

**Implemented, locally tested, synchronized and operator-accepted. Live doctor verification on the designated checkout passes with exit 0 (30 OK, 0 WARN, 0 FAIL, 3 SKIP).** See [Doctor diagnostics](../docs/CMD_DOCTOR.md) for the field coverage, read-only probes and verification limits. Use the clear per-check reporting style of `kube.hermes_setup/doctor.sh`, adapted to v1 rather than copying its legacy component checks. Keep diagnostics read-only, bounded and based on the saved configuration, not configuration-input ENV overrides.

- [x] **Target:** display local/SSH execution, explicit context and namespace; check API connectivity, namespace existence and installation ownership. For remote transport, distinguish connection failure from cluster failure. Never print credential contents.
- [x] **Deployment and storage:** check gateway existence/current rollout readiness, saved image digest and managed-configuration drift. ~~Check each configured PVC is Bound and matches the saved class/capacity and expected Deployment mount.~~ The current check targets the single home PVC and its `/opt/data` mount. Distinguish specification checks from actual filesystem access; do not write test files. ~~Preserve legacy single-PVC semantics.~~
- [x] **Routing and authentication:** verify Service/Ingress backend, hostname and IngressClass, and deployed trusted proxies against saved settings. Check internal application health, public HTTPS with certificate validation, status/authentication mode and expected anonymous HTTP 401 rejection. Explain that 401 is success for this check, not an application failure.
- [x] **Selected login mode:** for native login, verify selected policy and required Secret references/existence without reading passwords. For OIDC, verify issuer, client ID, callback and native-login disablement; check login initiation's provider endpoint, client/callback, code flow and PKCE S256 without following redirects or displaying state/challenge values. Registration acknowledgment is not proof of provider acceptance, browser login or MFA; retain explicit manual follow-up.
- [x] **Optional Ansible tooling:** as the runtime user, verify the addon Python/version, pinned required packages, executable Ansible version commands, workspace/configuration and seeded README, AGENTS.md and tbo-ansible guidance. Preserve customized files; do not require seed-template equality. No playbooks, remote connections or package installation.
- [x] **Optional outgoing SSH identity:** inspect expected key-pair metadata, owner/permissions and agent-home SSH link only. Do not read private keys, generate/rotate keys or test remote access. Respect bootstrap's documented preservation of existing/custom identities instead of requiring a newly generated default pair in every case.
- [x] **Command environment and shell profiles:** verify applicable SSH/addon command resolution and separation of Hermes Python from addon Python. Check applicable /opt/data/home/.profile, .bash_profile and .bashrc metadata, plus /opt/data/.profile linkage, without rejecting preserved custom destinations merely for differing from the seed. Include expected aliases ll='ls -l', vim=pyvim and cda="cd /opt/data/workspace/ansible". Distinguish profile structure from effective agent PATH/aliases: do not source user startup scripts or create persistent terminal sessions to test them. Report SKIP with a reason when safe effective verification is unavailable; an arbitrary container shell is not agent-terminal proof. Mention that existing sessions can retain older settings.
- [x] **Policy and onboarding:** verify deployed skill-write approval matches the saved effective boolean, including explicit false and documented legacy defaults, without triggering skill writes. State that model-provider onboarding is Webapp-managed and not checked; no provider credential reads or paid inference. This informational item does not affect health.
- [x] **Reporting:** use the lean section order Target → Deployment and storage → Routing and authentication → Optional tooling → Policy and summary. Emit individual OK/WARN/FAIL/SKIP results with actionable failure hints, INFO for context/manual follow-up, terminal-aware colours and plain redirected output. Collect failures, continue independent checks and skip dependent checks with reasons. Summarize actual result counts; failed mandatory checks return nonzero. INFO is not a passed check; skipped required verification must not become an unqualified healthy claim.

#### Configure-to-doctor coverage and selection rules

- [x] Audit every configure field against a check or explicit limitation: context, namespace, ssh_target/ssh_identity; public_url, storage_class, ingress_class, storage_size; trusted_proxies; ansible_bootstrap, ssh_keygen and skills_write_approval; mode, username or issuer/client_id, and oidc_registration. Also check saved installation identity and image digest. Never present a configured value as a verified runtime fact without evidence.
- [x] Local execution requires no installer SSH target/key. Ansible disabled skips addon packages, workspace, seeded guidance and Ansible-specific shell checks. SSH generation disabled skips generated-key requirements: missing user-managed keys are not errors. Generic SSH command availability is distinct from key generation.
- [x] Native login skips OIDC; OIDC does not require an inactive native password Secret. Workspace is an ordinary directory on the home PVC. Explicit skill approval false is an expected setting, not failure. Apply documented compatibility defaults to absent legacy optional fields without rewriting configuration.
- [x] Verify the configured home PVC capacity/class as specifications, not free-space or backup guarantees. Proxy-setting equality does not prove the actual ingress peer network. Existing custom files/keys remain untouched; structural checks must respect create-only bootstrap preservation rules.
- [x] Test enabled/disabled combinations, both authentication modes, legacy absence, preserved custom files, drift, timeout, dependency skips, independent-check continuation, summary counts and exit codes. Verify no writes/repairs/restarts, credential-content reads, provider calls for paid inference or external enrollment. Keep implementation, isolated tests and operator acceptance separate.
- [x] Operator accepted the completed doctor for the designated checkout after live verification: 30 OK, 0 WARN, 0 FAIL, 3 SKIP; exit 0. Effective agent PATH/aliases remain an intentional, documented verification limitation, not unfinished implementation. Ansible checks run real version entrypoints with isolated temporary HOME/config/cache paths and cleanup, not audit hooks or monkeypatches; persistent deployment state is unchanged. Publication of v0.2.0 was subsequently authorized separately.

## Milestone 3 — Single-PVC maintenance

v0.3.0 ships the source-implemented commands described in
[Maintenance](../docs/CMD_MAINTENANCE.md): release/status inspection, confirmed restart,
protected plan/upgrade, full archive backup and clean restore through existing Velero,
and authentication-specific credential operations. `render` is excluded. Commands use
saved target/identity and operator permissions, distinguish inspection from mutation,
and require scoped confirmation for disruptive or destructive operations. No shared
infrastructure administration or automatic application upgrade is included.

### Verified checkpoints

- Fresh configure/install on one Bound home PVC; workspace is an ordinary directory.
  The live instance runs digest-pinned Hermes v1.0.3 with OIDC, Ansible, SSH and skill approval.
- Full cold archive capture and destructive CLI clean restore verified **61,725 entries**
  against archive/tree hashes before startup. Cache-marker fixture bytes, hidden files,
  hardlinks, symlinks, user xattrs and addon binaries were restored, not reconstructed.
  Final CLI restore exited 0 without manual repair; doctor: **29 OK / 0 WARN / 0 FAIL /
  3 SKIP**. No recovery lock or staging Pod remained.
- Real protected plan/upgrade applied and reversed a skill-approval policy change on
  the **same v1.0.3 digest**; final approval is true. This is not a cross-version test.
- Live online capture refused sockets without changing gateway UID/restart count;
  helper cleanup and the absence of a new recovery point were verified.
- Release/status/OIDC guidance, restart, backup listing/deletion and no-op plans were
  exercised. Native password rotation in all three modes was tested only on v1.0.2;
  a pre-rotation session returned HTTP 401 afterward. The v1.0.3 instance uses OIDC.
- The single-PVC-only release checkpoint passed 273 isolated tests, Ruff, shell
  syntax and whitespace checks. Earlier development checkpoints included removed
  compatibility code and are not the release test count.
- v0.3.1 cleanup: 267 isolated tests pass, plus Ruff,
  shell syntax and whitespace checks. Management rejects more than one namespace
  PVC before writes; configuration uses the strict current schema without storage
  compatibility fields. The optional real-image smoke was not rerun.
- Operator acceptance of v0.3.1 is pending the planned test; cleanup implementation
  is complete, but the live verification limits below remain unchanged.

### v0.3.2 help improvement

- Main maintenance help lists registered subcommand arguments and options with brief
  descriptions, including all plan selectors. Planning behavior is unchanged.
- 268 isolated tests, Ruff and whitespace checks passed. Operator testing remains
  separate; the test checkout was not modified.

### v0.3.3 help formatting

- Command groups are separated by blank lines; related options stay together.
- 268 isolated tests, including help spacing, plus Ruff and whitespace checks pass.
  This is presentation-only; deployment behavior and verification limits are unchanged.

### v0.3.4 online-backup contract

- `backup create --online` means non-interrupting best-effort capture, without an
  extra opt-in flag. Separate the consistency warning from prior output with a
  blank line; retain the explicit namespace confirmation.
- Skip unsupported runtime objects and record omissions and detected concurrent
  changes in the recovery payload. Mark online capture as best-effort even when
  no changes were detected; this is not database or point-in-time consistency.
- Verify archive bytes and the captured tree; never claim omitted source data was
  preserved. Restore warns about the online consistency limitation while retaining
  checksum, safe-extraction and captured-tree verification.
- Read failures, storage exhaustion, transport failures and corrupt archives remain
  errors. Offline capture stays strict. Keep the existing verified cold recovery
  point until the new online path has passed capture and restore testing.
- [x] Integrated implementation passes 284 isolated tests, including real filesystem
  socket/change capture and restore, and simulated cluster workflows.
- [x] Operator supplied a successful real online capture transcript for v0.3.4.
- [x] Real online clean restore completed with CLI exit 0 and 63,808 captured entries verified; application consistency remains best-effort.

### Backup presentation — included in v0.3.5

- [x] Group create output into target, warning, capture, Velero progress, result and
  cleanup, using indentation and blank lines. Display the backup name once during
  normal progress; retain identifiers in actionable failure guidance.
- [x] Emit progress only when reported state changes, using readable byte units.
  Missing in-flight counters mean not yet reported; missing final warning/error
  counters mean not reported by Velero. Never turn absent evidence into zero.
- [x] Use a labeled result summary, not the `backup list` table row. Separate
  operation completion, application consistency and recovery-test status.
- [x] Keep checksums in backup evidence without cluttering normal output. Show
  interrupted-capture guidance only on failure/interruption, not after success.
- Operator-supplied v0.3.4 output demonstrates an online Completed backup with 11/11
  resources, 1/1 volume capture, 63,801 archive entries, four omissions and one detected
  change. This is reported live capture evidence, not an independently verified restore.

- Final integrated verification: 327 isolated tests passed, with Ruff, shell syntax
  and whitespace checks clean. The matrix below also records the repaired cold
  socket and pre-creation recovery behavior.

### Maintenance repair and full QA — verified locally and live for v0.3.5

- [x] Cold capture: omit and record stale Unix sockets only; retain strict regular-file,
  metadata, source-stability and unsupported-device checks.
- [x] Pre-creation failure: safely remove the owned helper and restore the original
  replica count only after proving no capture remains active; preserve nonzero exit.
- [x] Exercise every maintenance command and selector, including cancellation,
  malformed input, missing evidence, drift and ambiguous failure paths.
- [x] Run authorized live capture/restore, upgrade and native-credential tests;
  retain existing backups and restore the original OIDC operating state afterward.
- [x] Complete [maintenance QA matrix](MAINTENANCE_QA.md), separating local
  simulations, real filesystem tests, live results and outstanding limitations.
- Immediate incident recovery: after read-only confirmation that no Velero operation
  was active, the exact failed helper was removed with identity preconditions and
  the gateway restored to one ready replica. Existing backups were not deleted.

- Final OIDC state restored; doctor 29 OK / 0 WARN / 0 FAIL / 3 SKIP. Operator
  checkout/configuration unchanged; temporary remote QA source and password removed.

### Remaining verification limits

- Online capture and clean restore have now passed live with the corrected resource
  selection. Best-effort capture still does not establish application consistency.
  Older online archives may be refused if additional Pod identity cannot be proved.
- Real v1.0.2-to-v1.0.3 upgrade and post-upgrade native login passed. An observed
  rollout HTTPS failure was recovered via cold restore; bounded convergence then
  passed. Other fault paths are isolated tests as identified in the QA matrix.
- Native rotation on v1.0.3 is not verified; the command retains its tested-image restriction.
- Restore's pre-delete metadata/provenance checks are not independent pre-delete payload
  verification. Full payload/tree verification occurs on fresh storage before startup.
- No blanket final MS3 acceptance is claimed. These limits remain explicit in the
  release scope, rather than being marked tested or silently converted to guarantees.

**MS3 accepted within the v0.3.5 PoC scope.** The operator confirmed backup and restore on the test installation and successful member sign-in after MFA. Native password rotation remains restricted to the tested v1.0.2 runtime; v1.0.3 rotation is not a closeout requirement. The verification limits above still apply. The v0.3.6 release records this acceptance without changing runtime behavior.

MS4 is delivered in v0.4.0; its scope, acceptance and qualification limits are recorded below.

## Optional manual post-setup guides

[Skill installation guides](../post-setup/skills/README.md) document optional manual
steps, including the Matt Pocock collection. They are not executed by the installer
and do not constitute implementation of MS4 profile/content seeding.

## Milestone 4 — Profiles and optional seeding

**v0.4.0 — MS4 reached.** The operator confirmed a complete running RC2
installation, approved the RC3 presentation and authorized stable publication.
The RC3 runtime and dependency pins are retained unchanged. Remaining live
qualification scenarios below are explicit follow-up evidence, not claimed passes.
This remains a lab-use installer, not a production certification.

### MS4 delivery checklist

Checked design items record decisions, not shipped behavior. Check delivery and acceptance items only when the corresponding artifact or test evidence is available.

**Decisions and starter content**

- [x] Agree install choices: stock by default, Architect, Administrator. In fresh interactive setup, specialist roles suggest enabled tool defaults; explicit choices take precedence.
- [x] Agree ownership: seed only on fresh install; no seeded user or environment memory; later alignment starts in an agent session.
- [x] Agree catalog naming, workspace cleanup responsibilities, and exclusions (see catalog below).
- [x] Finalize the selection: both specialized starters use workspace management, Git workspace, canonical OS-aware role development guidance, disposable lab qualification and Markdown PDF. Architect adds architecture decisions; Administrator adds Linux triage and change safety. Only the Ansible option seeds `tbo-ansible`.
- [x] Author and review both starter directories: distinct `SOUL.md`, explicit skill lists, and one shared workspace note. Stock needs no role bundle.

**Skill delivery — review the procedure and verify its stated boundary**

- [x] `tbo-workspace-manager`: close out a sample task without deleting unknown files or losing its deliverable.
- [x] `tbo-workspace-git`: distinguish disposable fixtures from dirty worktrees, unpublished commits and open reviews.
- [x] `tbo-architecture-decision`: produce a decision record with alternatives, a recommendation and a test that could disprove it.
- [x] `tbo-linux-triage`: exercise the local draft on a sample incident; distinguish evidence from inference and stop before repair.
- [x] `tbo-linux-change-safety`: exercise manual and fleet approval examples, including uncertain dispatch without duplicate launch.
- [x] `tbo-ansible`: verify the existing option-owned skill and local workspace additions with both starters; no duplicate seed.
- [x] `tbo-ansible-role-template`: earlier releases demonstrated a bundled miniature role. Superseded in v0.4.2 by guidance-only use of the canonical template, requirements mapping, workspace development/testing and reviewed final-repository transfer. Packaging tests do not establish live derived-role acceptance.
- [x] `tbo-hetzner-ansible-lab`: exercised the approval, provisioning uncertainty, evidence and teardown checks offline. No real cloud provisioning or teardown is claimed. See [executable acceptance worksheets](MS4_SKILL_ACCEPTANCE.md).
- [x] `tbo-markdown-pdf`: `tests/test_starter_pdf.py` exercised a three-page text-first report (selectable text, table, code, HTTP link, metadata, refusal to overwrite or fetch an image). Visual inspection of all three synthetic pages found no overlap, clipping or blank pages. Code or links may flow onto the next page. Rich diagram rendering is not qualified.

**Installer, acceptance and release**

- [x] Operator confirms complete RC2 installation and a running application with
  excellent functional feedback; ongoing operator testing continues. Selected
  starter not specified. This is not merely wizard acceptance.

- [x] Implement wizard selection and shared preflight. Reject missing skills and duplicate destinations before the first cluster or PVC write, naming both sources for a collision.
- [x] Implement one-time installation, a persistent seed receipt, and safe resumption of an interrupted first install. Never infer freshness from an absent receipt.
- [ ] Verify fresh installs for all three choices, including `None`; preserve explicit tool choices and confirm role selection does not grant access or install dependencies.
- [ ] Verify an edited identity, a deleted skill and operator memory survive rerun, upgrade and restore. Verify a pre-MS4 installation is not seeded and the update notice directs alignment to an agent session.
- [x] Document configuration and limitations, record QA evidence and operator acceptance, and approve v0.4.0 publication.

The two unchecked lifecycle scenarios above remain qualification follow-ups; release
authorization does not convert them into performed tests.

### Maintenance CLI follow-up

- [x] Optional per-backup retention (CLI and submitted online/offline manifests exercised in `test_create_ttl_through_cli`): `maintenance.sh backup create --online|--offline --ttl 365d`. Accept positive, bounded retention durations, convert day notation to a Velero-compatible duration, display the effective TTL before capture and set it only on the newly created Backup. Omission must preserve the existing `720h0m0s` default. Reject invalid or overflowing values before mutation; test both modes without changing existing recovery points or cluster defaults.

- Backup creation accepts an exact namespace confirmation as an argument. Batch deletion accepts explicit backup names and an optional prompt skip, preflights every item before writing, and reports partial results without automatic retries. Preserve every installation, lock, UID, volume and terminal-state safeguard. These CLI changes do not authorize a live delete test.

### Agreed behavior

Starter selection and first-install delivery ship in v0.4.0. See the [MS4 QA report](MS4_QA.md) for operator acceptance, local evidence and the remaining end-to-end qualification limits.

- **Choose once.** Interactive setup keeps overview, field editing and review in one terminal session, shows current values and marks required fields, refuses invalid or incomplete saves, and prints the final non-secret configuration readback. On a new installation, `configure.sh` offers **None — stock Hermes** (default, no role content), **Systems Architect** (`universal-system-architect`), and **Systems Administrator** (`universal-system-administrator`). Personal Assistant is not offered. The fresh interactive wizard preselects Ansible and SSH for Architect and Administrator unless specified by answers or environment. Operators may override each prompt. Stock and unattended defaults remain disabled; existing installations are unchanged.
- **Seed the role, not the user.** Before first startup, `install.sh` seeds the selected role's `SOUL.md`, selected skills, and optional workspace guidance such as `AGENTS.md`. Do not create, populate, replace, or clear `memories/USER.md` or `memories/MEMORY.md` as part of a starter. Leave runtime-created and operator-owned memory alone.
- **Validate before installing.** On a fresh install, resolve only the selected starter: each referenced skill must exist and each destination skill name must have exactly one source. Roles may reuse shared skills. Reject duplicate selections and shared/local collisions even if the files are identical; report the role, skill and conflicting sources. No override switch or content comparison. Use the same validation in configuration and before the installer's first cluster or PVC write. Do not audit an existing installation against the starter.
- **Hand ownership to the operator.** Only an interrupted first installation may resume its pending seed. A rerun, upgrade, or restore must neither overwrite edits nor recreate deleted starter files. An existing installation without a seed receipt is not a new installation. On update, report that profile and skill alignment is outside the installer's scope and must be initiated from an agent session.

Acceptance example: install a starter, edit its `SOUL.md`, delete one seeded skill, and add an operator preference. A rerun or upgrade must preserve the edit, deletion, and preference. Restoring that customized backup must not trigger reseeding. MS1's separate Ansible bootstrap does not constitute general starter seeding.

### Workspace ownership for both specialized starters

Catalog layout: `examples/profiles/bootstrap-profiles.json` is the single source for starter labels, skill lists, workspace object lists and suggested configure defaults. Identities live in `examples/profiles/<id>/SOUL.md`, reusable skills in `examples/skills/`, workspace seeds in `examples/workspace/`. Load the selected entry for fresh configuration and first-install verification. Feature-owned `workspace/ansible/` is selected exclusively by the saved Ansible switch, never by directly listing its paths in a profile. No general-purpose rules engine.

Workspace content is selected explicitly, not copied wholesale. The profile catalog lists workspace objects by path relative to `examples/workspace/`; each selected file maps to the same relative path under the instance workspace. Stock selects none. Both specialized starters select `AGENTS.md` from one canonical source. The Ansible option alone owns `workspace/ansible/`, independent of role selection. Validate object paths and destination collisions before writes; never overwrite existing workspace files or reseed them on update.

Seed one shared standing expectation in `workspace/AGENTS.md`: **Before closing a task that created files, remove task-owned disposable output and account for what remains.** Do not overwrite an existing workspace guide. Stock Hermes receives neither this starter note nor these starter skills.

Both specialized starters select the same canonical `tbo-workspace-manager` skill. It owns topic placement, ordinary artifact cleanup and handoff: retain deliverables and evidence, preserve unknown or user-owned files, and obtain approval before archival. Domain-specific checks stay with the owner: `tbo-workspace-git` for repositories and worktrees, `tbo-ansible` for inventory and project fixtures when enabled, and `tbo-hetzner-ansible-lab` for cloud teardown. No separate cleanup skill, scheduled cleanup, or age-based deletion.

### TBO skill catalog for MS4

Use `tbo-` (Tuxbull Open Source; “to be honest”) in the directory and frontmatter name for every project-authored skill, so users see `/tbo-…`. Do not rename upstream bundled skills or mutate existing installations.

| Skill | Delivery and purpose |
|---|---|
| `tbo-workspace-manager` | Both specialized starters: ordinary workspace organization and task closeout, as defined above. |
| `tbo-linux-triage` | Administrator: investigate impact with bounded, read-only evidence. Report impact, evidence, verdict and the next step; never repair under triage authority. |
| `tbo-linux-change-safety` | Administrator: bound a proposed managed Linux change and its approval. Diagnosis belongs to `tbo-linux-triage`; use its evidence (or the operator's rationale for planned work) rather than repeating the investigation. Verify the target and preconditions before writing. |
| `tbo-linux-package-verification` | Both specialist starters (v0.4.1): verify APT/DNF/RPM publication, local availability, resolution and provenance before recommending installation; no automatic package/repository/key changes. |
| `tbo-security-standards-verification` | Both specialist starters (v0.4.1): verify security-reference version, authority, applicability and evidence; separate scanner/SIEM claims from confirmed technical findings and normative judgments. No automatic scans or remediation. |
| `tbo-backup-recovery-verification` | Administrator only (v0.4.1): product-independent recovery evidence and proportional restore verification; reuse existing authorization, proceed within scope and avoid duplicate approval gates. No automatic backup jobs or tools. |
| `tbo-jourfix` | Both specialist starters: joint skill and memory review with complete session evidence, individual decisions and verified outcomes; first-install-only, no approval-policy change. |
| `tbo-cross-component-configuration` | Architect only (v0.4.1): relate effective settings across components to observable intent; verify semantics, precedence, transition safety and end-to-end behavior without automatic changes. |
| `tbo-architecture-decision` | Architect: compare options, recommend a design, define the test that could disprove it. |
| `tbo-workspace-git` | Architect/shared: name and place repositories under the selected workspace's `git/`; preserve project-local naming, account for worktrees, and clean up or archive only with the appropriate consent. |
| `tbo-ansible` | Ansible option alone owns this skill. Incorporate workspace placement, reusable inventory and cleanup guidance here rather than shipping a second workspace-Ansible skill. |
| `tbo-ansible-role-template` | Both specialists: guidance-only use of `Tuxbull-Open-Source/ansible.template`; map requirements, develop/test under `<workspace>/ansible/roles/<RoleName>` and transfer reviewed work to the final repository. No bundled role code or automatic target execution (v0.4.2 correction). |
| `tbo-hetzner-ansible-lab` | Architect/shared: qualify designs by building real disposable fixtures when requested. Require operator-approved scope, budget, identity, lifetime, evidence and teardown verification. No cloud resources or credentials at seeding time. |
| `tbo-document-publishing` | Shared editorial checks and Markdown adapter for native PDF tools. No bundled renderer or automatic dependency installation. |

Do not seed `graylog-api-search` or create a `tbo-` replacement. When site policy calls for Graylog evidence, use the configured Graylog MCP integration for bounded, read-only searches. If it is not configured or accessible, report that gap; do not silently fall back to direct API calls. Do not seed an endpoint or credentials.

Do not seed `github-setup-access` or `hermes-log-watchdog` with the Architect. Skill availability does not imply installed tools, access, permission, or a successful live test.

### Change preparation and evidence (Administrator design target)

Use the same prepare → confirm → execute → record workflow for a manual change or an operator-requested automation run. A workspace preference such as `tbo-prefs/tbo-linux-change-safety/changes.md` maps a target and change type to its change record, recovery owner, and backup method. It is routing guidance, not a backup, proof of recoverability, a history of jobs, or standing approval. Do not ship real site mappings. Ask when ownership or routing is unknown.

Before approval, name the exact targets, proposed manual action or automation job and effective limit, expected effects, possible outage/reboot, and recovery coverage and gaps. Separate configuration recovery from application data and external storage. Identify who can initiate recovery and which reversals require separate approval. Record each agent-executed or agent-dispatched operation in the agent worklog with approval scope, evidence, result and a link or run ID. Keep manual change history and automation-native audit records distinct; preserve mandatory target audit requirements. Do not transcribe every automation task into a human-maintained changelog. Do not ship a separate `tbo-ansible-fleet-change` skill: `tbo-linux-change-safety` covers one or many targets. For fleet jobs, (1) show the resolved host list before approval; (2) reconcile the controller run ID and per-host outcomes against that approved list afterward. If the launch response times out, check Ascender for the original run before retrying. If dispatch remains uncertain, record it as unverified and do not relaunch.

## Milestone 7 — Skill Manager

Inventory the default profile, distinguish source from comparison state, and
keep the catalog writer limited to eligible TBO catalog entries. First-install
selection, live planning and confirmed apply remain separate operations.
MS7-11 specifies read-only package and usage metadata with sorting. MS7-12 uses
existing fingerprints and current reference files without a historical archive.
MS7-13 defines file comparisons, UTC modification times and change statistics.
MS7-14 specifies an on-demand, read-only color diff with switchable wrapping.
MS7-15 was withdrawn. MS7-16 specifies a version-checked native Hermes adapter
for individual Stock updates and resets. Unverified adapters remain read-only.
MS7-17 specifies a contextual action menu, a shared plan preview and separate
apply confirmation. Under MS7-18, files dropped upstream count as local-only:
Update preserves them, Reset deletes them and bulk update skips the package.
These are agreed requirements, not a declaration of implementation or acceptance.

MS7-19 adds a [persona portability goal](MS7_SKILL_MANAGER.md#ms7-19--portable-persona-snapshot):
transfer learned knowledge, personality and skills to another installation
without copying the source environment. One snapshot supports Migration and
Clone, with component selection at import and the destination's technical
identity preserved. Both modes reset all activity counters of imported skills
to zero, leaving skipped skills untouched. MS7-20 specifies a single versioned UTF-8 JSON document
containing eligible text files from all installed default-profile skills,
including unmodified Stock packages. Deliberately omitted binary resources
trigger warnings without blocking import; read failures remain incomplete
captures. MS7-21 specifies interactive offline,
read-only inspection and integrity checks. MS7-22 compares a snapshot with a
live agent or another snapshot offline, excluding usage statistics from all
comparisons. MS7-23 specifies selective import with independent whole-file
Keep or Replace decisions for memory and user profile, a preview and separate
confirmation. MS7-24 records source capabilities and offers an optional
`PERSONA_HANDOVER.md` at import instead of an automatic dependency checker.
MS7-25 specifies private `0600` plaintext exports with a confidentiality
warning, no secret scanner and no automatic redaction of eligible content.
MS7-26 keeps export and planning online, with offline import writes and
verification followed by gateway and consumer health checks. Velero backup
advice includes a non-blocking warning above 24 hours. An ordinary import
requires a validated setup-local export of the destination persona, offers an
optional isolated restore test and still requires explicit confirmation. MS7-27 gates
compatibility on schema support and retains destination skill ownership and
update references. Portable import has separate permissions: eligible TBO
packages absent from the target catalog and unregistered Hub packages may be
imported as Custom with explicit consent, without expanding Skill Manager writes.
Historical Hub origin stays in the snapshot and optional handover; Skill Manager
shows only current destination ownership.
Persona imports target the source activation preference for selected skills
even when files match, subject to enforced destination policy. Skill Manager
activation remains read-only.
MS7-28 defaults exports to the active installer's `personas/`
and offers `--global` for per-user storage. MS7-29 combines only these two
locations in `persona manage`, following Skill Manager navigation without a
separate listing command. See the [Persona Manager guide](../docs/CMD_MAINTENANCE.md#persona-manager).
MS7-30 specifies native Hermes locks for individual or all currently installed
skills, with explicit unlock and installer-side enforcement. New skills remain
possible; no instance-wide freeze or filesystem sandbox is implied.

The [implementation](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/pull/43)
has isolated tests and a Kubernetes preview on Hermes v1.0.8. The preview
covered selected live writes, not a destructive restore. Final operator acceptance
is pending. Track agreed changes in [MS7 requirements](MS7_SKILL_MANAGER.md)
and record verification separately in [MS7 QA](MS7_QA.md).

## MS8-01 — Shared manager UI components

**In progress — overview, actions and inspection exercised live.** Match the Skill Manager in
both information hierarchy and keyboard interaction, not just shortcuts.
Review the actual full-screen views side by side before acceptance. See the
[visual contract](PERSONA_QA.md#visual-acceptance-ms8-01).

Both managers use `setup_screen.session`, `tui_layout` and
`skill_compare` for terminal sessions, layout and comparison. See the
[Persona verification matrix](PERSONA_QA.md) for acceptance boundaries.
Continue to share navigation, tables, terminal
resizing, scrolling, status colours, search, filters, menus, confirmations,
file browsing and diff rendering between Skill Manager and Persona Manager.
Keep skill provenance and updates separate from snapshot validation and
transfer. No full rewrite, new TUI dependency or general-purpose framework.
Verify both managers retain their MS7 controls and confirmation safeguards
in full-screen and line modes. This refactoring does not block MS7.

## MS8-02 — Team Shell

Optional guided tmux sessions with explicit keyboard handoff, private inventory,
parallel tasks and verified closeout. Skill 0.5.0 supports attended SSH and guarded read-only menu steps,
defaults to 30 ms and tracks explicit retention. See [requirements, safeguards and delivery
plan](MS8_TEAM_SHELL.md) and [acceptance evidence](MS8_TEAM_SHELL_QA.md).
The protocol is not a background service or a grant of host access.

## Scope boundaries

No automatic image upgrades, general reset/uninstall command, separate backup engine, identity-provider administration or model-provider setup. v0.3.0 includes reviewed maintenance changes and destructive clean restore through operator-managed Velero within the documented verification limits. Explicitly authorized test resets are separate operator actions. Do not equate local tests with live SSO, backup/recovery, multi-architecture or network-isolation acceptance.
