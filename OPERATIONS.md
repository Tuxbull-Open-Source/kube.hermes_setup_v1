# Operations

## Entry points and state

Run `configure.sh`, `install.sh`, then `doctor.sh` separately, without sudo.
The scripts need Python 3.10+ and kubectl (or SSH with kubectl on the target).
Missing dependencies produce installation instructions, never an automatic install.

- All commands: `--help`, `--config PATH` (default: checkout `.state/instance.json`).
- Configure: `--from FILE` supplies partial non-secret JSON answers; it does **not**
  disable the walkthrough. `--non-interactive` validates and saves without any prompts,
  including save confirmation. Normal invocation always reviews settings, even on reruns.
  The only other controls are `--help` and `--config PATH`.
- Install: `--render` / `--dry-run` prints a credential-free manifest offline.
  `--confirm CONTEXT/NAMESPACE` replaces interactive target confirmation.
  Normal install detects supported auth/exposure and Ansible/SSH feature changes on a verified existing
  release, displays the non-secret diff, then confirms before writing/restarting.
  An unchanged release needs no approval and incurs no writes or restart.
  `--password-stdin` accepts a first native-login or explicit OIDC-to-native/username-change password through a private pipe;
  never put it in command arguments. Otherwise use the hidden terminal prompt.
- Doctor: no write options; checks ownership, desired specification, readiness,
  storage, HTTPS certificate validation and rejection of anonymous identity requests.
  It does not read Secret values, Pod logs or provider credentials, or perform login.

The configuration directory must be mode 0700 and the saved file 0600. Keep it
and its installation identity: deleting it does not authorize adoption of a namespace.
No automatic configuration migration, password rotation, upgrade, reset or removal
is offered. Interrupted initial installs can resume missing owned resources; missing
credentials or storage for an existing Deployment require operator recovery.
API calls and rollout waits are bounded. Failures do not trigger cleanup.

## Configure inputs and desired state

Precedence is **interactive answer > supported nonempty ENV > explicit `--from`
file > saved configuration > documented defaults**. Enter keeps the displayed
suggestion. Review the non-secret final summary and type `yes` to save. Cancellation,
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

Discovery is restricted to context names (`kubectl config get-contexts -o name`),
StorageClass/IngressClass names and default annotations, and node Pod CIDRs. It does
not fetch kubeconfig contents, Secrets, ConfigMaps, workloads or provider configuration.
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
  legacy trust. See [trust boundary](README.md#trusted-proxy-network).

Lookup hints remain visible even with suggestions. Run them on the chosen kubectl host
and intended context (`kubectl --context CONTEXT ...` for cluster reads). Enter accepts
the displayed suggestion, while final save still requires `yes`. Existing target-change
protection remains in place; choosing another transport does not migrate an installation.

OIDC-only questions use **SSO provider URL** (issuer, optional provider path) and **SSO
application ID** (registered client ID, not a username/password). Their examples are
not defaults. The provider discovery-document hint and [SSO setup](#authentication-and-exposure)
explain where to obtain them. Registration is displayed as separate issuer, client ID,
redirect URI, Public/no-secret and PKCE/S256 lines. Type `yes` to acknowledge or Enter
to defer; configure does not register or modify the provider's application. A matching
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

Inputs are flat JSON objects of strings, except `skills_write_approval` is a boolean; partial objects merge rather
than replacing saved settings. Unknown keys, duplicate keys and blank JSON values fail.
Omit a key to retain it. Auth-mode changes remove only the inactive mode's fields.
This schema has no version field; no saved schema version or layout is silently migrated.

| JSON field | Supported ENV | Fresh default / requirement |
| --- | --- | --- |
| `context` | `HERMES_SETUP_CONTEXT` | Required explicit kubectl context |
| `namespace` | `HERMES_SETUP_NAMESPACE` | Required dedicated non-system namespace |
| `public_url` | `HERMES_SETUP_PUBLIC_URL` | Required HTTPS origin, no credentials/query |
| `storage_class` | `HERMES_SETUP_STORAGE_CLASS` | Required existing class |
| `ingress_class` | `HERMES_SETUP_INGRESS_CLASS` | Required existing class |
| `storage_size` | `HERMES_SETUP_STORAGE_SIZE` | `10Gi`, positive Mi/Gi |
| `workspace_size` | `HERMES_SETUP_WORKSPACE_SIZE` | `10Gi`, positive Mi/Gi |
| `ansible_bootstrap` | `HERMES_SETUP_ANSIBLE_BOOTSTRAP` | `disabled`; `enabled` requires workspace PVC |
| `ssh_keygen` | `HERMES_SETUP_SSH_KEYGEN` | `disabled`; optional create-only outgoing Ed25519 key, independent of Ansible; see [SSH.md](docs/SSH.md) |
| `skills_write_approval` | `HERMES_SETUP_SKILLS_WRITE_APPROVAL` | **true**, also for legacy absence; JSON boolean, interactive yes/no, ENV exactly true/false. See [runtime enforcement and limits](docs/SKILLS.md). |
| `trusted_proxies` | `HERMES_SETUP_TRUSTED_PROXIES` | Fresh interactive unique Pod-CIDR suggestion only (verify before accepting); absent in saved/unattended settings trusts only `127.0.0.1/32`. See [discovery and trust boundary](README.md#trusted-proxy-network). |
| `mode` | `HERMES_SETUP_MODE` | Required `username-password` or `oidc` |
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

Legacy saved files retain omitted optional fields, including their single-PVC layout;
except `skills_write_approval`: legacy absence now defaults to true and configure saves it explicitly. Other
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

A successful save is **desired state only**, not a deployment or migration. Normal
`install.sh` reviews authentication, public URL and proxy-trust changes on the
verified v1.0.2 image digest; see [safe reconciliation](#safe-authentication-and-exposure-reconciliation).
Storage, image, target and class changes remain unsupported. Restore the previous
desired values to resume verification; keep a protected copy before editing.
[Ansible](docs/ANSIBLE.md) and [SSH](docs/SSH.md) feature changes remain separate approved
plans; do not combine them with authentication/exposure edits. Old immutable
policies are retained. No force flag, PVC migration or automatic password rotation
is implied.
Unchanged saves retain file bytes and modification time. Changed files are published
atomically at mode 0600 in a private 0700 directory; symlink paths are rejected.

## Authentication and exposure

`username-password` is Hermes' native Webapp form and cookie session, **not HTTP
Basic Auth**. The upstream provider is called `basic` and its environment variables
contain `BASIC_AUTH`; these are internal names. There is no Ingress authentication
middleware and no HTTP Basic challenge. Passwords are scrypt-hashed before Secret
creation; the immutable signing secret is generated once and retained on reruns.

`oidc` uses the image's `self-hosted` provider. Register a **public** client with
PKCE/S256 and redirect URI `PUBLIC_URL/auth/callback`; provide `issuer` and
`client_id`, not a client secret. Scopes are the v1.0.2 default `openid profile email`.
The provider verifies the signed **ID token**, issuer and audience; it does not use
userinfo to obtain admission claims. Restrict client assignment/access at the IdP;
groups appearing in a token are not an installer-managed authorization policy.
For Authelia, the client contract is `public: true`,
`token_endpoint_auth_method: none`, authorization-code grant, code response,
`require_pkce: true`, `pkce_challenge_method: S256`, exact redirect URI and the above
scopes. Select an appropriate client-specific authorization policy and signing
algorithm (for example RS256). Follow the operator's versioned provider schema;
this is not permission to change/register a provider client. See
[Authelia client reference](https://www.authelia.com/configuration/identity-providers/openid-connect/clients/)
and [the exact v1.0.2 native provider](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/plugins/dashboard_auth/self_hosted/__init__.py).
If display-name/email claims are needed, ensure the provider puts them in the ID
token; merely granting scopes does not guarantee their presence there.

Doctor now checks the native OIDC login-start redirect as well as status/anonymous
identity: HTTPS authorization URL, exact client/callback, code response, scopes,
nonempty state and S256 challenge. It never follows the redirect or prints/stores
its state/cookie/challenge. A ready Pod alone does not prove discovery works.
This check still cannot prove client registration, permitted users, MFA or callback
acceptance. The isolated HTTPS issuer passed the actual image's signed exchange;
live operator-IdP/browser acceptance remains required. Public discovery metadata
is safe to inspect but cannot prove a client permits this application's callback.

The route uses the chosen IngressClass and hostname. Certificate issuance,
TLS termination, DNS, access restrictions and backups are operator responsibilities.
Supply bounded `trusted_proxies` IPs/CIDRs for the actual proxy peers so forwarded
HTTPS is recognized and cookies receive Secure/HttpOnly flags. A proxy IP change
requires reviewed reconfiguration; do not broaden trust to `*` or a `/0` network.

## Doctor diagnostics

`./doctor.sh [--config FILE]` produces a grouped read-only report with per-check
statuses and counts. Mandatory failures or blocked checks return nonzero; public
HTTPS checks continue independently of Kubernetes failures. Optional probes follow
the saved feature flags and run as runtime UID 10000. No repairs, key generation,
credential-content reads, user startup scripts or model inference are performed.
See [complete coverage, exit codes and limitations](docs/DOCTOR.md). The v0.2.0 MS2
report is locally tested, live-verified on the designated k3s checkout and operator-accepted.

## Safe authentication and exposure reconciliation

Use the same `configure.sh` → `install.sh` → `doctor.sh` workflow, without a
reconfiguration flag. Supported changes are native ↔ OIDC, username, issuer/client,
public HTTPS origin and bounded trusted proxies. Reconciliation is deliberately
limited to the exact tested v1.0.2 digest. Other images, storage changes, classes,
target changes and combined addon/auth changes fail closed. Resolve an outstanding
addon policy/venv migration separately; auth changes do not authorize rebuilding it.

Install reconstructs a non-secret baseline from the owned immutable policy, checks
its namespace fingerprint and complete expected runtime projection, prints the
changed fields, then requires target confirmation. Declining creates nothing.
New policies are content-addressed immutable ConfigMaps; old policies remain.
Deployment patches change only auth environment, readiness and policy reference;
Ingress replaces its host rather than adding an alias. Namespace UID, PVCs,
Service, existing authentication Secrets and home/provider files are not replaced.
UID/resourceVersion checks bracket review/preflight and guard every mutable patch.
The original signing Secret is reused through Secret references, never downloaded.
Returning to native (or changing the username) requires a newly supplied password;
it creates a separate immutable password Secret when a signing Secret already
exists. Normal URL/proxy edits and unchanged reruns never rotate credentials.

Before first OIDC install or a changed OIDC configuration, register the actual
public client and exact callback at your provider. The wizard can record your
explicit acknowledgment; automation sets e.g.:

```json
{"oidc_registration":"https://id.example.test|hermes|https://agent.example.test/auth/callback"}
```

This is an assertion by the operator, not automatic client registration. It must
match the saved issuer/client/callback. Install also validates HTTPS discovery,
exact issuer, HTTPS endpoints, code flow, public token method `none`, scopes and
S256 before writing. The installer host must reach the issuer over validated TLS;
this is separate from the gateway's later discovery/exchange. It does not follow
discovery redirects or change the IdP.
Localhost HTTPS with an explicit port is supported for isolated issuer fixtures;
ordinary issuers require port 443. Actual browser exchange/MFA/admission remains
an independent acceptance check.

The exact image independently registers auth plugins: `oauth.provider` alone does
**not** disable a stale native login in home config or `.env`. Revision policy
therefore owns the effective `plugins.disabled` list for bundled dashboard auth,
disables inactive login/session-token/drain/Nous providers (the provider key is
`nous`), and overlays only selected auth environment names through the managed
`.env`. This leaves user files untouched, including model-provider configuration.
**Limitation:** upstream merges `plugins.disabled` as a replacement list, not a
union. Existing custom plugin-disable preferences are not merged by this installer;
review that policy ownership before confirming a transition. Custom auth plugins
are not supported; readiness requires exactly the selected provider. The native
hash/signing aliases use upstream-blocklisted numbered credential names; neither
secrets nor password hashes are embedded in ConfigMaps.

There is no Kubernetes transaction across Deployment, Ingress and Namespace.
On a caught rollout/apply failure, the installer attempts reverse, concurrency-
guarded **specification** rollback; it never deletes policies, Secrets or data.
A concurrent writer, a status update during a failed rollout, lost API response,
or process termination may prevent rollback. In that case stop and inspect the
named resources; do not delete/recreate the namespace or use `rollout undo` blindly.
Retain the previous desired file and immutable policies. A rollback is not proof
of application health: verify the mounted policy/reference, route, namespace
fingerprint, readiness and browser login before retrying. Orphaned revision
objects are retained deliberately; cleanup requires a separately reviewed decision.
Offline render is a fresh-create/reference manifest, not an online change plan;
it does not predict the retained password reference or fetch active revisions.

### Durable proxy trust remains an operator prerequisite

An exact ingress Pod `/32` is bounded but ephemeral. Select either stable, bounded
proxy peers or an explicitly reviewed source CIDR; never widen trust implicitly.
The fresh test installation uses the operator-approved single-node `10.42.0.0/24`,
which also trusts other Pods in that range. This avoids dependence on one Traefik
Pod IP but is not isolation from other workloads. A tested CNI-enforced policy
selecting both the controller namespace and Pod labels can add isolation; it is
not a prerequisite when the operator deliberately accepts shared-network trust.
Controller rescheduling and node-origin/host-network behavior have not been
exercised. This installer changes neither shared controllers nor TLS infrastructure;
proxy resilience and Velero coverage are not certified by isolated tests.

## Persistence and verification

New configurations use `home` at `/opt/data` and `workspace` directly at
`/opt/data/workspace`, each defaulting to 10Gi on the selected StorageClass.
`storage_size` controls home capacity; `workspace_size` controls workspace capacity.
The terminal working directory stays `/opt/data/workspace`; no symlinks are created.
The container's own working directory remains `/opt/data`.
Fresh roots are initialized as UID/GID 10000; repeat startup preserves contents.
Mount detection uses Linux mountinfo, including same-device local-path bind mounts.
Legacy saved configurations without `workspace_size` retain their single-claim
layout; changing storage is not an automatic migration. Never delete an active
namespace or claim without explicit approval for loss of its data and credentials.
The official entrypoint remains intact; immutable installer policy is mounted
separately. User/provider configuration remains writable in the home and is never
replaced on repeat install. No host paths, provider setup, cluster controllers,
certificates or backup jobs are provisioned. Seed content is limited to the explicit
optional Ansible templates.

### Image selection and upgrade boundary

Configure never resolves images (noninteractive configuration remains fully offline). For a first install into an absent namespace, install
queries the official Docker Hub registry with an anonymous public pull token,
follows bounded same-registry tag pagination, selects the highest numeric
`v1.MINOR.PATCH`, and excludes canary/RC/desktop/mutable aliases and other majors.
It verifies the index bytes against the registry digest and requires Linux amd64
and arm64 descriptors. After target approval and before cluster creation it saves
`image`, `image_amd64_digest`, and `image_arm64_digest` in the protected configuration.
These are internal installer state, not JSON-preseed or ENV inputs. Both containers
use the exact index digest; Kubernetes selects its corresponding architecture.
Registry failure, missing platforms or checksum mismatch stops without fallback.
An interrupted first install retains that selection for retry.

Existing namespaces never trigger selection or upgrade. Legacy saved files with
no image fields retain the original v1.0.2 pin and fingerprint; configure preserves
saved pins. Before first resolution, offline `--render` shows the legacy reference
image only, not a prediction of the registry selection. After install it shows the
saved exact image. No automatic data migration or replacement of a running image
is authorized. Registry selection was exercised against v1.0.2; actual application
and optional-addon compatibility was tested for that release on amd64, not future
1.x releases or arm64 runtime. The platform digests are recorded metadata, not proof
of arm64 execution.

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
python3 -B tests/image_contract.py
# Optional isolated QA; binaries/exported image are not installed by the product:
python3 -B tests/api_integration.py PATH_TO_ENVTEST_BINARIES
python3 -B tests/image_smoke.py PATH_TO_IMAGE_ROOTFS PATH_TO_PROOT
python3 -B tests/ssh_image_smoke.py PATH_TO_IMAGE_ROOTFS PATH_TO_PROOT
```

The API fixture supplies synthetic readiness only; it is not proof of scheduling.
The image smoke runs actual foreground gateways and native/OIDC exchanges, but not
s6/PID 1. Real k3s validation covers the official entrypoint, persistent claim,
Ingress, HTTPS/native login and no-write repeat installation. The standard browser
tool is still blocked by missing local Chromium libraries. An isolated headless
Chromium run using the exported image's user-space libraries rendered the live
anonymous username/password form without disabling certificate validation; no
credentials were entered. This is form-rendering evidence, not a new browser-login
acceptance. No model call is required for MS1, and provider credentials are outside
installer diagnostics.

The two-claim layout was also exercised through a fresh configure/install on k3s:
both claims bound, markers survived Pod recreation, doctor passed, and repeat
configure/install left resource UIDs/resourceVersions unchanged. End-user SSO is
accepted through operator feedback; see the current [MS1 status](PROJECT_DESCRIPTION.md#ms1-acceptance-status).
Model-provider setup remains operator-owned; maintenance, including full backup/clean restore, is planned for MS3; general profiles/seeding for MS4.
