# configure.sh — choose and save installation settings

**Never enable session tokens on an Internet-facing Webapp. Use a trusted LAN or require a VPN.**
A single bearer string grants access without SSO or MFA, even if OIDC is your primary login.
This setting does not install a firewall, check your VPN or redact proxy logs. Keep HTTPS enabled.
Install the base first. For older setups no migration is required: missing means off.
See [private session tokens](CMD_MAINTENANCE.md#private-session-tokens) before opting in.

Run from the checkout as the installation operator. Configure writes local settings, not Kubernetes resources. Interactive discovery may read the selected cluster; unattended mode does not contact it.

```sh
./configure.sh --help
./configure.sh                         # Create or review .state/instance.json
```

To explore without touching an existing configuration, use a **new private directory**. Do not install a second identity over an existing namespace.

```sh
qa_dir=$(mktemp -d)
./configure.sh --config "$qa_dir/instance.json"
```

## What the menu looks like

Illustrative existing OIDC installation, with example values. The **Starter** section stays visible. Counts describe the initial selection, not live files or the separate Ansible add-on. On a short terminal the list scrolls.

```text
Existing gateway | Setup menu
* required | ready: editable | review: check | locked: fixed | ?: unknown
1. Starter
   [locked] Profile: Systems Administrator | 14 selected (+2/-0)
2. Context
   [locked] Execution: local
   [locked] *Context: default
3. Kubernetes
   [locked] *Namespace: example-lab
   [locked] *Storage: local-path
   [locked] *Ingress: traefik
4. Application
   [review] *URL: https://agent.example.org
   [locked] *Capacity: 10Gi
   [review] Trusted proxies: loopback only
5. Options
   [review] Ansible: enabled
   [review] SSH keys: enabled
   [ready] Skill approval: True
6. Authentication / SSO
   [review] *Mode: oidc
   [review] *Issuer: https://login.example.org
   [review] *Client: example-agent
   [review] Registration: acknowledged
   [ready] Session token (LAN/VPN only): False
7. Review and save
8. Cancel

Up/Down or number; Enter selects; Esc returns from a submenu. At the top level, Q quits.
```

For example, press **6**, move down to **Client**, then press **Enter** to edit just that field. Use arrows for fixed choices and the `>` row for text. Esc backs out of the current edit. Switching to native login replaces the OIDC fields with **Username**. Acknowledging a client registration does not register it or test the login.

On first setup, **Stock** adds no role files. **Architect** and **Administrator** suggest Ansible and SSH; either can be disabled. An explicit answer-file or environment setting takes precedence over that suggestion. See the [profile catalog](../examples/profiles/bootstrap-profiles.json) and [Ansible add-on](MANUAL_ANSIBLE.md).

Choose **Review and save → Save configuration** and press **S** to validate and write the file. Enter alone does not save. The wizard prints the saved non-secret settings. Incomplete or inconsistent settings are not saved. Installation is a separate command.

## Colors and next steps

The full-screen menu describes **how to apply a setting**, not whether a value is secure or a change is approved.
`NO_COLOR=1 ./configure.sh` keeps the labels without color. Plain line mode also prints next steps on exit.

| Label | Meaning |
|---|---|
| Green `[ready]` | Available on a fresh install or through a supported update. A restart may still be necessary. |
| Orange `[review]` (yellow on basic terminals) | Check prerequisites or one-way effects. Disabling bootstrap does not uninstall Ansible or revoke SSH keys. Check DNS, TLS and provider registration before login or route changes. |
| Red `[locked]` | Not a normal in-place change. Use a separate configuration/target or a reviewed migration. This label is advisory; it does not change validation. |
| `[?]` | Target not selected or state unverified. Do not infer a fresh install from an error. |

After saving, even if the file did not change, follow **Next steps** for the selected target:

- **Namespace absent:** The saved target stays fixed. The full-screen Starter menu can change
  the profile only after verifying namespace absence again at save time. With an existing
  selection, choose new defaults, keep the selected skills or cancel. Existing tool settings stay unchanged.
  A fresh configuration or confirmed missing namespace cannot be saved with session tokens enabled.
  Offline edits to existing settings do not check the cluster. `install.sh` still refuses enabled tokens.
  Deleting a namespace does not recover its data. Stop if you need a restore. Otherwise run `./install.sh`,
  then `./doctor.sh`. If tokens were enabled, save **No** first, install the base, then follow
  [private session tokens](CMD_MAINTENANCE.md#private-session-tokens). Do not plan against a missing gateway.
- **Existing gateway:** Run `./maintenance.sh status`. If settings match, verify with `./doctor.sh` and stop.
  For supported changes, use the displayed `plan --version` for the running image, not `--latest-stable`.
  Verify backups, review the plan, then use `upgrade` with the printed plan path. Check `./doctor.sh` and login.
  Storage/class edits and login-mode or username transitions are separate procedures, not routine upgrades.
- **Unknown, foreign, terminating or incomplete:** Check the target and ownership before acting. Rerun configure
  to refresh its per-target snapshot. **Offline** means no cluster check was attempted.

## Supply answers from a file

```sh
./configure.sh --from answers.json                    # Pre-fill, then review interactively
./configure.sh --non-interactive --from answers.json  # Validate and save without prompting
```

Use supported environment values over JSON answers, JSON over saved settings, and saved settings over defaults. Keep passwords and private keys out of the answers file. See [field names and precedence](#configure-inputs-and-desired-state) and the [installation quickstart](../README.md#2-install).

## Configure inputs and desired state

Precedence is **interactive answer > supported nonempty ENV > explicit `--from`
file > saved configuration > documented defaults**. Enter keeps the displayed
suggestion. Review the non-secret final summary, select **Save configuration** and press **S** (plain line mode: type `yes`). Cancellation,
EOF, Ctrl-C or invalid/incomplete answers leave the saved file byte-identical.
**Noninteractive configure is offline:** no kubectl, SSH, key inspection or discovery.
Interactive configure performs bounded read-only discovery through the selected
transport; it never installs anything or changes a cluster. Install and doctor consume
only the saved file; none of the configuration ENV below overrides it at execution time.

### Interactive suggestions and transport

The walkthrough groups questions into Context, Kubernetes, Application, Options,
Authentication / SSO, and Summary, with a blank line before each question block.
Optional Ansible and agent SSH-key prompts use concise enabled/disabled labels;
their defaults and security/preservation behavior remain as documented below.
Install lists one resource per line in its create plan and separates confirmation,
creation, readiness and the final result. This formatting does not change approvals
or deployment behavior.

The first question is `Where should kubectl run (local/user@host) ? [local]:`.
Parentheses show accepted inputs; brackets show the effective suggestion. Enter retains
an explicit saved/JSON/ENV remote target, otherwise selects local. Running configure on
your Kubernetes administration host normally needs no additional SSH connection.
Invalid remote syntax is rejected immediately and the question repeats, before key
selection or discovery. Local execution skips all SSH key questions. For remote execution,
`SSH private key file for user@host (absolute path)` names the actual selected target.
It prefers a usable configured key, otherwise an existing `id_ed25519`, `id_ecdsa` or
`id_rsa` under the **local operator's** `~/.ssh/`, in that order. Metadata checks require
a readable regular file owned by the operator with private permissions (0600 or stricter).
No key contents are inspected or displayed by configure; OpenSSH reads the key to
authenticate. No suitable key means no invented default: supply an absolute path.
This transport is unrelated to Webapp login or generated outgoing agent keys.
SSH uses batch mode and strict known-host checking; host-key enrollment and unlocking
keys remain operator tasks. A failed connection does not relax these protections.

Discovery uses context names (`kubectl config get-contexts -o name`), StorageClass/IngressClass names and
default annotations, and node Pod CIDRs. For guidance it checks the named namespace's name, ownership label
and phase once per target per run. Only for a matching active namespace does it also check the named gateway
Deployment's name, ownership label and requested image. This is not a readiness test. It does not display raw
responses or request Secrets, ConfigMaps, kubeconfig contents or provider configuration.
Context-name listing uses the chosen local/remote kubeconfig; cluster reads occur only
after confirming a syntactically valid context and always pass `--context` explicitly.
Each subprocess has an 8-second wall-clock and 64-KiB stdout limit, with a 5-second API
request/SSH connection timeout. Stdin is closed to discovery so it cannot consume
walkthrough answers. Failures are sanitized; manual input remains possible. Discovery
uses the operator's existing kubectl authentication (including any configured exec
credential plugin); it does not inspect or display those credentials.

- **Kubernetes context** is the cluster/user connection, not the deployment namespace.
  A sole context is offered, never silently saved; multiple contexts need explicit input.
- **Webapp URL** is the HTTPS browser address used for Ingress and login redirects;
  the operator must already supply DNS and a valid certificate.
- **Storage class for persistent data** lists existing provisioners and marks defaults.
  A unique default or sole class is suggested; ambiguous choices need explicit input.
- **Ingress class for Webapp routing** lists existing routing controllers and marks
  defaults. A sole class or unique default is suggested; controllers are never modified.
- **Trusted proxies** preserves explicit values; only fresh configuration without one
  can suggest a unique node Pod CIDR. No hardcoded fallback or expansion of absent
  legacy trust. See [trust boundary](../README.md#trusted-proxy-network).

Lookup hints remain visible even with suggestions. Run them on the chosen kubectl host
and intended context (`kubectl --context CONTEXT ...` for cluster reads). Enter accepts
the displayed suggestion, while final save still requires `yes`. Existing target-change
protection remains in place; choosing another transport does not migrate an installation.

OIDC-only questions use **SSO provider URL** (issuer, optional provider path) and **SSO
application ID** (registered client ID, not a username/password). Their examples are
not defaults. The provider discovery-document hint and [SSO setup](CMD_INSTALL.md#authentication-and-exposure)
explain where to obtain them. Registration is displayed as separate issuer, client ID,
redirect URI, Public/no-secret and PKCE/S256 lines. Use the registration selector (plain line mode: type `yes` to acknowledge or Enter
to defer); configure does not register or modify the provider's application. A matching
saved acknowledgment is retained, and changed registration details require a new one.
Deferral can save desired settings but does not satisfy install's OIDC registration gate.
The saved `oidc_registration` wire format is unchanged.

### Input fields

Fresh unattended configuration must explicitly supply `context`, `namespace`,
`public_url`, `storage_class`, `ingress_class`, `mode`, and the selected mode's fields.
There is no guessed context, namespace, URL, auth mode or username. Native form login
requires `username`; OIDC requires `issuer` and `client_id`. The password belongs to
install's hidden prompt / `--password-stdin`, not configure, JSON or configuration ENV.
OIDC uses a public client; no client secret is supported.

Inputs are flat JSON objects of strings, except `skills_write_approval` and `session_token_auth` are booleans; partial objects merge rather
than replacing saved settings. Unknown keys, duplicate keys and blank JSON values fail.
Omit a key to retain it. Auth-mode changes remove only the inactive mode's fields.
This schema has no version field; unsupported inputs fail validation.

| JSON field | Supported ENV | Fresh default / requirement |
| --- | --- | --- |
| `context` | `HERMES_SETUP_CONTEXT` | Required explicit kubectl context |
| `namespace` | `HERMES_SETUP_NAMESPACE` | Required dedicated non-system namespace |
| `public_url` | `HERMES_SETUP_PUBLIC_URL` | Required HTTPS origin, no credentials/query |
| `storage_class` | `HERMES_SETUP_STORAGE_CLASS` | Required existing class |
| `ingress_class` | `HERMES_SETUP_INGRESS_CLASS` | Required existing class |
| `storage_size` | `HERMES_SETUP_STORAGE_SIZE` | `10Gi`, positive Mi/Gi |
| `ansible_bootstrap` | `HERMES_SETUP_ANSIBLE_BOOTSTRAP` | `disabled`; uses the single-home layout |
| `ssh_keygen` | `HERMES_SETUP_SSH_KEYGEN` | `disabled`; optional create-only outgoing Ed25519 key, independent of Ansible; see [SSH.md](MANUAL_SSH.md) |
| `skills_write_approval` | `HERMES_SETUP_SKILLS_WRITE_APPROVAL` | **true**, also for legacy absence; JSON boolean, interactive yes/no, ENV exactly true/false. See [runtime enforcement and limits](MANUAL_SKILLS.md). |
| `trusted_proxies` | `HERMES_SETUP_TRUSTED_PROXIES` | Fresh interactive unique Pod-CIDR suggestion only (verify before accepting); absent in saved/unattended settings trusts only `127.0.0.1/32`. See [discovery and trust boundary](../README.md#trusted-proxy-network). |
| `mode` | `HERMES_SETUP_MODE` | Required `username-password` or `oidc` |
| `session_token_auth` | `HERMES_SETUP_SESSION_TOKEN_AUTH` | Default `false` (omitted). After base installation choose **Authentication / SSO → Session token (LAN/VPN only)**, use a JSON boolean or seed ENV with exactly `true` or `false`. Never supply the token itself. Saving does not activate or revoke access. |
| `username` | `HERMES_SETUP_USERNAME` | Required for native form login |
| `issuer` | `HERMES_SETUP_ISSUER` | Required for OIDC; HTTPS, port 443, optional path |
| `client_id` | `HERMES_SETUP_CLIENT_ID` | Required for OIDC public client |
| `oidc_registration` | `HERMES_SETUP_OIDC_REGISTRATION` | Explicit acknowledgment `ISSUER\|CLIENT_ID\|PUBLIC_URL/auth/callback`; required before creating/changing OIDC, not proof of registration |
| `ssh_target` | `HERMES_SETUP_SSH_TARGET` | Optional `user@host`; absent runs local kubectl |
| `ssh_identity` | `HERMES_SETUP_SSH_IDENTITY` | Absolute key path required with SSH target |

Only those ENV names are read. Empty ENV values are ignored (never deletion);
whitespace-only/nonprintable values fail. Unknown ENV names, including
`HERMES_SETUP_PASSWORD` and `HERMES_SETUP_INSTALLATION_ID`, are ignored, never printed
or stored. Do not send secrets through ENV. No shell sourcing/eval is used. SSH
transport retains strict known-host checking and never reads/copies key contents.
The former `--ansible-bootstrap`, `--ssh-target` and `--ssh-identity` flags are rejected;
use the walkthrough, JSON or ENV instead.

Saved files retain omitted optional fields, except `skills_write_approval`:
absence defaults to true and configure saves it explicitly. Other
new defaults are not injected into them. Optional fields cannot be cleared with empty
input: use `disabled` for Ansible or SSH key generation. Changing an existing context, namespace or SSH
transport is refused. For a genuinely separate instance use a **new private directory**
and `--config` path, explicit target inputs and an unused namespace. Never delete or
copy the existing identity to adopt a live deployment. A fresh identity is generated
internally; an existing one is retained. For compatibility a valid legacy
`installation_id` in a preseed is ignored on first configure and must match the saved
identity on reruns; omit this internal field from new preseed files.

```sh
# Review/edit even if the file or saved configuration already exists:
./configure.sh --from examples/username-password.json
# Automation: edit example values for the intended target first.
./configure.sh --non-interactive --from examples/username-password.json
# Partial override of saved desired settings (no deployment):
HERMES_SETUP_ANSIBLE_BOOTSTRAP=enabled ./configure.sh --non-interactive
# Separate instance: use the same --config for install and doctor later.
./configure.sh --config .state/second/instance.json --from examples/oidc.json
```

A successful save is **desired state only**, not a deployment. Normal
`install.sh` reviews authentication, public URL and proxy-trust changes on the
verified v1.0.2 image digest; see [safe reconciliation](CMD_INSTALL.md#safe-authentication-and-exposure-reconciliation).
Storage, image, target and class changes remain unsupported. Restore the previous
desired values to resume verification; keep a protected copy before editing.
[Ansible](MANUAL_ANSIBLE.md) and [SSH](MANUAL_SSH.md) feature changes remain separate approved
plans; do not combine them with authentication/exposure edits. Old immutable
policies are retained. No force flag or automatic password rotation is implied.
Unchanged saves retain file bytes and modification time. Changed files are published
atomically at mode 0600 in a private 0700 directory; symlink paths are rejected.
