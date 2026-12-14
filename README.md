# kube.hermes_setup_v1

A lightweight Kubernetes installer for the official Hermes Agent 1.x image and its integrated Webapp, with persistent storage, an Ingress route, and a choice of native username/password login or external OIDC SSO.

**Lab use only. Never use this proof-of-concept installer in production.** Upgrading a customized installation requires familiarity with Kubernetes, Hermes and the recovery procedure.

**[v0.4.0-rc.1 — MS4 prerelease](CHANGELOG.md#v040-rc1--ms4-prerelease)** adds first-install starters, a section-based configuration menu and per-backup retention and notes. Try the candidate from a separate checkout:

```sh
git clone --branch v0.4.0-rc.1 --depth 1 https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1.git
cd kube.hermes_setup_v1
./configure.sh
```

Saving configuration does not deploy. The [MS4 QA report](docs/MS4_QA.md) distinguishes local recovery tests from the persistent install, live upgrade and Velero restore checks still required for stable promotion. For the previous stable release, see [v0.3.6](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/tag/v0.3.6).

## Prerequisites

- **Kubernetes**, with k3s as the reference test platform.
- **Linux, Python 3.10+ and kubectl**, configured in your user context. Optionally run kubectl on an SSH target instead. Run the scripts without sudo.
- An existing **Ingress controller with a valid certificate** and DNS for the Webapp hostname. The installer creates only the route; TLS remains your responsibility.
- **Velero backup**, configured by you to protect the deployment and its persistent data. The installer does not install or configure Velero.
- **Automatic storage provisioning** through a working Kubernetes StorageClass.
- For SSO: an existing **OIDC provider**, such as Authelia, with the Webapp client and access policy registered. See [Group-restricted login with Authelia (FreeIPA or AD)](docs/authelia_oicd.md).

Missing local tools are reported with installation commands for you to run. The scripts never install local packages automatically. Username/password means the Webapp's native login form, not HTTP Basic Auth. This mode is intended for trusted LAN/VPN environments.

## Starter roles (MS4 test candidate)

With an interactive terminal, `configure.sh` keeps the overview, section editors and review inside one screen. Authentication and on/off choices use the same Up/Down + Enter list as the section menu. Free-text fields keep the cursor on the `>` input row. The overview shows one selectable row per field: choose a section for its walkthrough or select a field to edit it directly. Interactive confirmation uses **Not yet — I’ll register it before installing / Yes — continue with SSO setup** for OIDC and **Return to editing / Save configuration** for local saving. Neither is pre-approved. Each section shows its current values; `*` marks required fields and `<missing>` marks unset values. Context distinguishes where kubectl runs from which Kubernetes context it uses. Invalid or incomplete settings refuse save and return to the menu. Choose a section to edit it, use Esc or `:back` at a field prompt to discard that section, or revisit earlier sections before **Review and save**. The first menu choice on a fresh setup is Starter. After saving, the wizard prints the effective non-secret operator fields read back from disk. Plain terminals retain the sequential walkthrough; unattended configuration uses the same validation without any menu. The [JSON catalog](examples/profiles/bootstrap-profiles.json) supplies the labels, selected skills, workspace files (relative to `examples/workspace/`), and suggested tool defaults. For example, Architect selects `AGENTS.md`; `workspace/ansible/` and `tbo-ansible` are delivered only if the final saved Ansible switch is enabled, even with Stock. Do not list Ansible-owned paths in a profile. Use Up/Down and Enter on a capable terminal, or a number/name at the plain prompt. Choose stock Hermes (the default), Systems Architect, or Systems Administrator. The choice seeds a `SOUL.md`, selected `tbo-` skills and a workspace note for specialized roles before first startup. In a fresh interactive setup, Architect and Administrator preselect Ansible and SSH key generation unless the answer file or environment already specifies a value. Enter accepts each displayed value; type `disabled` to opt out. Stock and noninteractive installs default to disabled. The role itself does not seed memory, install dependencies or authorize remote access. The Ansible option alone owns `tbo-ansible`.

To inspect the candidate wizard on a machine that already has an installation **without changing the existing saved settings**, run `./configure.sh --config /path/to/a/new-config.json` with an unused path; decline the final save if only exploring. Do not run `install.sh` against the existing namespace with that new identity. Running configure with the original saved configuration intentionally preserves its starter selection and does not offer a retrofit. Existing agents, reruns, upgrades and restores do not reconcile starter files; request later alignment in an agent session. See [QA scope and limitations](docs/MS4_QA.md).

## Scripts

| Script | Purpose |
| --- | --- |
| `configure.sh` | Collect the cluster context, namespace, Ingress route, authentication settings, and storage selection. Save the settings in a protected, Git-ignored directory inside the checkout without changing the cluster. |
| `install.sh` | Validate and apply the saved configuration, deploy Hermes with persistent storage, create the Ingress route, and check readiness. |
| `doctor.sh` | Diagnose configuration, deployment, storage, routing, and authentication-gate problems without changing the installation. |
| `maintenance.sh` | Inspect, restart, plan reviewed changes, integrate backup/clean restore with existing Velero, and handle native credentials within documented limits. |

## Usage

Run the scripts from the repository directory.

### 1. Configure

```bash
./configure.sh
```

Every run opens the walkthrough; Enter keeps suggested values, then an explicit
save confirmation is required. Choose `username-password` or `oidc` and bounded
Ingress proxy IPs/CIDRs for Secure cookies. Settings are retained in
`.state/instance.json` (private, Git-ignored); passwords are supplied separately by install.

For automation use `./configure.sh --non-interactive --from FILE`. Both modes resolve
supported ENV over partial JSON over saved settings over safe defaults; missing
required target/auth facts fail without saving. **Noninteractive configuration is offline.**
The interactive walkthrough first asks `Where should kubectl run (local/user@host) ? [local]:`.
Enter uses local execution unless an explicit remote target is already configured.
It then offers bounded read-only context/class/Pod-CIDR discovery through that transport;
cluster reads always use your confirmed context. Suggestions never deploy anything.
See [input fields and precedence](OPERATIONS.md#configure-inputs-and-desired-state).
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
without running user startup scripts. See [Doctor checks and limits](docs/DOCTOR.md).

Repeat installation verifies existing owned resources without changing passwords, provider settings, user data or Pods. Foreign resources and drift are rejected; there is no automatic upgrade, reset or uninstall.

Optional [Ansible bootstrap](docs/ANSIBLE.md) is disabled by default. It uses a separate
pinned addon environment on the home PVC, create-missing-only Ansible workspace
templates, and the `tbo-ansible` skill for the default instance.
Enable it through `configure.sh`; normal `install.sh` detects supported feature
changes, displays the scoped diff and requests confirmation (one gateway restart).
Optional [outgoing SSH keys](docs/SSH.md) are separate, disabled by default and
create-only on the persistent runtime home; existing identities are never replaced.

**[Skill write approval](docs/SKILLS.md) defaults to true** in MS1; configure can explicitly disable it. The native skill_manage tool stages writes for review; generic file/terminal writes are outside that upstream gate.

The verified single-PVC cold restore preserved addon binaries, workspace data
and identities; it is not permission to erase any existing installation. See
[maintenance validation](docs/MAINTENANCE.md#validation-and-remaining-acceptance).

See [OPERATIONS.md](OPERATIONS.md) for options, OIDC prerequisites and validation commands; [PROJECT_DESCRIPTION.md](PROJECT_DESCRIPTION.md) defines the milestones.
