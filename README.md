# kube.hermes_setup_v1

A lightweight Kubernetes installer for the official Hermes Agent 1.x image and its integrated Webapp, with persistent storage, an Ingress route, and a choice of native username/password login or external OIDC SSO.

[Latest release](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/latest) · [Prerequisites](#prerequisites) · [Skill catalog](#starter-skills) · [Maintenance](#health-checks-maintenance-and-recovery) · [Command manuals](#scripts)

## Quick start

For a **new installation**, check the [prerequisites](#prerequisites) first. Run the scripts as your normal user. The guides on `main` can describe changes not yet published. If the tag below is unavailable, use the [latest published release](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/latest). This example pins [installer v0.9.3](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/tag/v0.9.3), not the Hermes application image.

```sh
git clone --branch v0.9.3 --depth 1 https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1.git
cd kube.hermes_setup_v1
./configure.sh
./maintenance.sh skill manage --initial  # Optional: edit the first-install selection offline
```

Saving the configuration and initial skill selection does not deploy anything. Leave session tokens off for the first install, even if you reuse a saved configuration. Review the context and namespace before deploying:

```sh
./install.sh
./doctor.sh
```

For an **existing installation**, keep its original checkout and saved configuration. Start with `./maintenance.sh status`. To change skills without reinstalling, [plan and apply changes](#starter-skills). To transfer knowledge and skills without copying the installation, use the [Persona Manager](#portable-personas).

**Session tokens bypass password, SSO and MFA checks.** Keep them off on public endpoints. Use them only on a trusted LAN or behind a VPN. Restoring a compatible backup leaves session-token access off, even if it was enabled at capture. Verify primary login before issuing a fresh token. See [private session tokens](docs/CMD_MAINTENANCE.md#private-session-tokens).

![Hermes Webapp desktop with chat navigation on the left, an active conversation in the center, and a terminal running an Ansible localhost check on the right.](docs/images/hermes-webapp-desktop.png)

*Hermes Webapp v1.0.2 example. The appearance and available tools depend on the deployed image and enabled options.*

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

**Reusing a saved selection?** Check [retired skill names and delivery limits](docs/MANUAL_SKILLS.md#first-install-selections) first. Changing installer versions does not migrate installed skills.

The [Architect](examples/profiles/universal-system-architect/SOUL.md) and [Administrator](examples/profiles/universal-system-administrator/SOUL.md) profiles ask Hermes to lead with results, compare versions in tables, and link fixes to upstream issues or pull requests. These defaults apply to new installations only; existing `SOUL.md` files stay untouched.

| Goal | What to do |
| --- | --- |
| Customize a new installation | Before the first install, use `./maintenance.sh skill manage --initial`. Toggle [optional skills](#optional-skills) with **Space**. **S** then **Y** saves the local selection for one-time delivery by `./install.sh`. |
| Compare a running gateway | Run `./maintenance.sh skill manage` for the [default-profile inventory](docs/CMD_MAINTENANCE.md#live-inventory). Use **F** to filter, **O** to sort, **Enter** for details and **Space** for available actions. **S** then **Y** saves a local plan without applying it. |
| Apply a saved plan | Check your Velero backup, then run `./maintenance.sh skill apply`. Review the target and actions before confirming. Replacing or removing a directory can discard local edits. There is no automatic backup, rollback or restart. |

![Skill Manager in live planning mode with one pending installation, usage dates and Curator lock status](docs/images/skill-manage.png)

*v0.7.2 live planning view rendered with example data. In v0.8.0 the footer separates actions from status. The highlighted `tbo-installer-testing` skill is selected for installation, not yet installed. On narrow terminals each skill spans two rows.*

[Tutorial: edit a skill and protect your changes](docs/MANUAL_SKILLS.md#tutorial-edit-a-skill-and-protect-your-changes) · [Status and interrupted operations](docs/CMD_MAINTENANCE.md#tbo-skill-manager) · [Delivery and updates](docs/MANUAL_SKILLS.md#delivery-and-updates)

#### Both specialist starters

- [`tbo-workspace-manager`](examples/skills/tbo-workspace-manager/SKILL.md) — Keep task files together and remove only verified temporary output.
- [`tbo-workspace-git`](examples/skills/tbo-workspace-git/SKILL.md) — Protect local Git work, preview commits, update shared checkouts and verify both sides of a skill mirror.
- [`tbo-ansible-role-template`](examples/skills/tbo-ansible-role-template/SKILL.md) — Develop and test roles from the canonical Tuxbull template.
- [`tbo-hetzner-ansible-lab`](examples/skills/tbo-hetzner-ansible-lab/SKILL.md) — Plan temporary cloud labs, verify which role was tested and check for billable resources after cleanup.
- [`tbo-document-publishing`](examples/skills/tbo-document-publishing/SKILL.md) — Prepare Markdown reports for the native `pdf` skill and verify the result.
- [`tbo-jourfix`](examples/skills/tbo-jourfix/SKILL.md) — Review proposals against session histories, separate decisions from native execution and verify the resulting changes.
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

- [`tbo-ansible-galaxy-publishing`](post-setup/skills/optional/tbo-ansible-galaxy-publishing/SKILL.md) — Verify publisher authority, Galaxy namespace mappings and the role version users actually download.
- [`tbo-installer-testing`](post-setup/skills/optional/tbo-installer-testing/SKILL.md) — Test fresh installs, upgrades and recovery. Check what users receive and what must stay unchanged.
- [`tbo-tmux-team-shell`](post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md) — Log in privately, then share a terminal. Let Hermes investigate or teach over interactive SSH, get advice while you work, or review each command before you run it. [Four modes and printable guides](docs/MANUAL_TEAM_SHELL.md).
- [`tbo-git-publication-safety`](post-setup/skills/optional/tbo-git-publication-safety/SKILL.md) — Verify what leaves Git, confirm pushes, PRs and merges, and check release assets.
- [`tbo-security-report-verification`](post-setup/skills/optional/tbo-security-report-verification/SKILL.md) — Check security report totals, spot missing data sources and distinguish reported actions from verified outcomes.
- [`tbo-documentation-workflow`](post-setup/skills/optional/tbo-documentation-workflow/SKILL.md) — Write and review technical guides so readers can check prerequisites, follow the steps and verify the result.
- [`tbo-skill-upstream-reviewer`](post-setup/skills/optional/tbo-skill-upstream-reviewer/SKILL.md) — Decide which local improvements to share and prepare a sanitized skill diff for review.

[Contributing skills](docs/SKILL_CONTRIBUTING.md) · [Skill selection tests](steering/SKILLS_QA.md)

### Optional model provider (manual setup)

[Use a Claude subscription with Hermes](post-setup/CLAUDE_SUBSCRIPTION_PLAN.md) — Install the experimental Claude Code provider after deployment, sign in and verify access from a Webapp chat. The installer does not change your model.

### Portable personas

Run `./maintenance.sh persona manage` to export the default profile, inspect a snapshot or compare it with another snapshot or the running agent. For a transfer, open the manager in the **destination** checkout. Migration and Clone leave the destination's technical identity in place; Clone skips `memories/USER.md` by default.

[Snapshot walkthrough](docs/MANUAL_PERSONA_MANAGER.md) · [Verification matrix](steering/PERSONA_QA.md)

Snapshots are **unencrypted** and are not whole-installation backups. Review omitted files and blocked entries before scheduling downtime. See [Persona Manager: storage, import and recovery](docs/CMD_MAINTENANCE.md#persona-manager).

### Health checks, maintenance and recovery

| Goal | Start here |
| --- | --- |
| Inspect the running installation | `./maintenance.sh status` for state; `./doctor.sh` for [health checks](docs/CMD_DOCTOR.md). |
| Update installer scripts only | `./maintenance.sh release check`, then `./maintenance.sh release switch` in a clean checkout. This does not upgrade Hermes. |
| Change the deployed Hermes image | Review [plan and upgrade](docs/CMD_MAINTENANCE.md#inspection-and-application-lifecycle) and verify recovery coverage first. |
| Manage access | [Private session tokens](docs/CMD_MAINTENANCE.md#private-session-tokens) and [native credentials](docs/CMD_MAINTENANCE.md#credentials) have separate lifecycles. |
| Protect or replace a deployment | [Velero backup and restore](docs/CMD_MAINTENANCE.md#velero-integration). |

See the [command reference](docs/CMD_MAINTENANCE.md#commands) for all subcommands and their confirmation requirements.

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

Run the scripts from the repository directory. The [quick start](#quick-start) gives the command sequence; these checks explain what to verify at each step.

### 1. Configure

In the [setup menu](docs/CMD_CONFIGURE.md#what-the-menu-looks-like), verify the execution host, context, namespace, storage and authentication mode. Check [proxy trust](#trusted-proxy-network) before saving. Keep `.state/instance.json` private. Saving changes only the desired configuration, not the cluster.

For unattended setup use `./configure.sh --non-interactive --from FILE`. This is offline; see [input precedence and required settings](docs/CMD_CONFIGURE.md#configure-inputs-and-desired-state).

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

Save any [starter selection](#starter-skills) before confirming the target in `./install.sh`. The first native installation prompts privately for a password. The installer creates one `home` PVC at `/opt/data`; `/opt/data/workspace` is a directory on that volume. For existing instances, check [supported changes and recovery limits](docs/CMD_INSTALL.md) before applying settings.

### 3. Check

Check `./doctor.sh` for failed or blocked mandatory probes. [Doctor](docs/CMD_DOCTOR.md) cannot confirm a full user session. Complete login, SSO and any model-provider onboarding in the browser.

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

See [Skill and Persona Manager verification](steering/MS7_QA.md#recorded-evidence), [maintenance and recovery tests](steering/MAINTENANCE_QA.md), [installation checks](steering/MS4_QA.md) and [starter delivery tests](steering/MS4_SKILL_ACCEPTANCE.md) for tested scenarios and limitations.

## License

Released under the [MIT License](LICENSE). Adapted material keeps its own notices;
see [third-party notices](docs/THIRD_PARTY_NOTICES.md).
