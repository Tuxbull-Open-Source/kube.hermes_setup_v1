---
name: tbo-backup-recovery-verification
description: "Use when checking backups or testing recoverability."
version: 0.1.0
platforms: [linux, macos, windows]
---
# Verify recoverability, not just successful backup jobs

Match the evidence to the requested recovery, from one file to an entire service. Checking existing backups does not authorize a restore. Use the existing mandate without reconfirming each permitted step. Keep change approvals, root-cause analysis and compliance assessments separate.

## Define the outcome

Identify what must work after deletion, host or site loss, or compromise. Record agreed data-loss and downtime limits, including measurement boundaries. Without objectives, report observations rather than inventing a pass threshold.

Trace data, configuration, identities, keys, versions, catalogs, dependencies, incremental chains and logs. Would they survive this failure? Credentials available only on the failed host are insufficient. Accept exclusions only when reconstruction fits the required outcome. Verify access without exposing secrets or application data.

For coverage gaps, shared storage or retention changes, use [coverage and expiry checks](references/recovery-coverage.md). For latency, use `tbo-linux-triage`.

## Check a specific recovery point

Use authorized metadata and bounded reads. Consult version-specific vendor guidance for unclear selection or consistency behavior. Record:

- Source, point ID, capture time, completion and retention.
- Selection rules, inventories, exclusions, hidden filters and missing volumes.
- File copy, crash-consistent snapshot, application-consistent capture or logical export. Checksums cannot establish application consistency.
- Integrity results, dependency availability, decryption evidence, storage protection and shared failure domains.

Missing metadata means unknown, not zero errors. Prefer targeted checks to costly full reads and state sampling limits. Never change retention, immutability or global policy to pass a check.

## Restore only within scope

Confirm the selected point, destination, capacity and tool compatibility. Preserve the source. Prefer isolation and protect restored data. Contain mail, webhooks, schedulers and production connections before starting services.

Pause affected steps for unexpected destination data, additional outages, expanded access or new side effects. Preserve unrelated writers and continue independent authorized checks while seeking a decision. Never overwrite populated targets without specific authority.

Use the native recovery procedure. Capture sanitized operation IDs, timing, status and errors. On timeout reconcile the original operation before considering a retry.

## Verify the result independently

| Recovery target | Useful evidence |
| --- | --- |
| Files | Expected inventory, content or trusted hashes, relevant permissions/ownership, links and metadata; document omissions and sampling. |
| Database | Native recovery/integrity results, required log replay, expected data relationships and representative queries. File hashes alone are insufficient. |
| Machine or application | Boot/startup plus required configuration, dependency connectivity and representative application operations. |
| Volume or object store | Expected data/objects and relevant versions/metadata; restore API success alone does not establish application usability. |
| Service export | Supported import path, expected entities/relationships and explicit limits for excluded identities, attachments or configuration. |

Measure elapsed stages and recovered data age against objectives only within their defined boundaries. Same-host tests do not establish host-loss recovery, isolated tests do not prove production cutover and one point cannot validate others. Distinguish technical success from business acceptance.

## Report what the evidence supports

- **Configured:** a backup mechanism is set up.
- **Present:** a specific recovery point was located.
- **Readable/checked:** the stated integrity or content checks succeeded.
- **Restored:** an actual restore completed and its recovered result was checked.
- **Functionally confirmed:** the required application or business operation passed.

No level implies the next. State failures, untested steps, timing, consistency limits and next check. Retain necessary evidence. Clean up only authorized task-owned artifacts; deleting source backups requires separate authority. Report cleanup, remaining resources, exposure and costs separately from restore success.

## Verification examples

- Completed job, no restore mandate: finish permitted checks; recovery remains untested.
- Approved isolated database restore: verify native recovery and representative queries, then report timing and cleanup.
- Unexpected data at the destination: preserve it, pause replacement and continue safe source checks.
