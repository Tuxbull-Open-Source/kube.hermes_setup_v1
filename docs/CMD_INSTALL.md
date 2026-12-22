# install.sh — install or update the saved settings

Run from the checkout as the installation operator, without sudo. Start with a validated [configuration](CMD_CONFIGURE.md), working kubectl access on the selected execution host and the [cluster prerequisites](../README.md#prerequisites). Keep the protected configuration directory (0700) and file (0600): its installation identity binds subsequent runs to this instance.

## First install

Leave `session_token_auth` off for the first install, including `--render`. If you deleted the namespace
but kept an enabled configuration, first decide whether to **restore data** or **start with new storage**.
For a fresh start only, run `HERMES_SETUP_SESSION_TOKEN_AUTH=false ./configure.sh`, review the target and
save **No**. Keep the original installation identity. A maintenance plan needs an existing gateway.
After the base is healthy, [enable private access separately](CMD_MAINTENANCE.md#adding-the-setting-to-an-older-installation).

```sh
./install.sh --render   # Offline preview; no cluster reads or writes
./install.sh            # Inspect the target, review the plan, then confirm
./doctor.sh             # Check the result; does not make repairs
```

If you configured a nondefault file, supply the same `--config PATH` to all three commands. Check the context and namespace before confirming. For native login, enter the new password at the hidden prompt or supply it through a private pipe with `--password-stdin`, never in an argument. For OIDC, register the client with the provider first. `--confirm CONTEXT/NAMESPACE` can replace interactive target confirmation; it does not skip validation.

## Subsequent runs

The instructions below apply with session tokens **off**. With tokens enabled, use `./maintenance.sh status`
and `./doctor.sh` for inspection, and the [maintenance workflow](CMD_MAINTENANCE.md#private-session-tokens)
for reviewed changes. `install.sh` refuses an enabled token setting; this is not evidence that a Secret is missing.

Rerun `./install.sh` against the same saved configuration. An unchanged, healthy installation needs no writes or restart. For supported changes, review the displayed plan before applying it. Keep authentication/exposure edits separate from optional-feature changes. An interrupted fresh install can resume missing owned resources; missing credentials or storage for an existing deployment require recovery, not deletion and recreation. To change the running image, use the [maintenance plan and upgrade workflow](CMD_MAINTENANCE.md), not a fresh install.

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

## Safe authentication and exposure reconciliation

Use the same `configure.sh` → `install.sh` → `doctor.sh` workflow, without a
reconfiguration flag. Supported changes are native ↔ OIDC, username, issuer/client,
public HTTPS origin and bounded trusted proxies. Reconciliation is deliberately
limited to the exact tested v1.0.2 digest. Other images, storage changes, classes,
target changes and combined addon/auth changes fail closed. Resolve an outstanding
addon policy/venv mismatch separately; auth changes do not authorize rebuilding it.

Install reconstructs a non-secret baseline from the owned immutable policy, checks
its namespace fingerprint and complete expected runtime projection, prints the
changed fields, then requires target confirmation. Declining creates nothing.
New policies are content-addressed immutable ConfigMaps; old policies remain.
Deployment patches change only auth environment, readiness and policy reference;
Ingress replaces its host rather than adding an alias. Namespace UID, the home PVC,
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
disables inactive login providers, drain and Nous (`nous`), and permits `session_token`
only after explicit opt-in. It overlays only selected auth environment names through the managed
`.env`. This leaves user files untouched, including model-provider configuration.
**Limitation:** upstream merges `plugins.disabled` as a replacement list, not a
union. Existing custom plugin-disable preferences are not merged by this installer;
review that policy ownership before confirming a transition. Custom auth plugins
are not supported; readiness requires exactly the primary provider plus `session-token` only when enabled. The native
hash/signing aliases use upstream-blocklisted numbered credential names; neither
secrets nor password hashes are embedded in ConfigMaps.

There is no Kubernetes transaction across Deployment, Ingress and Namespace.
If final reconciliation checks fail after confirmed writes, the installer attempts
reverse, concurrency-guarded **specification** rollback. It never deletes policies,
Secrets or data. An uncertain patch, failed rollout or unexpected template stops
automatic reversal. No conflicting patch is retried against a newer version.
After reversal the installer checks resource identities, the previous release,
readiness and HTTPS. A failed operation still exits with an error; if recovery
is unverified, inspect live state before taking further action.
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

The installation uses one `home` PVC mounted at `/opt/data`, defaulting to 10Gi
on the selected StorageClass. `storage_size` covers all persistent data, including
workspace as an ordinary `/opt/data/workspace` directory. No workspace symlink
or `/workspace` mount is used. The terminal working directory stays
`/opt/data/workspace`; the container's own working directory remains `/opt/data`.
The fresh home volume root is initialized as UID/GID 10000; repeat startup preserves contents.
Never delete an active namespace or claim without explicit approval for loss of its data and credentials.
The official entrypoint remains intact; immutable installer policy is mounted
separately. User/provider configuration remains writable in the home and is never
replaced on repeat install. No host paths, provider setup, cluster controllers,
certificates or backup jobs are provisioned. A fresh specialized starter seeds its selected files once; the saved Ansible switch separately controls the Ansible workspace. Rerunning the installer does not reset operator edits to starter defaults.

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
saved exact image. No automatic replacement of a running image is authorized. Registry selection and application/addon checks were exercised on v1.0.2 and
the later single-PVC OIDC installation on v1.0.3. These checks do not prove future
1.x compatibility, cross-version upgrades or arm64 runtime. The platform digests are recorded metadata, not proof
of arm64 execution.

## Verify the result

Run `./doctor.sh` and inspect the routing, storage and authentication checks on the saved target. Test a real browser login separately. See the [doctor manual](CMD_DOCTOR.md) for exit codes and limitations, [maintenance evidence](../steering/MAINTENANCE_QA.md) for earlier recovery checks, and [MS4 acceptance](../steering/MS4_QA.md) for the remaining live starter lifecycle qualification limits. For older deployments, read the [archived storage guide](../archive/bevore_v0.3.0_deployment.md).
