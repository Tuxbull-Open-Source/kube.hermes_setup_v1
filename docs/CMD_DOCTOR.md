# Configuration-aware doctor

Run `./doctor.sh` after installation, or `./doctor.sh --config /absolute/path/instance.json`.
The configuration must already exist and be private. Doctor uses saved values only;
configure-input ENV overrides do not change its target. It never saves configuration.

## Example: diagnose without changing the installation

```sh
./doctor.sh --help                      # Offline: show options
NO_COLOR=1 ./doctor.sh                  # Read-only checks against the saved target
```

Before printing **Target**, doctor lists the namespace's PVCs on the saved transport. If that request fails or it finds more than one claim, it stops without a report. Check context, access and the [storage layout](../archive/bevore_v0.3.0_deployment.md); do not delete claims to pass the check.

In **Target**, confirm the context and namespace. If a mandatory check fails, read its explanation first; a dependent `SKIP` is not a second failure.

## Report and exit status

The report is ordered **Target → Deployment and storage → Routing and authentication
→ Optional tooling → Policy and summary**. Each check produces `OK`, `WARN`, `FAIL`,
or `SKIP`; `INFO` is context and is not included in the passed-check count. ANSI
colours are used only on a terminal and can be disabled with `NO_COLOR`.

- Exit **0**: no mandatory failure or blocked required verification. Read warnings,
  skips and manual follow-up; this is not an assertion that browser login, backups,
  filesystem writes, effective agent aliases or every runtime setting was tested.
- Exit **1**: one or more failed or blocked mandatory checks (or invalid/unreadable
  configuration). Independent checks continue; dependent checks explain their skip.
- CLI usage errors retain argparse exit **2**.

There is no repair option. Do not reinstall over unexplained ownership or drift
errors. Inspect the named object on the **saved context and execution host** first.
For supported changes, follow the [saved target's next steps](CMD_CONFIGURE.md#colors-and-next-steps). A pending configuration change is not a repair instruction.

### Ansible bootstrap after switching installer releases

Switching installer source does not redeploy the gateway. If the mounted Ansible
ConfigMap is an exact reviewed predecessor, Doctor checks its full data digest,
ownership, immutability and deployment mounts. It reports `WARN` with the active
and available ConfigMap names and continues the normal checks. This warning alone
does not require a rollout or change the exit status.

Unknown revisions, changed content, unexpected projections or an ownership
mismatch still fail verification and block dependent runtime probes. A verified
bootstrap does not attest to operator-edited files on the home volume.

## What is checked

| Saved fields | Check or explicit limit |
| --- | --- |
| `context`, `namespace`, `installation_id` | Explicit API target, active namespace, ownership and saved configuration fingerprint. |
| `ssh_target`, `ssh_identity` | When present, private-file metadata and a separate bounded batch SSH connection probe in the Target section; local execution needs neither. OpenSSH handles authentication; doctor never opens the key. |
| `starter_role` | First-install input, excluded from the runtime fingerprint. Doctor does not compare the initial selection with live skills or verify persona content. |
| `image` | Gateway and init image reference equals the saved digest pin; absent legacy selection retains the documented reference pin. |
| `image_amd64_digest`, `image_arm64_digest` | Validated saved resolution metadata, not a new registry lookup or running-platform attestation. |
| `storage_class`, `storage_size` | The single home PVC is owned/Bound and has the selected class, requested capacity and access mode; Deployment volumes/mounts match. `/opt/data/workspace` is an ordinary directory on the home PVC. |
| `public_url`, `ingress_class` | Service selector/port/backend, Ingress class/host/backend, public certificate-validated HTTPS status. |
| `trusted_proxies` | Saved effective list equals the deployed managed policy; absent legacy field means loopback-only trust. This does not identify the actual proxy source network. |
| `mode`, `username` | Selected native policy, projected environment including username and Secret references, Secret ownership/immutability/type only; no password/hash values. |
| `issuer`, `client_id` | OIDC managed policy, native-login exclusion through the matched Deployment/policy and observed auth-provider gate; discovery and login-start redirect use the selected issuer/client/callback. No inactive native password Secret is required. |
| `oidc_registration` | Reported as an acknowledgment, not proof of provider registration or browser acceptance. |
| `ansible_bootstrap` | Enabled only: addon Python and all pinned distribution versions, uv version, bounded Ansible executable `--version` checks, wrapper access/Python separation, workspace/config and README/AGENTS.md/tbo-ansible file metadata. Disabled or absent means skip. |
| `ssh_keygen` | Enabled only: canonical SSH directory, default pair metadata if present, agent-home link. Unknown/custom identities or SSH config are preserved with a warning instead of requiring a generated default pair. Disabled or absent never requires keys. |
| `skills_write_approval` | Deployed managed boolean equals saved effective value (default true); explicit false is valid. A genuinely old policy lacking the key is incomplete, not evidence that the upstream effective value is true. No skill mutation is attempted. |
| `session_token_auth` | Default off. When enabled, verify the managed Secret reference, ownership, immutability, backup exclusion and key presence without displaying the credential. |

Deployment verification includes current observed generation, ready/updated/total
replicas, projected managed fields, and source-matched immutable policy/addon
ConfigMaps. A missing, foreign, unready or mismatched workload blocks runtime exec
probes. Once the initial PVC check passes, public HTTPS diagnostics can run even if later API checks fail.

**HTTP 401 is success** for the anonymous `/api/auth/me` rejection check. Internal
loopback status and public status must advertise the selected login provider (`basic` or `self-hosted`)
and, only when enabled, `session-token`. Missing, duplicate or unexpected providers fail verification.
This checks provider registration, not a mobile login. To [retrieve an already active token](CMD_MAINTENANCE.md#display-the-existing-token),
use `./maintenance.sh session-token show` privately. Never include the output in a diagnostic report.
For OIDC, doctor checks the discovered authorization endpoint and returned client,
exact callback, code flow, scopes, state presence and PKCE S256 structure. It never
follows the authorization redirect or prints its state/challenge/cookies. Complete
browser login/callback, logout/re-login and any MFA manually. Discovery/start-login
is not proof of client registration, authorization/admission or completed login.

## Runtime safety and limits

Runtime probes use the image's Python in isolated, no-site/no-bytecode mode and
verify/drop to UID/GID **10000** before inspection. They use read-only metadata,
loopback HTTP and version commands; subprocesses use a clean environment, closed
stdin and bounded timeouts. Ansible version probes execute the real installed
`ansible`, `ansible-playbook`, `ansible-inventory` and `ansible-galaxy` entrypoints
with `--version`, without audit hooks or monkeypatching Ansible. A private temporary
directory supplies HOME, working directory, cache/temp paths and an explicit minimal
`ansible.cfg`; it is cleaned up afterward. These disposable writes are intentional;
no persistent user configuration or data is changed. Normal addon Python startup
is used, so this is not a sandbox against modified package code or site hooks.
The runtime probes do not source user shell profiles. They run `ssh -V`, not an
outgoing agent login. The installer still uses SSH when configured for remote kubectl.
No package install, playbook, key generation, restart, filesystem write test,
model-provider credential read or paid inference is performed.

API operations use the existing 20-second request/40-second subprocess bounds;
SSH preflight is limited to 15 seconds. HTTPS requests have an 8-second socket
timeout and bounded bodies; runtime version commands have 8-second subprocess
bounds and internal HTTP has 3-second socket timeouts. Network/DNS behavior can
still affect elapsed wall time. There is no retry/reconciliation loop.

With Ansible enabled, shell checks inspect `/opt/data/home/.profile`, `.bash_profile`, `.bashrc` and the
OS-home `.profile` destination **without opening or sourcing them**. Customized
regular files and preserved OS-home destinations are not required to equal seed
bytes. Expected aliases are shown for manual comparison:

```bash
alias ll='ls -l'
alias vim=pyvim
alias cda="cd /opt/data/workspace/ansible"
```

Effective agent/login-shell PATH and alias verification is explicitly `SKIP`:
doctor does not create persistent terminal sessions or execute user startup
scripts. Absolute executable/version checks and a clean probe PATH are not proof
of the native agent's effective command resolution. Existing sessions can retain
older settings. Seed metadata also does not prove native prompt/skill discovery.

PVC binding and capacity requests are not free-space, writability or backup
assurances. Skill approval is not filesystem access control. Model-provider
onboarding is informational and Webapp-managed, and does not affect the result.

## Validation status

The implementation is covered by offline unit tests, a synthetic cluster matrix
covering both authentication modes, optional-feature combinations, true/false
approval and original/revised policies, and disposable filesystem metadata tests.
See [maintenance validation](CMD_MAINTENANCE.md#validation-and-remaining-acceptance)
for the verified single-PVC cold-restore doctor result. Doctor success is not
browser/MFA, successful online recovery, cross-version upgrade or multi-architecture
acceptance. Earlier deployments: see [guide](../archive/bevore_v0.3.0_deployment.md).
