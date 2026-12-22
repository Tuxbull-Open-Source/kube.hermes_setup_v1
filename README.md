# kube.hermes_setup_v1

A lightweight Kubernetes installer for the official Hermes Agent 1.x image and its integrated Webapp, with persistent storage, an Ingress route, and a choice of native username/password login or external OIDC SSO.

**Lab use only. Never use this proof-of-concept installer in production.** Upgrading a customized installation requires familiarity with Kubernetes, Hermes and the recovery procedure.

**Session tokens are for a trusted LAN or behind a VPN only. Never enable them on a public Internet endpoint.**
Anyone who has the single token string and can reach the Webapp can sign in without a password, SSO or MFA.
Access is off by default. [Existing installations, prerequisites and recovery](docs/CMD_MAINTENANCE.md#private-session-tokens).

**Before opting in, keep a verified token-off backup:**
automated restore refuses backups captured with token access enabled.

**[v0.6.0 — TBO Skill Manager](CHANGELOG.md#v060--tbo-skill-manager)**
customizes starter skills before installation and supports explicitly confirmed changes on a running gateway.
Try `./maintenance.sh skill manage --demo` without a cluster. Existing skills are not automatically refreshed.
Review the recovery limits in the changelog before upgrading.

For a new installation, once the v0.6.0 tag is published:

```sh
git clone --branch v0.6.0 --depth 1 https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1.git
cd kube.hermes_setup_v1
./configure.sh
```

Saving configuration does not deploy. The [MS4 QA report](steering/MS4_QA.md) records operator-confirmed installation and operation, automated evidence, and remaining live qualification limits. This release remains for lab use; it does not claim production certification.

![Hermes Webapp desktop with chat navigation on the left, an active conversation in the center, and a terminal running an Ansible localhost check on the right.](docs/images/hermes-webapp-desktop.png)

## Features

### Configuration and agent environment

| Feature | What it provides |
| --- | --- |
| **Interactive instance configuration** | Guided `configure.sh` setup with field editing, validation and review; JSON and environment inputs for unattended configuration. |
| **Built-in starter profiles** | Stock Hermes, Systems Architect or Systems Administrator, selected for a fresh installation. |
| **[Built-in skill seeding](#starter-skills)** | Deliver selected starter skills once; preserve later operator edits, memory and intentionally deleted skills. |
| **Optional Ansible development environment** | A dedicated pinned Python/Ansible environment, prepared workspace, templates and `tbo-ansible` guidance for agents; separate from Hermes' own Python environment. |
| **[Local Chromium](https://github.com/NousResearch/hermes-agent/blob/v1.0.3/Dockerfile)** | The official Hermes runtime image supplies local Chromium for browser automation; no separate browser container is required. Browser availability is an upstream image capability, not starter seeding. |
| **Native login or OIDC SSO** | Native username/password authentication or integration with an existing identity provider; TLS and provider configuration remain operator-owned. |
| **Persistent agent data and workspace** | One home PVC contains configuration, skills, agent data and the ordinary workspace directory. |
| **Optional outgoing SSH identity** | Create-only persistent SSH keys; existing identities are preserved. |
| **Local or SSH-based management** | Run kubectl locally or on a selected SSH administration host, without installer-side sudo. |

### Starter skills

**[TBO Skill Manager](docs/CMD_MAINTENANCE.md#tbo-skill-manager)** — run `./maintenance.sh skill manage`
after configuration to customize a starter, or later to compare installed skills and plan changes.
Only `./maintenance.sh skill apply` confirms and writes a live plan.

![Skill Manager demo showing 21 catalog skills, one update and one optional installation selected](docs/images/skill-manage.png)

*Offline demo: press M to switch views. No files are installed or changed.*

Stock Hermes has no specialist skills. The Ansible option is independent of the starter profile.

#### Both specialist starters

- [`tbo-workspace-manager`](examples/skills/tbo-workspace-manager/SKILL.md) — Keep task files together and remove only verified temporary output.
- [`tbo-workspace-git`](examples/skills/tbo-workspace-git/SKILL.md) — Protect local Git work, preview a specific commit and update shared checkouts safely.
- [`tbo-ansible-role-template`](examples/skills/tbo-ansible-role-template/SKILL.md) — Develop and test roles from the canonical Tuxbull template.
- [`tbo-hetzner-ansible-lab`](examples/skills/tbo-hetzner-ansible-lab/SKILL.md) — Plan temporary Hetzner labs, verify which role was tested and check for billable resources after cleanup.
- [`tbo-markdown-pdf`](examples/skills/tbo-markdown-pdf/SKILL.md) — Create text-first PDF reports.
- [`tbo-skill-reviewer`](examples/skills/tbo-skill-reviewer/SKILL.md) — Review proposed skill edits for conflicts and useful changes in behavior.
- [`tbo-memory-reviewer`](examples/skills/tbo-memory-reviewer/SKILL.md) — Preview what a pending memory change would add, overwrite or remove.
- [`tbo-linux-package-verification`](examples/skills/tbo-linux-package-verification/SKILL.md) — Verify package availability and provenance.
- [`tbo-security-standards-verification`](examples/skills/tbo-security-standards-verification/SKILL.md) — Check security requirements against evidence.

#### Architect only

- [`tbo-architecture-decision`](examples/skills/tbo-architecture-decision/SKILL.md) — Compare designs and record decisions.
- [`tbo-cross-component-configuration`](examples/skills/tbo-cross-component-configuration/SKILL.md) — Align settings across services.

#### Administrator only

- [`tbo-linux-triage`](examples/skills/tbo-linux-triage/SKILL.md) — Investigate Linux outages and distinguish confirmed restart causes from hypotheses.
- [`tbo-linux-change-safety`](examples/skills/tbo-linux-change-safety/SKILL.md) — Define a Linux change for approval, control rollout and verify service from the user’s perspective.
- [`tbo-backup-recovery-verification`](examples/skills/tbo-backup-recovery-verification/SKILL.md) — Check which data can be recovered and verify authorized restores with application-level tests.

#### Ansible option

- [`tbo-ansible`](examples/skills/tbo-ansible/SKILL.md) — Resolve inventory targets, diagnose dependencies and test reversible playbooks.

See [what gets installed or recreated](docs/MANUAL_SKILLS.md#delivery-and-updates) and [how skill selection is tested](steering/SKILLS_QA.md).

**Contributing skills:** [Check a skill for private data, portability and safe defaults before publishing.](docs/SKILL_CONTRIBUTING.md)

### Optional model provider (manual setup)

[Use a Claude subscription with Hermes](post-setup/CLAUDE_SUBSCRIPTION_PLAN.md) — Install the experimental Claude Code provider after deployment, sign in and verify access from a Webapp chat. The installer does not change your model.

<a id="optional-skills-manual-installation"></a>

### Optional skills

No starter or Ansible option includes these by default. For example, choose Administrator in
`./configure.sh`, then add two optional skills in `./maintenance.sh skill manage` before `./install.sh`.
On an existing gateway, save a plan and use `./maintenance.sh skill apply` for the default profile.
For other profiles see [how to add an optional skill](post-setup/skills/README.md#install-a-catalog-skill).

- [`tbo-ansible-galaxy-publishing`](post-setup/skills/optional/tbo-ansible-galaxy-publishing/SKILL.md) — Verify the release source, track the Galaxy import and test the version users actually download.
- [`tbo-installer-testing`](post-setup/skills/optional/tbo-installer-testing/SKILL.md) — Test fresh installs, upgrades and recovery. Check what users receive and what must stay unchanged.
- [`tbo-git-publication-safety`](post-setup/skills/optional/tbo-git-publication-safety/SKILL.md) — Verify what leaves Git, confirm pushes, PRs and merges, and check release assets.
- [`tbo-security-report-verification`](post-setup/skills/optional/tbo-security-report-verification/SKILL.md) — Check security report totals, spot missing data sources and distinguish reported actions from verified outcomes.
- [`tbo-documentation-workflow`](post-setup/skills/optional/tbo-documentation-workflow/SKILL.md) — Write and review technical guides so readers can check prerequisites, follow the steps and verify the result.
- [`tbo-skill-upstream-reviewer`](post-setup/skills/optional/tbo-skill-upstream-reviewer/SKILL.md) — Decide which local improvements to share and prepare a sanitized skill diff for review.

### Health checks, maintenance and recovery

| Command | What it provides |
| --- | --- |
| **`doctor.sh`** | Configuration-aware health checks for deployment, storage, routing, authentication and optional tooling, with OK/WARN/FAIL/SKIP results. |
| **`maintenance.sh status`** | Readiness, running image, home PVC and managed running-versus-saved settings. |
| **`maintenance.sh session-token show`** | [Display the active credential](docs/CMD_MAINTENANCE.md#display-the-existing-token) in a private terminal after confirmation. No restart or rotation. |
| **`maintenance.sh session-token rotate` / `disable`** | Replace or revoke the shared token. Both restart the gateway. Rotation does not print the replacement. |
| **`maintenance.sh restart`** | A confirmed gateway restart without applying pending configuration or upgrading the application. |
| **`maintenance.sh plan`** | Review an application upgrade against the installer-tested baseline, `--latest-stable`, or an explicit `--version`; save a protected plan. |
| **`maintenance.sh upgrade PLAN`** | Apply the reviewed plan with stale-state guards, rollout verification and authentication checks. |
| **`maintenance.sh release check`** | Discover published installer releases, including release candidates, with changelogs and alignment hints. |
| **`maintenance.sh release switch`** | Select a published installer tag or use `--release TAG`; switch only a clean checkout, without changing the running application. |
| **`maintenance.sh backup create`** | Online best-effort or offline cold capture through existing Velero, with per-backup retention and optional operator notes. |
| **`maintenance.sh backup list` / `delete`** | Aligned recovery-point listings and guarded deletion of explicitly selected backups. |
| **`maintenance.sh restore`** | Clean replacement on fresh storage, with archive and captured-content verification rather than merging with existing data. |
| **`maintenance.sh show-passwords` / `rotate-passwords`** | Explain hash-only native credentials or OIDC setup; rotate native passwords by private prompt, generation or environment input within supported runtime limits. |

**Two distinct lifecycles:** `release check` and `release switch` manage this
installer's source checkout. `plan` and `upgrade` manage the deployed Hermes image
and reviewed settings. Neither release discovery nor source switching upgrades an
application automatically.

**Scope:** starter delivery is first-install-only; existing installations are not
reseeded. Ansible and SSH are optional and explicit selections win. Online backups
are not application-consistent snapshots; restore is destructive and confirmed.
Velero, TLS and identity providers remain operator-managed. See the [command manuals](#scripts)
and [MS4 acceptance scope](steering/MS4_QA.md), including the remaining live qualification limits.

## Prerequisites

- **Kubernetes**, with k3s as the reference test platform.
- **Linux, Python 3.10+ and kubectl**, configured in your user context. Optionally run kubectl on an SSH target instead. Run the scripts without sudo.
- An existing **Ingress controller with a valid certificate** and DNS for the Webapp hostname. The installer creates only the route; TLS remains your responsibility.
- **Velero backup**, configured by you to protect the deployment and its persistent data. The installer does not install or configure Velero.
- **Automatic storage provisioning** through a working Kubernetes StorageClass.
- For SSO: an existing **OIDC provider**, such as Authelia, with the Webapp client and access policy registered. See [Group-restricted login with Authelia (FreeIPA or AD)](docs/starting_point_helper_authelia_oicd.md).

Missing local tools are reported with installation commands for you to run. The scripts never install local packages automatically. Username/password means the Webapp's native login form, not HTTP Basic Auth. This mode is intended for trusted LAN/VPN environments.

## Starter roles (MS4)

Start with Stock Hermes or choose Systems Architect or Systems Administrator for a new installation. Specialist profiles suggest tools; your saved choices win. See the [configure manual and example menu](docs/CMD_CONFIGURE.md) and the [Ansible add-on manual](docs/MANUAL_ANSIBLE.md). Existing installations are not reseeded. See [QA scope and limitations](steering/MS4_QA.md).

## Scripts

The command manuals below describe the operator workflow. For individual features, see [Ansible](docs/MANUAL_ANSIBLE.md), [SSH](docs/MANUAL_SSH.md), and [skills](docs/MANUAL_SKILLS.md). For setup with an external identity provider, see the [Authelia starting point](docs/starting_point_helper_authelia_oicd.md).

Acceptance evidence lives under `steering/`: [maintenance QA](steering/MAINTENANCE_QA.md), [MS4 installer QA](steering/MS4_QA.md), and [starter skill acceptance](steering/MS4_SKILL_ACCEPTANCE.md). The [pre-v0.3.0 deployment guide](archive/bevore_v0.3.0_deployment.md) is archived, not a current install procedure.

| Script | Purpose |
| --- | --- |
| [`configure.sh`](docs/CMD_CONFIGURE.md) | Collect the cluster context, namespace, Ingress route, authentication settings, and storage selection. Save the settings in a protected, Git-ignored directory inside the checkout without changing the cluster. |
| [`install.sh`](docs/CMD_INSTALL.md) | Validate and apply the saved configuration, deploy Hermes with persistent storage, create the Ingress route, and check readiness. |
| [`doctor.sh`](docs/CMD_DOCTOR.md) | Diagnose configuration, deployment, storage, routing, and authentication-gate problems without changing the installation. |
| [`maintenance.sh`](docs/CMD_MAINTENANCE.md) | Inspect, restart, plan reviewed changes, integrate backup/clean restore with existing Velero, and handle native credentials within documented limits. |

## Usage

Run the scripts from the repository directory.

### 1. Configure

```bash
./configure.sh
```

![The configure.sh setup menu with Review and save selected. Green marks editable settings, orange flags settings to review, and red marks locked fields.](docs/images/configure-sh.png)

*Example: the namespace is absent, but the saved configuration still locks the context and namespace.*

Every run opens the walkthrough; Enter keeps suggested values, then an explicit
save confirmation is required. Choose `username-password` or `oidc` and bounded
Ingress proxy IPs/CIDRs for Secure cookies. Settings are retained in
`.state/instance.json` (private, Git-ignored); passwords are supplied separately by install.

For automation use `./configure.sh --non-interactive --from FILE`. Both modes resolve
supported ENV over partial JSON over saved settings over safe defaults; missing
required target/auth facts fail without saving. **Noninteractive configuration is offline.**
In the Context section, choose where kubectl runs: local or a remote SSH target.
Enter uses local execution unless an explicit remote target is already configured.
It then offers bounded read-only context/class/Pod-CIDR discovery and checks the named namespace
and, if owned, gateway Deployment. [Field colors and next steps](docs/CMD_CONFIGURE.md#colors-and-next-steps)
distinguish a missing namespace from a running installation or an inconclusive lookup. Suggestions never deploy anything.
See [input fields and precedence](docs/CMD_CONFIGURE.md#configure-inputs-and-desired-state).
Saving edits does not deploy them. Normal install reviews supported auth, public-URL,
proxy and optional-feature changes; unsupported/destructive drift still stops.

### Trusted proxy network

Fresh interactive configuration can offer a **single uniquely discovered node Pod CIDR**
for confirmation. This is a suggestion, not proof of the actual Ingress peer network.
There is no hardcoded k3s fallback: failed, empty or ambiguous discovery leaves the
field unset for manual input (Enter retains loopback-only trust). Verify any suggestion
before accepting with Enter and saving. ENV, JSON and saved values (including narrower
IPs/CIDRs) take precedence; existing files with no proxy field retain loopback-only trust.
Noninteractive configuration never discovers a Pod CIDR: supply an explicit value to
trust an Ingress network.

On the intended cluster/context, discover assigned node Pod CIDRs read-only:

```bash
kubectl get nodes -o custom-columns=NAME:.metadata.name,PODCIDRS:.spec.podCIDRs
# Optional: compare Traefik's Pod IP and whether it uses host networking.
kubectl -n kube-system get pods -l app.kubernetes.io/name=traefik -o custom-columns=NAME:.metadata.name,PODIP:.status.podIP,HOSTNETWORK:.spec.hostNetwork
```

Run these on your SSH kubectl target if configured. Check the actual source network
seen by Hermes: host networking or SNAT can make it differ from the Pod CIDR.
Trusting a single-node `/24` also trusts **other pods in that range** to supply
forwarded headers; this is a deliberate trust choice for an operator-controlled
cluster, not a universal safe default. For multiple nodes, enter only the reviewed
ranges comma-separated. Do not substitute all private ranges or wildcard trust;
use narrower peers if other workloads are untrusted (NetworkPolicy can add isolation).

To explicitly save the verified range for an existing instance without changing
other settings (then review separately with `./install.sh`):

```bash
HERMES_SETUP_TRUSTED_PROXIES=10.42.0.0/24 ./configure.sh --non-interactive
```

### 2. Install

```bash
./install.sh
```

Review and confirm the target. First native installation asks for a password privately. The installer creates a dedicated namespace, a single `home` PVC at `/opt/data` with an ordinary `/opt/data/workspace` directory, managed policy, Deployment, Service and Ingress; native mode also creates an immutable authentication Secret. The terminal working directory remains `/opt/data/workspace`; no symlink or `/workspace` mount is used. TLS remains operator-owned. Open the Webapp and sign in; provider setup belongs to its onboarding.

### 3. Check

```bash
./doctor.sh
```

Review the grouped OK/WARN/FAIL/SKIP results and summary counts. Failed or blocked
mandatory checks return nonzero; independent checks continue. Diagnostics use saved
settings and read-only bounded probes, including optional tooling as runtime UID
10000. Pending model-provider onboarding is informational. Complete login and SSO
checks in your browser. Effective agent PATH/aliases are explicitly unverified
without running user startup scripts. See [Doctor checks and limits](docs/CMD_DOCTOR.md).

With token access off, repeating an unchanged installation verifies owned resources without restarting the gateway.
With token access on, use `./maintenance.sh status` and `./doctor.sh`, not `./install.sh`.
Foreign resources and unexpected drift are rejected; there is no automatic upgrade, reset or uninstall.

**Adding a mobile client?** After the primary login works, follow the [opt-in procedure](docs/CMD_MAINTENANCE.md#adding-the-setting-to-an-older-installation).
If the token is already active, run `bash maintenance.sh session-token show` in a private, unrecorded terminal.
Check the context, namespace and URL before typing `yes`. You do not need to rotate a working token to see it again.

Optional [Ansible bootstrap](docs/MANUAL_ANSIBLE.md) is disabled by default. It uses a separate
pinned addon environment on the home PVC, create-missing-only Ansible workspace
templates, and the `tbo-ansible` skill for the default instance.
Enable it through `configure.sh`; normal `install.sh` detects supported feature
changes, displays the scoped diff and requests confirmation (one gateway restart).
Optional [outgoing SSH keys](docs/MANUAL_SSH.md) are separate, disabled by default and
create-only on the persistent runtime home; existing identities are never replaced.

**[Skill write approval](docs/MANUAL_SKILLS.md) defaults to true** in MS1; configure can explicitly disable it. The native skill_manage tool stages writes for review; generic file/terminal writes are outside that upstream gate.

The verified single-PVC cold restore preserved addon binaries, workspace data
and identities; it is not permission to erase any existing installation. See
[maintenance validation](docs/CMD_MAINTENANCE.md#validation-and-remaining-acceptance).

See [install manual](docs/CMD_INSTALL.md) for OIDC prerequisites, reconciliation and verification; [PROJECT_DESCRIPTION.md](steering/PROJECT_DESCRIPTION.md) defines the milestones.

## License

Released under the [MIT License](LICENSE). Adapted material keeps its own notices;
see [third-party notices](docs/THIRD_PARTY_NOTICES.md).
