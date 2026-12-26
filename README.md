# kube.hermes_setup_v1

A lightweight Kubernetes installer for the official Hermes Agent 1.x image and its integrated Webapp, with persistent storage, an Ingress route, and a choice of native username/password login or external OIDC SSO.

[Latest release](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/latest) · [Prerequisites](#prerequisites) · [Skill catalog](#starter-skills) · [Maintenance](#health-checks-maintenance-and-recovery) · [Command manuals](#scripts)

## Quick start

For a **new installation**, check the [prerequisites](#prerequisites) first. Run the scripts as your normal user. The example requires the published `v0.8.0` tag. Until publication, use the quick start from the [latest published release](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/latest).

```sh
git clone --branch v0.8.0 --depth 1 https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1.git
cd kube.hermes_setup_v1
./configure.sh
./maintenance.sh skill manage  # Optional: customize the starter before installing
```

Saving the configuration and initial skill selection does not deploy anything. Leave session tokens off for the first install, even if you reuse a saved configuration. Review the context and namespace before deploying:

```sh
./install.sh
./doctor.sh
```

For an **existing installation**, use its original checkout and saved configuration. Start with `./maintenance.sh status`. To change skills without reinstalling, [plan and apply changes](#starter-skills).

**Session tokens bypass password, SSO and MFA checks.** Keep them off on public endpoints. Use them only on a trusted LAN or behind a VPN. Restoring a compatible backup leaves session-token access off, even if it was enabled at capture. Verify primary login before issuing a fresh token. See [private session tokens](docs/CMD_MAINTENANCE.md#private-session-tokens).

![Hermes Webapp desktop with chat navigation on the left, an active conversation in the center, and a terminal running an Ansible localhost check on the right.](docs/images/hermes-webapp-desktop.png)

## Features

### Configuration and agent environment

| Feature | What it provides |
| --- | --- |
| **Interactive instance configuration** | Guided `configure.sh` setup with field editing, validation and review; JSON and environment inputs for unattended configuration. |
| **Built-in starter profiles** | Stock Hermes, Systems Architect or Systems Administrator, selected for a fresh installation. |
| **[Built-in skill seeding](#starter-skills)** | Deliver selected starter skills once; preserve later operator edits, memory and intentionally deleted skills. |
| **Optional Ansible development environment** | A dedicated pinned Python/Ansible environment, prepared workspace, templates and `tbo-ansible` guidance for agents; separate from Hermes' own Python environment. |
| **[Local Chromium](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/Dockerfile)** | The v1.0.2 reference image includes Chromium. Fresh installs resolve a stable Hermes 1.x image; verify browser availability in the selected image, not the starter profile. |
| **Native login or OIDC SSO** | Native username/password authentication or integration with an existing identity provider; TLS and provider configuration remain operator-owned. |
| **Persistent agent data and workspace** | One home PVC contains configuration, skills, agent data and the ordinary workspace directory. |
| **Optional outgoing SSH identity** | Create-only persistent SSH keys; existing identities are preserved. |
| **Local or SSH-based management** | Run kubectl locally or on a selected SSH administration host, without installer-side sudo. |

### Starter skills

Choose a [starter profile](examples/profiles/bootstrap-profiles.json) in `./configure.sh`. Stock Hermes starts without specialist skills. Architect and Administrator include the shared skills below plus their own group. Both suggest Ansible and SSH; you can disable either independently.

**Coming from v0.6.x?** Fresh specialist profiles now use Jourfix for skill and memory reviews and the native `pdf` skill for rendering reports. Existing profiles are not migrated. See [saved selections and size limits](docs/MANUAL_SKILLS.md#first-install-selections) before reusing a selection or choosing the full catalog.

The [Architect](examples/profiles/universal-system-architect/SOUL.md) and [Administrator](examples/profiles/universal-system-administrator/SOUL.md) profiles ask Hermes to lead with results, compare versions in tables, and link fixes to upstream issues or pull requests. These defaults apply to new installations only; existing `SOUL.md` files stay untouched.

| Goal | What to do |
| --- | --- |
| Customize a new installation | After configuration, run `./maintenance.sh skill manage`. For example, start with Administrator and add two [optional skills](#optional-skills). Save with **S**, then **Y**. `./install.sh` delivers the selection once. |
| Compare a running gateway | Run `./maintenance.sh skill manage` for the [default-profile inventory](docs/CMD_MAINTENANCE.md#live-inventory). Use **F** to filter, **O** to sort, **Enter** for details and **Space** for available actions. **S** then **Y** saves a local plan without applying it. |
| Apply a saved plan | Check your Velero backup, then run `./maintenance.sh skill apply`. Review the target and actions before confirming. Replacing or removing a directory can discard local edits. There is no automatic backup, rollback or restart. |

[Tutorial: edit a skill and protect your changes](docs/MANUAL_SKILLS.md#tutorial-edit-a-skill-and-protect-your-changes) · [Skill Manager screenshot](docs/images/skill-manage.png) · [Status meanings and interrupted operations](docs/CMD_MAINTENANCE.md#tbo-skill-manager) · [Delivery and updates](docs/MANUAL_SKILLS.md#delivery-and-updates)

#### Both specialist starters

- [`tbo-workspace-manager`](examples/skills/tbo-workspace-manager/SKILL.md) — Keep task files together and remove only verified temporary output.
- [`tbo-workspace-git`](examples/skills/tbo-workspace-git/SKILL.md) — Protect local Git work, preview commits, update shared checkouts and verify both sides of a skill mirror.
- [`tbo-ansible-role-template`](examples/skills/tbo-ansible-role-template/SKILL.md) — Develop and test roles from the canonical Tuxbull template.
- [`tbo-hetzner-ansible-lab`](examples/skills/tbo-hetzner-ansible-lab/SKILL.md) — Plan temporary cloud labs, verify which role was tested and check for billable resources after cleanup.
- [`tbo-document-publishing`](examples/skills/tbo-document-publishing/SKILL.md) — Prepare Markdown reports for the native `pdf` skill and verify the result.
- [`tbo-jourfix`](examples/skills/tbo-jourfix/SKILL.md) — Check proposals against full session histories and present separate decisions together for an agreed review scope.
- [`tbo-linux-package-verification`](examples/skills/tbo-linux-package-verification/SKILL.md) — Verify package availability and provenance.
- [`tbo-security-standards-verification`](examples/skills/tbo-security-standards-verification/SKILL.md) — Check security requirements against evidence.

#### Architect only

- [`tbo-architecture-decision`](examples/skills/tbo-architecture-decision/SKILL.md) — Compare designs and record decisions.
- [`tbo-cross-component-configuration`](examples/skills/tbo-cross-component-configuration/SKILL.md) — Align settings across services.

#### Administrator only

- [`tbo-linux-triage`](examples/skills/tbo-linux-triage/SKILL.md) — Investigate outages, latency, SSH failures, mail delivery and SSO sessions before changing a host.
- [`tbo-linux-change-safety`](examples/skills/tbo-linux-change-safety/SKILL.md) — Define a Linux change for approval, control rollout and verify service from the user’s perspective.
- [`tbo-backup-recovery-verification`](examples/skills/tbo-backup-recovery-verification/SKILL.md) — Check which data can be recovered and verify authorized restores with application-level tests.

#### Ansible option

- [`tbo-ansible`](examples/skills/tbo-ansible/SKILL.md) — Resolve inventory targets, diagnose dependencies and test reversible playbooks.

<a id="optional-skills-manual-installation"></a>

### Optional skills

These skills are opt-in. Use the Skill Manager for the default profile or follow the [manual instructions](post-setup/skills/README.md#install-a-catalog-skill) for a named profile.

- [`tbo-ansible-galaxy-publishing`](post-setup/skills/optional/tbo-ansible-galaxy-publishing/SKILL.md) — Verify the release source, track the Galaxy import and test the version users actually download.
- [`tbo-installer-testing`](post-setup/skills/optional/tbo-installer-testing/SKILL.md) — Test fresh installs, upgrades and recovery. Check what users receive and what must stay unchanged.
- [`tbo-tmux-team-shell`](post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md) — Log in privately, then share a terminal. Let Hermes investigate or teach over interactive SSH, get advice while you work, or review each command before you run it. [Four modes and printable guides](docs/MANUAL_TEAM_SHELL.md) · [Watch a read-only Persona Manager inspection](docs/MANUAL_TEAM_SHELL.md#teaching-lab-inspect-a-snapshot-in-persona-manager).
- [`tbo-git-publication-safety`](post-setup/skills/optional/tbo-git-publication-safety/SKILL.md) — Verify what leaves Git, confirm pushes, PRs and merges, and check release assets.
- [`tbo-security-report-verification`](post-setup/skills/optional/tbo-security-report-verification/SKILL.md) — Check security report totals, spot missing data sources and distinguish reported actions from verified outcomes.
- [`tbo-documentation-workflow`](post-setup/skills/optional/tbo-documentation-workflow/SKILL.md) — Write and review technical guides so readers can check prerequisites, follow the steps and verify the result.
- [`tbo-skill-upstream-reviewer`](post-setup/skills/optional/tbo-skill-upstream-reviewer/SKILL.md) — Decide which local improvements to share and prepare a sanitized skill diff for review.

[Contributing skills](docs/SKILL_CONTRIBUTING.md) · [Skill selection tests](steering/SKILLS_QA.md)

### Optional model provider (manual setup)

[Use a Claude subscription with Hermes](post-setup/CLAUDE_SUBSCRIPTION_PLAN.md) — Install the experimental Claude Code provider after deployment, sign in and verify access from a Webapp chat. The installer does not change your model.

### Health checks, maintenance and recovery

| Command | What it provides |
| --- | --- |
| **`doctor.sh`** | Configuration-aware health checks for deployment, storage, routing, authentication and optional tooling, with OK/WARN/FAIL/SKIP results. |
| **`maintenance.sh status`** | Readiness, running image, home PVC and managed running-versus-saved settings. |
| **`maintenance.sh skill manage` / `skill apply`** | [Choose initial skills or plan and confirm live changes](#starter-skills). |
| **`maintenance.sh persona manage`** | [Export, inspect, compare or transfer a persona](docs/CMD_MAINTENANCE.md#persona-manager). Private plaintext snapshots are not Velero backups. |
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

**Recovery:** Online backups are best effort, not application-consistent snapshots. Restore replaces data and requires confirmation. For native login, use a private terminal: restore generates a new password and signing key and shows the password once. OIDC stays provider-managed. See [login recovery](docs/CMD_MAINTENANCE.md#clean-restore). Before upgrading a customized installation, verify that you have a recoverable backup and review the [recovery limits](docs/CMD_MAINTENANCE.md#validation-and-remaining-acceptance).

## Prerequisites

- **Kubernetes**, with k3s as the reference test platform.
- **Linux, Python 3.10+ and kubectl**, configured in your user context. Optionally run kubectl on an SSH target instead. Run the scripts without sudo.
- An existing **Ingress controller with a valid certificate** and DNS for the Webapp hostname. The installer creates only the route; TLS remains your responsibility.
- **Velero backup**, configured by you to protect the deployment and its persistent data. The installer does not install or configure Velero.
- **Automatic storage provisioning** through a working Kubernetes StorageClass.
- For SSO: an existing **OIDC provider** with the Webapp client and access policy registered. See [Group-restricted login with Authelia (FreeIPA or AD)](docs/starting_point_helper_authelia_oicd.md).

All four scripts prefer `python3` if it is Python 3.10+; otherwise they try `python3.14` through `python3.10` in descending order. On Rocky Linux 9 you can keep the system Python 3.9 and use a side-by-side installation, for example `export HERMES_SETUP_PYTHON=/usr/bin/python3.12`. Set this to a single trusted executable, not a command with arguments. An invalid or empty override stops the launcher; `unset HERMES_SETUP_PYTHON` restores automatic selection. `doctor.sh` reports the local interpreter under **Target**.

Missing local tools are reported with installation commands for you to run. The scripts never install local packages automatically. Username/password means the Webapp's native login form, not HTTP Basic Auth. This mode is intended for trusted LAN/VPN environments.

## Scripts

For feature-specific instructions, see [Ansible](docs/MANUAL_ANSIBLE.md), [SSH](docs/MANUAL_SSH.md) and [skills](docs/MANUAL_SKILLS.md).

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

The [setup menu](docs/CMD_CONFIGURE.md#what-the-menu-looks-like) shows the starter and initial skill selection. For an existing gateway, the starter is locked. Use `./maintenance.sh skill manage` for live changes instead.

Press Enter to keep a suggested value. Confirm explicitly to save. Choose `username-password` or `oidc` and bounded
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

For an existing instance, set `VERIFIED_PROXY_CIDR` to the verified range. Check that no other `HERMES_SETUP_*` overrides are set. Save locally, then review the change separately with `./install.sh`:

```bash
HERMES_SETUP_TRUSTED_PROXIES="${VERIFIED_PROXY_CIDR:?Set VERIFIED_PROXY_CIDR first}" ./configure.sh --non-interactive
```

### 2. Install

If you want to [customize the starter](#starter-skills), save your selection before this step.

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

### Optional tools and skill approvals

The [Ansible add-on](docs/MANUAL_ANSIBLE.md) uses a separate environment on the home PVC. Bootstrap creates missing templates and can recreate `tbo-ansible` after removal. [Outgoing SSH keys](docs/MANUAL_SSH.md) are created only when missing. Review supported changes with `./install.sh`; applying a feature change restarts the gateway.

[Skill write approval](docs/MANUAL_SKILLS.md#skill-write-approval) is on by default for the agent’s `skill_manage` tool. It does not intercept generic file or terminal writes. The installer’s `skill apply` command has its own confirmation.

## Verification

See [installation checks](steering/MS4_QA.md), [maintenance and recovery tests](steering/MAINTENANCE_QA.md) and [starter delivery tests](steering/MS4_SKILL_ACCEPTANCE.md) for tested scenarios and limitations.

## License

Released under the [MIT License](LICENSE). Adapted material keeps its own notices;
see [third-party notices](docs/THIRD_PARTY_NOTICES.md).
