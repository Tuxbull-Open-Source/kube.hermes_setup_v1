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

This Ansible-specific seeding is included in MS1; the general profile-seeding system belongs to MS4. See [Ansible](docs/ANSIBLE.md).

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

**MS1 implementation and application checks are accepted as recorded above. Backup/recovery verification is assigned to MS3 and does not block MS1.** The current test deployment uses SSO with Ansible and SSH enabled. Source-only improvements must not be described as already deployed. Detailed test evidence is retained in protected, Git-ignored `.state/`; this overview does not contain credentials or private keys.

## Milestone 2 — Configuration usability and diagnostics

### MS2 acceptance status

Release: **v0.2.0 — MS2 reached** ([Changelog](CHANGELOG.md)).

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

**Implemented, locally tested, synchronized and operator-accepted. Live doctor verification on the designated checkout passes with exit 0 (30 OK, 0 WARN, 0 FAIL, 3 SKIP).** See [Doctor diagnostics](docs/DOCTOR.md) for the field coverage, read-only probes and verification limits. Use the clear per-check reporting style of `kube.hermes_setup/doctor.sh`, adapted to v1 rather than copying its legacy component checks. Keep diagnostics read-only, bounded and based on the saved configuration, not configuration-input ENV overrides.

- [x] **Target:** display local/SSH execution, explicit context and namespace; check API connectivity, namespace existence and installation ownership. For remote transport, distinguish connection failure from cluster failure. Never print credential contents.
- [x] **Deployment and storage:** check gateway existence/current rollout readiness, saved image digest and managed-configuration drift. Check each configured PVC is Bound and matches the saved class/capacity and expected Deployment mount. Distinguish specification checks from actual filesystem access; do not write test files. Preserve legacy single-PVC semantics.
- [x] **Routing and authentication:** verify Service/Ingress backend, hostname and IngressClass, and deployed trusted proxies against saved settings. Check internal application health, public HTTPS with certificate validation, status/authentication mode and expected anonymous HTTP 401 rejection. Explain that 401 is success for this check, not an application failure.
- [x] **Selected login mode:** for native login, verify selected policy and required Secret references/existence without reading passwords. For OIDC, verify issuer, client ID, callback and native-login disablement; check login initiation's provider endpoint, client/callback, code flow and PKCE S256 without following redirects or displaying state/challenge values. Registration acknowledgment is not proof of provider acceptance, browser login or MFA; retain explicit manual follow-up.
- [x] **Optional Ansible tooling:** as the runtime user, verify the addon Python/version, pinned required packages, executable Ansible version commands, workspace/configuration and seeded README, AGENTS.md and tbo-ansible guidance. Preserve customized files; do not require seed-template equality. No playbooks, remote connections or package installation.
- [x] **Optional outgoing SSH identity:** inspect expected key-pair metadata, owner/permissions and agent-home SSH link only. Do not read private keys, generate/rotate keys or test remote access. Respect bootstrap's documented preservation of existing/custom identities instead of requiring a newly generated default pair in every case.
- [x] **Command environment and shell profiles:** verify applicable SSH/addon command resolution and separation of Hermes Python from addon Python. Check applicable /opt/data/home/.profile, .bash_profile and .bashrc metadata, plus /opt/data/.profile linkage, without rejecting preserved custom destinations merely for differing from the seed. Include expected aliases ll='ls -l', vim=pyvim and cda="cd /opt/data/workspace/ansible". Distinguish profile structure from effective agent PATH/aliases: do not source user startup scripts or create persistent terminal sessions to test them. Report SKIP with a reason when safe effective verification is unavailable; an arbitrary container shell is not agent-terminal proof. Mention that existing sessions can retain older settings.
- [x] **Policy and onboarding:** verify deployed skill-write approval matches the saved effective boolean, including explicit false and documented legacy defaults, without triggering skill writes. State that model-provider onboarding is Webapp-managed and not checked; no provider credential reads or paid inference. This informational item does not affect health.
- [x] **Reporting:** use the lean section order Target → Deployment and storage → Routing and authentication → Optional tooling → Policy and summary. Emit individual OK/WARN/FAIL/SKIP results with actionable failure hints, INFO for context/manual follow-up, terminal-aware colours and plain redirected output. Collect failures, continue independent checks and skip dependent checks with reasons. Summarize actual result counts; failed mandatory checks return nonzero. INFO is not a passed check; skipped required verification must not become an unqualified healthy claim.

#### Configure-to-doctor coverage and selection rules

- [x] Audit every configure field against a check or explicit limitation: context, namespace, ssh_target/ssh_identity; public_url, storage_class, ingress_class, storage_size and optional workspace_size; trusted_proxies; ansible_bootstrap, ssh_keygen and skills_write_approval; mode, username or issuer/client_id, and oidc_registration. Also check saved installation identity and image digest. Never present a configured value as a verified runtime fact without evidence.
- [x] Local execution requires no installer SSH target/key. Ansible disabled skips addon packages, workspace, seeded guidance and Ansible-specific shell checks. SSH generation disabled skips generated-key requirements: missing user-managed keys are not errors. Generic SSH command availability is distinct from key generation.
- [x] Native login skips OIDC; OIDC does not require an inactive native password Secret. Absent legacy workspace_size does not require a separate workspace PVC. Explicit skill approval false is an expected setting, not failure. Apply documented compatibility defaults to absent legacy optional fields without rewriting configuration.
- [x] Verify configured resource capacities/classes as specifications, not free-space or backup guarantees. Proxy-setting equality does not prove the actual ingress peer network. Existing custom files/keys remain untouched; structural checks must respect create-only bootstrap preservation rules.
- [x] Test enabled/disabled combinations, both authentication modes, legacy absence, preserved custom files, drift, timeout, dependency skips, independent-check continuation, summary counts and exit codes. Verify no writes/repairs/restarts, credential-content reads, provider calls for paid inference or external enrollment. Keep implementation, isolated tests and operator acceptance separate.
- [x] Operator accepted the completed doctor for the designated checkout after live verification: 30 OK, 0 WARN, 0 FAIL, 3 SKIP; exit 0. Effective agent PATH/aliases remain an intentional, documented verification limitation, not unfinished implementation. Ansible checks run real version entrypoints with isolated temporary HOME/config/cache paths and cleanup, not audit hooks or monkeypatches; persistent deployment state is unchanged. Publication of v0.2.0 was subsequently authorized separately.

## Milestone 3 — Maintenance workflow

Agreed command contracts below are **pending implementation and validation**, not delivered behavior. Finalize `maintenance.sh` with the following interface; `render` is explicitly excluded.

```bash
./maintenance.sh --help
./maintenance.sh check-release
./maintenance.sh status
./maintenance.sh restart
./maintenance.sh plan
./maintenance.sh plan --latest-stable
./maintenance.sh plan --version <version>
./maintenance.sh upgrade PLAN
./maintenance.sh backup --help
./maintenance.sh backup create --online
./maintenance.sh backup create --offline
./maintenance.sh backup list
./maintenance.sh backup delete BACKUP
./maintenance.sh restore BACKUP --accept-data-loss
./maintenance.sh show-passwords
./maintenance.sh rotate-passwords [--prompt|--generate|--from-env]
```

### Common contract

- [ ] Use saved configuration, installation identity, explicit Kubernetes context and selected local/SSH connection. Honor authentication mode, optional features and legacy layouts. No sudo or automatic privilege escalation; require the operator's existing permissions.
- [ ] Separate read-only inspection from mutation, credential disclosure and destructive recovery. Never change shared infrastructure or another installation. Validate ownership before writes; show effects and require appropriate confirmation.
- [ ] Bound operations, show progress and actionable failures, preserve unrelated work and never claim completion from request acceptance alone. Validate normal, failure, cancellation, stale-state and repeated-execution paths before acceptance.

### Inspection and lifecycle

- [ ] **`--help`:** concise command groups and one-line purposes, marking read-only, mutating, credential-exposing and data-loss operations. Available without saved configuration, cluster access or credential reads. Each command has its own `--help` with exact arguments, prerequisites and examples.
- [ ] **`check-release`:** check releases of the **kube.hermes_setup_v1 installer repository**, not container images. Identify the current checkout version/commit and local modifications; report whether newer stable releases exist. Print the changelog for **each newer release in version order**, followed by a one-line alignment hint using the verified remote and exact tag, for example `git fetch origin tag <tag> && git switch --detach <tag>`. Do not execute hints, fetch into the checkout or change Git state. Warn to preserve local changes first; never suggest forced checkout/reset. Report unavailable release data or an unidentifiable current version explicitly rather than claiming up to date. Switching installer versions does not deploy the application.
- [ ] **`status`:** compact target/context/namespace/URL, readiness, running image version/digest, configured PVC status, auth mode and Ansible/SSH-generation/skill-approval selections. Distinguish saved settings from observed state; show installer-managed running → saved differences when changes are pending. Do not assume unexplained drift is intended or repair it. Exclude conversations, provider settings, user skills and workspace contents from managed-setting comparisons. Point unhealthy results to `doctor.sh`; status is not a duplicate diagnostic suite. No credentials displayed.
- [ ] **`restart`:** show the owned gateway Deployment and target, warn of session/task interruption and require confirmation. Restart only gateway, wait with a bounded timeout and report readiness/recovery hints. Preserve PVCs, credentials and configuration; do not apply pending settings, upgrade images or restart shared infrastructure.

### Application upgrade planning and execution

- [ ] **`plan`:** target the tested Hermes application baseline explicitly defined by the selected installer release, **not** the installation's currently saved image pin.
- [ ] **`plan --latest-stable`:** resolve the latest stable official Hermes **1.x** application image. **`plan --version <version>`:** select a specific stable official Hermes **1.x** version. Flags are mutually exclusive; reject unavailable versions, prereleases and unsupported majors. No silent downgrade; downgrade policy remains separately unresolved.
- [ ] Show running and selected versions, selection source, immutable resolved digest, affected resources/configuration, expected interruption, compatibility and backup prerequisites. Save a protected local plan containing installation identity and observed relevant deployment revision. Report nothing to upgrade when target and managed configuration match. No cluster writes, automatic backup or change to saved deployment settings. No sudo. The release baseline must be explicit and tested rather than inferred.
- [ ] **`upgrade PLAN`:** verify plan integrity, installation identity, compatibility and relevant current state; reject stale plans. Display changes and prerequisites, require explicit confirmation and apply only planned installer-owned changes using the recorded digest—no fresh latest lookup. Preserve PVCs, credentials and unrelated configuration. Wait for rollout and check application health/authentication gate; update saved installation state only after success. On failure report actual changed state and recovery options. Do not promise image rollback reverses data migrations; no automatic data restore.

### Full backup and clean restore

Velero remains operator-managed. These commands integrate with an existing supported Velero setup; they do not install or reconfigure Velero or introduce a separate backup engine. Detailed storage-driver and data-mover compatibility must be verified before implementation claims.

- [ ] **`backup create --online|--offline`:** require exactly one explicit mode, show scope and request confirmation. Always protect the complete installation's resources and data on **all configured volumes**, including home/workspace or the legacy single-PVC layout. Resource metadata alone is not data protection; fail if required volume data cannot be protected. Backups contain sensitive data, including credentials and SSH identities; never display contents. Full means a complete recoverable installation, even when the backend uses incremental/deduplicated storage.
- [ ] Create a uniquely named actual **Velero Backup resource**, print its name immediately and display phase/item/volume progress while waiting. Velero owns any underlying Jobs. Wait for completion with a bounded timeout; report backup name, namespace, result, processed/total resources, each volume's data result, warnings/errors and duration. Success requires successful required volume-data operations as well as overall completion; partially failed, failed or unverified results return nonzero. Completed backup is not proof of tested recovery.
- [ ] **Online:** keep the application running without intentional pause/restart. Explain that concurrent writes and separately captured volumes may prevent application consistency. Verify Hermes database behavior and the backup mechanism; never silently stop writers. Ctrl-C or wait timeout leaves the backup running and prints its identifier and inspection instructions.
- [ ] **Offline:** verify the cold-backup mechanism before stopping anything; record the original replica count, warn of downtime and require confirmation. Scale down and wait for all writers to stop, then capture data. CSI snapshots require verified driver support; filesystem backup may require a temporary non-writing Pod mounting the claims after application shutdown. Account for a zero-replica Deployment in the backup and retain the intended restart state. Restore the original replica count and verify readiness after safe backup completion or controlled failure recovery. Interruption/timeout must not resume writes while capture is still active; report backup and application recovery separately. Do not leave downtime or cleanup failures hidden.
- [ ] **`backup list`:** filter by installation identity, newest first; show context/namespace and UTC once. One row per backup: exact untruncated name, creation time, recorded online/offline mode, Velero status, successful/expected volume-data count, size, expiry and warning/error counts. Unknown evidence stays `unknown`, not assumed success. Size means reliably reported volume-data bytes processed, human-readable and summed across volumes—not PVC capacity, deduplicated physical usage or only the resource archive. Snapshot-only/unavailable metrics show `unknown`; explain the definition in help. No unverified recoverability claim.
- [ ] **`backup delete BACKUP`:** exact single name, verified installation ownership and no in-progress backup deletion. Show identity/date/status/available size; warn of recovery-point and associated-data/snapshot removal. Require typing the exact backup name, submit Velero deletion, wait with a bounded timeout and verify cleanup outcome. No wildcards or bulk deletion; running application/PVCs remain untouched. Deduplication means displayed size is not guaranteed immediately reclaimed space.
- [ ] **`restore BACKUP --accept-data-loss`:** full **clean replacement only**, never merge/overlay into populated volumes. Verify backup identity, completion, volume-data availability and compatibility. Inventory current and backed-up resources; show all deletion/replacement effects and require both the flag and interactive target confirmation. Stop writers, replace resources within the approved installation boundary and restore onto empty/recreated volumes through the supported Velero mechanism. Remove objects inside that boundary absent from the backup. Unexpected/unowned objects block until their disposition is explicitly approved; no implicit namespace-wide deletion or cross-installation/shared-infrastructure changes.
- [ ] Warn that post-backup conversations, provider settings, skills, workspace files and SSH identities will be lost/reverted. Show restore progress and summary, restore the intended replica count only after successful recovery and check readiness/application health. Partial restore failure leaves the application stopped with recovery guidance, never silently switches backups. Reproduce backed-up application data and configuration, not Kubernetes-generated UIDs/IPs/timestamps.

### Authentication-specific credential operations

- [ ] **`show-passwords`, native mode:** show only installer-managed login username/password after target display and explicit interactive confirmation, before credential reads. Require a terminal and refuse redirected/noninteractive secret output; no credential logs/files. Warn that terminal recording can capture output. If only a non-recoverable hash exists, explain that rotation is required. Never reveal signing/encryption keys, provider API keys, OIDC tokens or SSH private keys.
- [ ] **`show-passwords`, OIDC mode:** print non-secret registration guidance from saved settings and the supported application contract: issuer, client ID, exact callback, public client/no secret, Authorization Code grant, response type `code`, required S256 PKCE and scopes `openid profile email`. Explain provider-side access/MFA and that no registration is created/modified. No password-reveal confirmation or terminal-only restriction for this non-secret branch; no invented provider-specific fields.
- [ ] **`rotate-passwords [--prompt|--generate|--from-env]`:** native login only; reject OIDC with provider-management guidance. Modes are mutually exclusive; default to hidden double-entry prompt. Generate a strong random password or read a documented ENV variable without logging it. Show target and confirm; perform a supported Secret/deployment transition, preserving other configuration/data. Verify rollout and authentication before declaring success. Generated passwords are revealed once after success with protected terminal output; ENV passwords are never printed. Report failure/recovery and interruptions. Verify, rather than assume, whether existing sessions are invalidated. No signing/encryption-key, provider-key or SSH-key rotation.

Implementation, isolated testing and operator acceptance must be recorded separately. Recording these contracts does not authorize running maintenance operations or publishing changes.

## Milestone 4 — Profiles and optional seeding

Not yet implemented as a general feature. Select initial content through `configure.sh`:

- Profiles, for example `universal-system-architect`.
- Profile-specific skills, `SOUL.md` and `USER.md`.
- Workspace templates appropriate to the selected Hermes version.

Preserve existing user content on repeated runs. MS1's Ansible-specific skill and workspace seeding does not imply completion of MS4.

## Scope boundaries

No automatic image upgrades, general reset/uninstall command, separate backup engine, identity-provider administration or model-provider setup. MS3 explicitly scopes reviewed application upgrades and destructive clean restore through operator-managed Velero; these remain pending, not current installer capabilities. Explicitly authorized test resets are separate operator actions. Do not equate local tests with live SSO, backup/recovery, multi-architecture or network-isolation acceptance.
