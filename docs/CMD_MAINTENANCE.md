# maintenance.sh — inspect, back up and recover an installation

## TBO Skill Manager

- New setup: `./configure.sh` → `./maintenance.sh skill manage` → `./install.sh`.
  Choose a starter in configuration, then add or omit individual skills. With an absent namespace,
  saving writes only the first-install selection. `manage --initial` selects this offline mode explicitly.
  See [first-install selections](MANUAL_SKILLS.md#first-install-selections) if an older selection blocks the menu or the bundle is too large.
- Running gateway: `./maintenance.sh skill manage` compares the default profile with this checkout.
  Search with `/`, inspect details with Enter and press Space to see eligible actions.
  In the list, U stages eligible TBO updates across all filters. In the interactive UI,
  press `?` after U for a snapshot of staged and skipped packages with reasons.
  In the actions menu, U instead selects Update for one eligible package.
  S then Y saves a local plan;
  R then S and Y clears it. Q leaves the saved plan alone.
- Both views show the full skill name, including `tbo-`. On narrow terminals the source,
  state and action appear below the name. Search accepts full names or substrings.
- `./maintenance.sh skill apply` shows target and actions. Check Velero coverage before confirming once
  (default No). This replaces or removes whole directories including local changes. No separate backup,
  restart or automatic rollback. An enabled Ansible bootstrap may recreate a removed add-on skill.
  Check discovery in a new session after file verification.

### Live inventory

In the interactive list, actions are on the left and status on the right, stacked on
narrow terminals. Esc cancels search or goes back one level. In the unfiltered list
use Q to quit. Enter selects; it does not confirm a save or live operation.
Review deletion and overwrite paths before saving. Use Page Up/Down to read longer
plans. In a bulk lock preview use Left/Right to choose a source and Enter to fold
or expand it. Folding a group does not exclude it from the plan.

The live list combines the checkout catalog with packages under the default
profile's `skills/` directory. A `SKILL.md` marks a package; category folders
are scanned recursively. Hidden directories, caches, symlink directories,
named profiles, project, plugin and external roots are outside this inventory.
It shows package directory names, not aliases or a guarantee of discoverability.

- **F** cycles All, Installed, TBO, Stock, Hub, Custom, Modified, Available,
  Disabled, Conflict, Locked and Unlocked. Modified includes Diverged. Search
  with **/**, including by category or source. **O** changes the sort order.
  Missing activity data is not proof of zero use. **Enter** shows details.
  **D** opens file comparisons for eligible Stock and TBO packages. Review
  diffs in a private terminal; **W** toggles wrapping in the diff viewer.
- **!** means disabled by name or package path according to the native gateway
  configuration reader. This is not a test of another platform or session.
  If the reader is unavailable, the status is Unknown. Nothing is toggled.
- **TBO** identifies checkout catalog entries, not proof of installation origin.
  Check the delivery baseline in Details. A conflicting registry claim or a
  duplicate category name blocks actions. **U** only selects eligible TBO updates.
- **Stock** uses the Hermes bundled manifest. Compare the local package with its
  recorded baseline and the same path in the running image. Original means all
  agree, Modified only the local copy differs, Update only the image differs,
  Diverged all differ, and Matches means local and image agree without a matching
  baseline. These are comparison hints, not a security check or an online query.
- **Hub** groups registered providers such as GitHub, Official, Skills.sh, URL
  and ClawHub. Unknown provider labels display as Hub. **Custom** means no
  recognized source. The inventory does not display registry URLs or file bodies.
  Hub and Custom packages are not editable through the catalog writer.

The inventory is bounded. An unreadable or malformed registry, unsafe category
or excessive inventory can prevent inspection. Resolve the cause rather than
deleting provenance files. An unavailable stock comparison reports Unknown.

### Planning TBO changes

Press **Space** and choose Install, Update, Reset or Remove when offered.
Update and Reset both replace changed reference files and restore missing ones.
Update preserves files absent from the current reference, even if an earlier
release supplied them. Reset deletes them. Neither merges edits inside files.
Bulk **U** excludes packages with these additions. Review the file list and
counts before saving. Recreate obsolete plans rather than editing their JSON.

Original means a match to a verified delivery; Matches means catalog equality without that evidence.
A verified live apply saves hashes for the applied files and verified starter baselines locally.
Without that history, a changed starter bundle may no longer be reproducible. In that case equality
is not proof of origin, and U skips unverified files. U adds all eligible updates even when filtered;
it does not clear other selections. Update means different, not necessarily newer. Modified, Diverged, Unknown and Incomplete need individual
review. Resolve conflicting identities before planning. Only use a trusted checkout.
Private `*.skill-plan.json` and `*.skill-state.json` alongside the configuration store actions and
comparison metadata, not copies of skills. A changed target or file invalidates the plan. Avoid concurrent
edits. Linux atomic directory renames are required; a batch can complete only partly. After interruption,
open `skill manage` and compare the affected skills with the attempted plan. Never assume a timeout
means nothing changed. An unresolved `.skill-stage-*` entry in the home volume blocks writes; it may
contain displaced files. Preserve it and investigate the operation before any manual recovery.
Once the old operation has stopped, staging is resolved and results are understood, use R, S, Y to
clear the attempted plan locally. With the same target, the manager rechecks the affected files
and records matching expected hashes as comparison baselines. This confirms content, not which
operation wrote it. Clearing neither retries nor undoes writes. Plan remaining work afresh.

### Stock and Curator locks

Stock uses the **running image**, not the latest online release. Update and
Reset require the verified native Hermes 1.0.8 or 1.1.1 adapter. Select one Stock
package per plan. No Stock installation, removal or bulk update is offered.
The build, module fingerprints and lock state must be verified. An unknown
lock is not an unlocked skill. After changing images, create a fresh plan.
An unsupported image is not a reason to bypass the checks or downgrade.

Use **Space** for a single Curator lock change. From the list, **L** plans
Lock all and **A** plans Unlock all. Review the scope and exclusions, not
just the visible filter. Save locks separately from file changes. Bulk unlock
requires `UNLOCK ALL` during `skill apply`. A lock is not a filesystem ACL,
does not disable a skill, and cannot freeze native synchronization at startup.

## Persona Manager

The layout follows Skill Manager. The left footer shows actions and the right
shows status. **Configured** means the settings file exists, not that the
agent responded. **O** in the overview sorts by Newest, Namespace, Store, Size
or Skills. **Space** opens actions for the selected file. Check its store and
filename before any action. Start with **Enter** to inspect a local snapshot
without contacting a gateway.
Use **/** to search, **F** to cycle All, Setup and Global, and **Esc** to
clear the filter or leave a menu. In the action menu, **V** inspects and
**O** compares with another snapshot. **D** compares with the current agent;
**I** starts import review. These last two actions require a live destination.
Opening the menu does not confirm a write.

**C** copies to the opposite store without overwriting an existing file.
**X** requests deletion; check the store and filename before typing the exact
confirmation. Enter alone does not choose Copy or Delete. Identical filenames
in Setup and Global can refer to different snapshots. If a selected file
changes, refresh and inspect it again instead of retrying blindly.

Use `./maintenance.sh persona manage` for the Setup and Global stores on the
machine running the installer. **E** exports, **Enter** inspects and **Space**
opens actions. The default store is `personas/` in this checkout; `--global`
selects `~/.local/share/hermes-personas/`. A custom `--output` outside those
stores is accessible by explicit path, not through the combined list.

```bash
./maintenance.sh persona export --note "Before migration"
./maintenance.sh persona export --global
# Substitute the private snapshot paths printed by export.
./maintenance.sh persona inspect FILE --json
./maintenance.sh persona diff FILE OTHER --json
./maintenance.sh persona diff FILE
./maintenance.sh persona import FILE
```

Export reads the running default profile without stopping it. It collects
available `SOUL.md`, `memories/USER.md`, `memories/MEMORY.md`, portable skill
files and capability metadata. Inspect omissions before use. The snapshot is
**unencrypted**: even plain text can contain secrets or instructions. Keep it
private, outside version control, and review scripts before importing. A
capability list does not install dependencies or configure MCP servers.
Inspection and two-file comparisons work offline; one-file diff reads the
live destination. `--json` returns a summary, not an export.

The installer version and Hermes image version are independent. Evidence for
activation and memory limits requires a supported, digest-pinned Hermes image
(1.0.8 or 1.1.1) and a matching native implementation. If the target
cannot supply that evidence, affected skills or memory files are blocked.
Check the preview before scheduling downtime, especially on newer images.
A missing native memory limit is not an unlimited allowance. Do not copy limits
from a different image, change adapter checksums or bypass a blocked write.
Use offline inspection while the destination adapter is being qualified.

The import preview distinguishes current, requested and expected activation.
A clean checkout with one release tag can supply the installer version;
otherwise it may be unknown. Version notices do not override compatibility
checks. Inspect the private package diff before individually confirming a
replacement. An incomplete diff is not consent. If every incoming file already
matches and only the destination has extra files, changing activation preserves
those files and the existing activity counters. Missing source components
leave destination files intact.

1. Run import from the **destination** checkout. Choose Migration or Clone.
   Clone skips the source `memories/USER.md` by default. Review whole-file
   replacements and skill activation changes. Destination-only skills stay.
   Installed or replaced skills start with zero activity counters.
2. Registered Hub changes, hidden package files on either side, ambiguous
   ownership and path collisions can block individual entries. Review other
   eligible items independently. **H** requests an optional handover file.
3. **P** prepares the selection. The installer saves a private pre-import
   snapshot in Setup and offers isolated reconstruction. This does not start
   a gateway or prove recovery. Check Velero separately, especially when
   evidence is unavailable or older than 24 hours. No automatic backup runs.
4. Confirm the destination namespace only when ready for downtime. After
   success run `./doctor.sh`, verify sign-in and start a new chat. Existing
   conversations are not migrated by this workflow.

**Interrupted import:** do not retry blindly or remove the journal, staging,
`.active` marker or retained snapshot. Inspect gateway replicas, helpers and
storage first. Use `persona import` with the exact retained pre-import file
for recovery review. Offline recovery can restore eligible replaced files,
not remove additions or roll back policy and counters. It leaves the gateway
stopped for manual reconciliation. Use [clean restore](#clean-restore) only
after verifying backup identity and accepting the wider data loss.

## Private session tokens

**Trusted LAN or behind a VPN only. Never enable on the public Internet.** A session token is a single
shared string. Anyone who can reach the Webapp and has that string can use the gateway without a password,
SSO or MFA. Disabling an OIDC account does not revoke the token. This is not a per-device login.

| Goal | Command | Gateway restart |
|---|---|---|
| Connect another client with the current token | `bash maintenance.sh session-token show` | No |
| Replace a potentially exposed token | `bash maintenance.sh session-token rotate`, then `show` in a private terminal | Yes |
| Revoke token access for all clients | `bash maintenance.sh session-token disable` | Yes |

**Recovery:** Verify that you can use the primary login without a token. Restore leaves token access off. See [rotation, revocation and recovery](#rotation-revocation-and-recovery).

Before enabling, check from outside the LAN/VPN that **all** routes to the gateway are blocked. Use HTTPS.
Require redaction of authorization headers and WebSocket URL query strings (including `?token=`) at the
Ingress, proxies, access logs and telemetry. Test with a harmless marker, never the real token. If unsure,
leave it off. Neither the installer nor a VPN prevents logging. Restrict Secret, exec and backup access.

### Adding the setting to an older installation

1. Use an installer release containing this feature, keeping your protected `.state/instance.json` and
   installation identity. No edit is needed to stay off: an absent `session_token_auth` is equivalent to
   `false`. New setups should also install the primary login first. Do not patch the Deployment or `.env`.
2. Verify a restorable backup, run `./doctor.sh` and `./maintenance.sh status`, and note the **running**
   image version. Upgrade unsupported images separately with tokens off. Check your client accepts a
   deployment session token. Use a private, unrecorded terminal and plan for a gateway restart.
3. In the existing checkout run the commands below. Replace `v1.0.6` with the running version and `PLAN`
   with the protected plan path printed by `plan`. Check the image digest is unchanged and review every
   other change before confirming. In `./configure.sh`, choose **Authentication / SSO → Session token (LAN/VPN only)**
   and answer `yes`. Alternatively seed `HERMES_SETUP_SESSION_TOKEN_AUTH=true ./configure.sh` or provide
   `{"session_token_auth": true}` via `./configure.sh --from answers.json`. These are boolean settings,
   not credentials. Use the same `--config` path throughout if not using the default.

```sh
./configure.sh
./maintenance.sh plan --version v1.0.6
./maintenance.sh upgrade PLAN
./doctor.sh
```

4. Use `./maintenance.sh session-token show` in a private terminal and save the token in a password manager.
   For a token-capable client, use the same HTTPS Webapp URL and select token authentication. Enter the
   token in the credential field, never in the server URL. On the private network, test your primary browser
   login and the client's HTTPS and WebSocket reconnect. Check anonymous access is refused and no credential
   is logged. After rotation or disablement confirm the previous credential fails on a fresh connection.

### Display the existing token

Enablement, upgrades and rotation do **not** print the credential. For an existing managed installation,
including one using OIDC, run `bash maintenance.sh session-token show` from the checkout. For a custom file,
use `./maintenance.sh --config PATH session-token show`. Check the target before typing `yes`.
This reads the active Secret without rotation, restart or a local lock file. It requires read access to
the managed resources and Secret. It refuses redirected streams, an unverified release or an unsettled rollout.
Use a private, unrecorded terminal: scrollback, screenshots or session recordings can reveal the token.
Never paste it in chat or issue reports. If verification fails, inspect `./doctor.sh` and `./maintenance.sh status`
instead of choosing an old Secret by name. `show-passwords` does not display session tokens.

### Rotation, revocation and recovery

`./maintenance.sh session-token rotate` issues a replacement. `./maintenance.sh session-token disable`
revokes access and saves the off state. Both require confirmation and interrupt the gateway. Use them on a
reconciled installation. If settings are pending, review and reconcile first. Saving `session_token_auth: false`
alone **does not revoke** a live credential: apply the reviewed plan. Re-enabling creates a fresh token.

The gateway mounts one immutable Secret read-only. `HERMES_DASHBOARD_SESSION_TOKEN` contains a `file:`
path, not its contents. Processes in the gateway can still read it. Normal upgrades retain the reference.
Retired Secrets and policies remain in Kubernetes; never roll back to one containing a revoked credential.
If rollout, verification or disclosure fails, restrict access, inspect the active policy, readiness and saved
settings before retrying. Do not assume rollback. Rotate if exposure is suspected. For emergency revocation,
block network access first. Use `plan` and `upgrade`, not `install.sh`, while tokens are enabled.

**Restore with token access disabled.** Installer backups exclude session-token Secrets. The regular
restore command also accepts otherwise compatible older backups captured with tokens enabled.
It checks the original policy and gateway before deletion. Archived token Secrets, inconsistent
references and conflicting replacement policies still block recovery. No new flag or prompt is needed.
The existing irreversible replacement confirmation still applies.

The restore uses the original primary login (native or OIDC) and a token-free policy and deployment.
It saves the disabled setting (an omitted `session_token_auth` means `false`) and checks the stopped
gateway before resuming the recorded replica count. A previously stopped gateway stays stopped.
Inactive historical policy records are not credentials; never roll back to an old token policy.

Check `./maintenance.sh status`, run `./doctor.sh` on a running gateway and test primary login and
application data. Reconnect clients using primary login. If the private network boundary is still
verified, enable session-token access separately to issue a fresh token. No token is generated by
restore. External snapshots and user files may still contain credentials; protect them accordingly.

## Maintenance overview

v0.3.5 ships a bounded single-PVC maintenance workflow, not blanket acceptance of
all MS3 scenarios. The v0.3.5 repairs have passed live cold/online clean restore
and a v1.0.2-to-v1.0.3 upgrade. See [QA report](../steering/MAINTENANCE_QA.md) for the exact
source/test scope and remaining limits before changing an installation.

## Example: list recovery points (read-only)

```sh
./maintenance.sh backup list
```

Example output from the CLI renderer with synthetic backup records:

```text
Context: default  Namespace: example-lab  Times: UTC
NAME       CREATED               MODE    CONSISTENCY       STATUS     VOLUMES  PROCESSED SIZE  EXPIRES               NOTE         WARN  ERROR
---------  --------------------  ------  ----------------  ---------  -------  --------------  --------------------  -----------  ----  -----
example-b  2026-01-02T10:00:00Z  online  dirty/unverified  Completed      1/1         1.0 MiB  2026-02-01T10:00:00Z  pre-upgrade     -      -
example-a  2026-01-01T10:00:00Z  online  dirty/unverified  Completed      1/1         1.0 MiB  2026-01-31T10:00:00Z                  -      -
Size: reported volume-data bytes processed; not physical/deduplicated usage or reclaimable space. Completed is not a recovery test.
WARN/ERROR: - = not reported by Velero; 0 = reported zero.
```

The newest recovery point is first. `NOTE` is empty if no note was supplied; `--note pre-upgrade` sets it at creation. `1/1` is volume-backup evidence, not proof of a successful restore. Both example backups are online, so their consistency is `dirty/unverified` even though their status is `Completed`.

## Supported storage

One home PVC mounts at `/opt/data`; `/opt/data/workspace` is an ordinary directory.
Earlier deployments: see [guide](../archive/bevore_v0.3.0_deployment.md).

Fresh single-PVC setup and full cold archive restore passed destructive live tests.
Archiving all source data before FSB avoids Kopia cache-marker omission without
changing source markers. Only the documented full-archive recovery format is supported.

## Commands

Run as the operator with existing Kubernetes permissions, without sudo:

```bash
./maintenance.sh --help
./maintenance.sh release check
./maintenance.sh status
./maintenance.sh restart
./maintenance.sh plan
./maintenance.sh plan --latest-stable
./maintenance.sh plan --version v1.0.3
./maintenance.sh upgrade PLAN
./maintenance.sh backup create --online   # Non-interrupting best-effort capture; consistency warning
./maintenance.sh backup create --offline
./maintenance.sh backup list
./maintenance.sh backup delete BACKUP
./maintenance.sh restore BACKUP --accept-data-loss
./maintenance.sh show-passwords
./maintenance.sh rotate-passwords --prompt
```

Each subcommand provides `--help`. A nondefault protected configuration can be
selected with `./maintenance.sh --config /absolute/path/instance.json COMMAND`.
The saved local/SSH connection, context, namespace and installation identity select
the target. Commands do not perform sudo escalation or configure shared infrastructure.
`render` is intentionally unsupported.

## Inspection and application lifecycle

- `release check` queries the public GitHub release list for this installer repository,
  not container images. It shows the latest stable and the highest published RC newer than stable. It does not fetch or modify the checkout.
- `bash maintenance.sh release switch` lists published stable and RC tags. In a terminal, choose a number or exact tag; Enter cancels. Without a terminal it only lists. `bash maintenance.sh release switch --release v0.4.0-rc.1` selects that exact tag, including an older RC. The command refuses tracked changes and untracked files, never stashes or forces, and switches the installer to detached HEAD. It does not deploy or upgrade Hermes. After selecting an older release, only commands shipped with that release are available.
- Existing scripts can still use `check-release` and `switch-release` as compatibility aliases.
- `status` reports saved selections and observed Deployment, image and PVC state.
  Registration acknowledgment and platform-resolution metadata are not running
  settings and must not be reported as pending runtime changes. Use doctor for detail.
- `restart` requires interactive target confirmation and restarts only the owned
  gateway; it does not apply pending configuration or upgrade images.
- `plan` selects the installer-tested baseline; `--latest-stable` and `--version`
  select stable 1.x application releases. These flags are mutually exclusive.
  Downgrades are rejected. No-op plans do not create an artifact.
- Plans are new mode-0600 JSON files alongside the saved configuration, or at
  `--output PATH`. They contain non-secret reviewed settings, resource revision
  bindings, renderer checks and an integrity checksum. A checksum is not a signature;
  protect plans against unauthorized edits. Nonbaseline image compatibility requires
  review and is not established by registry availability.
- `upgrade PLAN` revalidates the planned target and relevant live revisions, confirms
  changes and the full-backup prerequisite, applies planned owned changes and verifies
  rollout/authentication before persisting settings. Cluster changes and local state
  persistence are not atomic. A failure can require manual reconciliation; no automatic
  rollback or data restore is promised. Retained policies and credentials are not deleted.

## Velero integration

The implementation currently supports Velero **1.19.x**, a ready node-agent, one
Available default BackupStorageLocation, and one `local-path` home PVC. It does not
install/reconfigure Velero or change shared repository policies. Only the documented
single-home full-archive recovery format is supported.

### Full cold capture

`backup create --offline` stops writers after confirmation. A neutral helper mounts
home read-only and stages a complete tar payload in a separate disk-backed emptyDir.
Only the payload volume is opted into Velero FSB. `CACHEDIR.TAG` and `.kopiaignore`
inside that archive cannot cause Kopia to omit their directory contents.

- Format: `single-home-tar-v1`.
- The helper reserves/limits ephemeral storage to the configured home capacity.
  The node needs this additional space. Archive overhead and expanded sparse files
  can exceed available staging capacity; checks fail rather than omit data.
- Capture records archive SHA256 and a complete tree digest covering file bytes,
  relative paths, hardlinks, symlinks, ownership, permissions, nanosecond mtime and
  supported xattrs. Unsupported special files/metadata fail closed. No filenames,
  contents or attribute values are printed.
- Temporary storage contains sensitive data and is removed with the helper after
  capture. Original application replicas are restored. No passwords/keys rotate.
- Velero may queue behind shared backups: downtime includes queue time. Progress
  and bounded waiting do not cancel the operation on timeout or lost SSH. Do not
  resume writers while capture remains active; inspect the exact operation first.

### Non-interrupting capture

**Behavior since v0.3.4:** `backup create --online` makes one bounded
best-effort archive through a separate read-only-source helper. No extra opt-in flag
is required. It never pauses, stops or restarts the application. A blank-line-separated
warning precedes the explicit namespace confirmation.

Sockets/devices and disappearing or replaced entries can be omitted. Concurrently
changing regular files are copied as observed; no database or point-in-time consistency
is promised. Hardlinks become independent captured files in online mode and are
reported as changes. Offline capture preserves hardlinks and strict file/source
checks; v0.3.5 cold-capture repairs exclude only stale Unix sockets with recorded
provenance. Device/unknown types remain errors.

Online backups are always marked `dirty/unverified`, even with zero detected issues.
Omission/change counts are persisted with backup metadata. A private mode-0600
`capture-report.json` accompanies the payload, and the same report is embedded in the
archive PAX metadata. Detailed evidence is bounded to 100 issue records with truncated
paths explicitly marked; aggregate counts remain available. No paths or contents are
printed in the public summary. The staging budget accounts for temporary file spooling.

Checksums and the tree digest describe actual captured archive content, not a fictional
consistent source snapshot. Restore accepts this declared provenance, warns about
consistency before destructive confirmation, and still verifies archive integrity,
safe extraction and the captured tree. Read/storage/transport errors, insufficient
capacity and invalid archives remain failures. Keep a verified cold recovery point.

The repaired implementation passes real filesystem tests and live online capture/
clean restore (63,808 captured entries verified). Earlier versions were refused
when Velero added an archival controller Pod that was absent from recorded inventory.
The current repair records/validates these identities and restores only approved
data resources; older archives without sufficient identity evidence remain refused.

Online initial selection excludes controller Pods, but Velero additional-item actions
can archive them. The repaired inventory accounts for these archival-only Pods. An
immutable per-operation resource-filter ConfigMap selects exact data resources during
restore, excluding archival workloads while retaining the gated neutral helper.
These operation records remain as evidence; global Velero policy is not changed.
The helper is removed
on failures/interrupts; an interrupted capture is unverified. API unavailability or
process death can leave helper cleanup to the operator.

### Listing and deletion

`backup list` filters installation identity and prints one row per backup. Processed
size is archive-data bytes, not compressed/deduplicated physical usage. Missing
metrics remain unknown. Completed does not by itself mean restore-tested.

`backup delete BACKUP [BACKUP ...]` preflights every exact name against the saved installation before any deletion. Duplicate names are rejected. By default, type the displayed space-separated names once; `--force` skips **only** this prompt. Each Velero deletion is submitted and verified in order. A batch is not atomic: on a failure, inspect the reported completed, current and unattempted names before retrying. It does not delete the live home PVC or promise immediate storage reclamation.

```sh
# Substitute the exact namespace from the saved installation; mismatch refuses the operation.
./maintenance.sh backup create --online --confirm-namespace example-lab
# --offline accepts the same confirmation, but stops writers during capture.
# Irreversible: explicit names only. Do not pipe a list of all backups into this command.
./maintenance.sh backup delete --force backup-one backup-two backup-three
```

Add `--note "skill testing"` or `--note pre-upgrade` to a new backup to show its purpose in the `NOTE` column of `backup list`. Without `--note`, an interactive terminal asks once for a note; press Enter for an empty cell. Noninteractive runs do not prompt and leave it blank. Notes are visible backup metadata; never put secrets in them.

For online or offline capture, add `--ttl 365d` to retain **this new backup** for 365 days. Positive whole days or hours are accepted. Omit the option for the existing 30-day default. Expiration makes the recovery point eligible for Velero garbage collection; it does not change older backups, schedules, or cluster defaults.

Without `--confirm-namespace`, creation still requires the interactive namespace confirmation. These flags neither schedule the command nor change restore confirmation.

### Diagnosing backup failures

After confirmation, before stopping a running gateway, offline backup mounts home read-only
in a temporary inventory Pod. It counts up to 1,000,000 entries (including directories,
links and sockets) and estimates staging bytes, counting hardlinked data once. The helper
is removed and the target rechecked before scale-down. Estimates can change: PAX metadata,
concurrent writes, online spool space and node capacity still matter. The hard write limit
remains the configured staging size. Capture and restore helpers have a 4 GiB memory ceiling;
check node headroom and namespace quotas. Entry count alone does not guarantee a fit.

Before Velero submission there are no per-backup Velero logs. Check the reported inventory,
capacity, access or source error and confirm helper cleanup and gateway state before retrying.
After submission, use the printed `velero backup describe` and `velero backup logs` commands
with the saved context and Velero namespace. A lost response does not prove acceptance;
logs may not be available until completion. Treat log contents as private. Never resume writers
while capture status is uncertain. Use an installer supporting the larger inventory for restore;
older clients reject archives above 100,000 entries.

### Clean restore

If the backup used [session-token access](#rotation-revocation-and-recovery), the restored gateway
uses primary login only. Ensure you have access to the private console or identity provider before
confirming destructive replacement. Use the same command and the existing target confirmation.

- **Native login:** The name is preserved, not the password. Use a private, unrecorded terminal
  (no pipes or redirection). The saved public URL must match the backup; restore will not send a
  new password to a different archived origin. The restore excludes managed native login Secrets,
  generates a new random password and signing key, and mounts the new credentials before startup.
  A running restore checks that anonymous access is refused and verifies password login and the
  resulting session over HTTPS. A stopped gateway stays stopped: only configuration and credential
  metadata can be checked until you start it. The password appears **once** after verification.
  Save it immediately in a password manager. Sign in again; do not rely on an old browser session.
- **OIDC:** No native password is issued. Verify the redirect and complete a browser login with
  your identity provider. This procedure does not revoke sessions at the identity provider.
- **Lost terminal or interrupted restore:** Check the deployment, recovery lock and restore status
  first. Never repeat a destructive restore just to see a password. After successful recovery,
  `show-passwords` cannot retrieve it. On a running gateway with a [supported image](#credentials),
  use `./maintenance.sh rotate-passwords --prompt`. Otherwise operator-assisted credential recovery
  is required; do not roll back to archived login Secrets. Protect backups as sensitive data:
  the home archive and historical resources may contain keys or other application credentials.

`restore BACKUP --accept-data-loss` validates resource metadata, identity, inventory,
snapshot association and supported format before deletion. Resource archive download
uses certificate-validated HTTPS matching the selected BSL endpoint. It rejects
unknown/unowned objects and active overlapping operations, including wildcard-scoped
Velero backups. A new home claim replaces populated storage; the namespace identity
is retained. The restored home PVC binding is cleared for dynamic provisioning.

A fail-closed init gate prevents application startup while Velero restores the payload.
The archive checksum and member graph are checked, extraction is restricted to an
empty fresh claim, and the complete restored tree is verified before writers start.
This preserves tagged caches and the addon environment instead of rebuilding them.
Expected missing archived-PV warnings are accepted only after checking exact warning
contents against the intentionally omitted source PV; unknown warnings still fail.

Payload pack/extract operations have a bounded 600-second subprocess timeout. Failed
restores retain a recovery lock and leave writers stopped; no automatic rollback,
backup substitution or retry is performed. Metadata/provenance checks before deletion
are **not independent pre-delete payload verification**: full blob/tree checks occur
after destructive replacement and before application startup. Preserve another recovery
point until operator acceptance.

## Credentials

The following password commands are separate from [session-token management](#private-session-tokens).

`show-passwords` prints non-secret OIDC registration guidance. In native mode it
requires private terminal confirmation and explains that stored passwords are hash-only
and unrecoverable. It does not reveal signing keys, provider credentials or private keys.

Native password rotation is restricted to the tested v1.0.2 image digest. Default `--prompt` uses hidden
double entry; `--generate` reveals once after success; `--from-env` consumes
`HERMES_SETUP_NEW_PASSWORD` without printing/inheriting it into cluster subprocesses.
Modes are mutually exclusive. Immutable old revisions and signing material are retained;
failures require guarded recovery, not automatic rollback.

All three modes passed real native login checks on v1.0.2. A session created before
rotation was rejected with HTTP 401 afterward in that test; this is not a universal
session-revocation guarantee for other images/providers. The fresh single-PVC instance
resolved v1.0.3 and runs OIDC; native rotation is not claimed verified on that version.

## Validation and remaining acceptance

An earlier live cold capture contained **61,725 entries**. A complete destructive CLI
restore subsequently returned **exit 0** without manual intervention. Its archive/tree
hashes matched before startup. Post-start checks verified cached fixture bytes, hidden
files, hardlinks, symlinks, user xattrs and addon binaries. Doctor returned **29 OK,
0 WARN, 0 FAIL, 3 SKIP**; exactly one PVC is Bound and no recovery lock/helper remains.
That earlier checkpoint used synthetic non-secret recovery fixtures; it is historical
evidence, separate from the current QA report.

Live testing also covered release/status/OIDC guidance, restart, backup listing/deletion
and no-op plans.

The real plan/upgrade path also applied and reversed a skill-approval change on the
same v1.0.3 digest; final doctor confirmed approval true. This does not prove a
cross-version upgrade.
The subsequent v0.3.5 QA run additionally verified cold restore (63,802 entries),
online restore (63,808 entries), automatic recovery after a real injected cold-capture
failure, Ansible policy changes in both directions, all native rotation modes on
v1.0.2, and a real upgrade to v1.0.3 followed by native login. Original OIDC operation
was restored afterward. Browser/MFA, user-data acceptance and the documented
best-effort/pre-delete-verification limits remain explicit in the QA report.
