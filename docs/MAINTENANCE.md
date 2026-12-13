# Maintenance — v0.3.4

v0.3.4 ships a bounded single-PVC maintenance workflow, not blanket acceptance of
all MS3 scenarios. Cold capture/clean restore is live-verified; successful online
recovery and cross-version upgrades remain unverified. Review the limits below
before changing an installation.

## Supported storage

One home PVC mounts at `/opt/data`; `/opt/data/workspace` is an ordinary directory.
Earlier deployments: see [guide](bevore_v0.3.0_deployment.md).

Fresh single-PVC setup and full cold archive restore passed destructive live tests.
Archiving all source data before FSB avoids Kopia cache-marker omission without
changing source markers. Only the documented full-archive recovery format is supported.

## Commands

Run as the operator with existing Kubernetes permissions, without sudo:

```bash
./maintenance.sh --help
./maintenance.sh check-release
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

- `check-release` queries the public GitHub release list for this installer repository,
  not container images. It reports each newer stable release's changelog and a
  quoted Git alignment hint. It does not fetch or modify the checkout. Preserve dirty
  work before executing a hint. Unknown/incomplete information is not up-to-date proof.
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
reported as changes. Offline capture remains strict and preserves hardlinks.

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

The new behavior passes real filesystem socket/change/restore tests and simulated
cluster-flow tests. A live online capture/restore with this implementation remains
unverified; earlier live tests exercised the old strict refusal path only.

Online resource selection excludes controller-owned Pods/ReplicaSets while retaining
the owned application configuration and neutral payload helper. The helper is removed
on failures/interrupts; an interrupted capture is unverified. API unavailability or
process death can leave helper cleanup to the operator.

### Listing and deletion

`backup list` filters installation identity and prints one row per backup. Processed
size is archive-data bytes, not compressed/deduplicated physical usage. Missing
metrics remain unknown. Completed does not by itself mean restore-tested.

`backup delete BACKUP` requires one exact terminal backup name and confirmation,
submits Velero deletion and verifies absence. It does not delete the live home PVC or promise
immediate storage reclamation.

### Clean restore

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

`show-passwords` prints non-secret OIDC registration guidance. In native mode it
requires private terminal confirmation and explains that stored passwords are hash-only
and unrecoverable. It does not reveal signing keys, provider credentials or private keys.

Rotation is restricted to the tested v1.0.2 image digest. Default `--prompt` uses hidden
double entry; `--generate` reveals once after success; `--from-env` consumes
`HERMES_SETUP_NEW_PASSWORD` without printing/inheriting it into cluster subprocesses.
Modes are mutually exclusive. Immutable old revisions and signing material are retained;
failures require guarded recovery, not automatic rollback.

All three modes passed real native login checks on v1.0.2. A session created before
rotation was rejected with HTTP 401 afterward in that test; this is not a universal
session-revocation guarantee for other images/providers. The fresh single-PVC instance
resolved v1.0.3 and runs OIDC; native rotation is not claimed verified on that version.

## Validation and remaining acceptance

The latest live cold capture contained **61,725 entries**. A complete destructive CLI
restore subsequently returned **exit 0** without manual intervention. Its archive/tree
hashes matched before startup. Post-start checks verified cached fixture bytes, hidden
files, hardlinks, symlinks, user xattrs and addon binaries. Doctor returned **29 OK,
0 WARN, 0 FAIL, 3 SKIP**; exactly one PVC is Bound and no recovery lock/helper remains.
The hidden `.ms3-full-restore-proof` workspace fixture is retained for repeat QA and is
part of this test backup; it contains synthetic non-secret data only.

Live testing also covered release/status/OIDC guidance, restart, backup listing/deletion
and no-op plans.

The real plan/upgrade path also applied and reversed a skill-approval change on the
same v1.0.3 digest; final doctor confirmed approval true. This does not prove a
cross-version upgrade.
Successful online capture/restore and cross-version upgrade/failure acceptance remain
unverified and outside the release's verified scope. These limits prevent an
unqualified claim that all MS3 scenarios are accepted.
