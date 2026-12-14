---
name: tbo-linux-change-safety
description: Bound and verify manual or fleet Linux changes.
version: 0.1.0
author: Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [linux, authorization, recovery]
---

# Managed Linux change control

Use for a proposed manual change or operator-requested automation job on named managed Linux targets. Reuse triage evidence or the operator's rationale for planned work. Scheduled investigation is report-only. Routine, requested work inside the active agent workspace is not a managed-host change. Cluster access, Secrets, storage and availability need separate scope; this distinction is not an exemption.

## Prepare → confirm → execute → record

1. Establish the exact target identity, action or controller template/revision, inventory and **resolved host list** after limits. Identify the canary, stop conditions, expected effect, downtime/reboot, verification and rollback boundary. Use the existing workspace `tbo-prefs/tbo-linux-change-safety/changes.md` if present to find record and recovery owners; it is a routing hint, not permission, backup evidence or job history. Ask if ownership or routing is unknown.
2. For each target distinguish configuration recovery, application data and external storage. State recovery point/age, coverage, restore-test evidence, who can initiate recovery, potential loss, and which reversals need fresh approval. Mark missing and unverified evidence distinctly. Preserve mandatory site safeguards. For manual work require a suitable backup or, **only where policy permits**, specific operator acceptance of the stated no-backup risk. An automation job can use its documented recovery arrangement, not the mere existence of a template.
3. Obtain attributable, per-change confirmation from the operator or authorized deputy against that proposal; a prior yes or broad group request is insufficient. Verify identities, effective limit and preconditions again immediately before writing. Stop on drift; ask again rather than expanding scope. Never treat check mode as authority or a side-effect boundary.
4. For a required target-local backup verify free space on `/` and `/srv/backup` (stop if either below 10% or capacity insufficient). Use a root-owned `0700` backup directory, restrictive files, one change identifier and an application-consistent method. Check ownership, integrity, contents and recovery limits before mutation. Keep secrets out of logs. Apply only the approved change; verify the canary's actual service and application behavior before proceeding with the approved fleet.
5. Capture the controller run ID on launch. **Timeout is unknown, not failure.** Query controller history (e.g. Ascender) for the original request by time, job, revision, requester and scope. If no unique match, record dispatch as unverified, stop and do not relaunch. Reconcile each approved host with the observed run, including failed, skipped, missing or unexpected hosts. Stop on mismatch. A successful job recap is not independent health evidence.
6. Verify actual change state, service/application behavior and audit on every affected target. On failure stop rollout and use only the authorized recovery path; verify restored content, modes, security labels and health, recording any remaining impact. Preserve mandatory host audit (including `/CHANGES.md`, root:root `0600` where required); append the change or rollback, not every automation task. Keep manual history distinct from controller-native evidence. For **each** operation record the approval scope, recovery evidence/gaps, result, run ID or change-record link and unresolved outcomes in the agent worklog.

## Verification — approval examples (tabletop only)

- **Manual:** request to reload a service on `node-a`. File backup is verified; database and external storage are not covered. Present expected interruption, config-only restore owner and application check. “Investigate” is not approval. An explicit approval for that reload cannot authorize a restart on `node-b` or a database restore.
- **Fleet:** proposed job `config-check` revision `r1`, limit resolves to `node-a,node-b`, canary `node-a`. If the list gains `node-c`, stop before launch. If the confirmed launch times out, reconcile first; an ambiguous match means **zero retries**. If the original run shows `node-a` successful and `node-b` missing, record partial/unverified, not fleet success.

[Source credit and license](references/NOTICE.md).
