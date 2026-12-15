---
name: tbo-backup-recovery-verification
description: "Use when checking backups or testing recoverability."
version: 0.1.0
platforms: [linux, macos, windows]
---
# Verify recoverability, not just successful backup jobs

Use for backup assessments, recovery preparation and authorized restore tests of
files, databases, machines, volumes, applications or service exports. Adapt checks
to the data and recovery goal; do not assume any particular backup product,
archive format or storage layout. Seeding this skill installs nothing and creates
no jobs or backups.

## Work within the existing mandate

Reuse the established target, scope and authorization. Proceed independently with
necessary steps inside that mandate; do not ask for approval again for each read,
extraction or verification. Existing change-safety and access rules still apply.
Pause only the affected action when newly discovered conditions materially expand
scope, risk or side effects, and continue independent checks that remain authorized.
Do not treat this skill as a second generic approval gate.

For "check our backups", inspect permitted existing metadata and evidence without
waiting for a restore mandate. For an explicitly authorized restore into a named
test environment, carry out the agreed workflow and its necessary checks. Ask a
focused question when the destination unexpectedly contains data, additional
production services must stop, access must expand or another environment would be
affected. A missing recovery objective does not prevent useful checks: measure
what can be measured, but do not claim an unspecified objective was met.

Use `tbo-linux-change-safety` for managed-target change control, `tbo-linux-triage`
and general debugging for root-cause investigation, and
`tbo-security-standards-verification` for normative assessments. Do not duplicate
those workflows. This skill supplies recovery-specific tests and honest evidence.

## 1. Identify the recovery outcome

Determine what must be restored and what must work afterward. Use the incident or
request to bound the scenario: accidental deletion, host loss, site loss or a
compromised environment require different evidence. Record any agreed recovery
point objective (acceptable data loss) and recovery time objective (acceptable
outage), including where measurement starts and ends.

Scale the work to the request. A single-file recovery does not require a complete
site-disaster exercise. If the task is only a backup health review, report that
scope rather than refusing because end-to-end recovery is outside the mandate.

## 2. Trace the required recovery chain

Identify the necessary data, configuration, identities, encryption keys, software
versions, catalogs and external services. Determine whether they remain reachable
under the relevant failure scenario; credentials stored only on the failed system
are not an independent recovery path. Check dependencies between full/incremental
backups or logs where applicable. Inspect access and key availability without
exposing secret values or dumping application data.

Intentionally excluded or reproducible data can be acceptable if reconstruction
is feasible within the agreed outcome. Do not promise universal completeness:
compare the actual recovery scope with what the user needs.

## 3. Examine a concrete recovery point

Use authorized `read_file`, `search_files`, bounded `terminal` commands or the
backup system's API. Consult version-specific vendor documentation with
`web_extract` when selection or consistency behavior is unclear. Record:

- Recovery point identifier, source, capture time, completion state and retention.
- Selection rules, exclusions and available inventories; hidden ignore/cache rules
  or missing volumes may matter even when the job reports success.
- Consistency contract: file copy, crash-consistent snapshot, application-consistent
  capture or logical export. Checksums do not prove application consistency.
- Available integrity checks, dependencies and access/decryption evidence.
- Storage location, protection and failure-domain limits relevant to the request.

Distinguish unavailable metadata from zero errors or empty contents. Do not change
retention, immutability or global backup policies to make a check pass. Avoid
expensive full reads when a narrower check answers the question; disclose what a
sample does and does not establish.

## 4. Choose and perform proportionate checks

Use the least intrusive checks that answer the authorized question. Metadata
inspection, integrity verification and isolated restoration prove different things.
If restoration is not authorized, complete the permitted assessment and identify
a restore as the next evidence gap, not as a reason to block all progress.

For an authorized restore, confirm the selected point and destination still match
the mandate, check capacity and tool/version compatibility, and preserve the source
backup. Prefer an isolated destination when it answers the question. Account for
sensitive restored data and application side effects such as mail, webhooks,
schedulers or connections to production systems; apply the agreed isolation before
starting restored services. Resolve newly uncovered consequential side effects
rather than silently triggering them.

Execute the native restore procedure and capture sanitized operation IDs, timing,
status and errors. A timeout is an unknown outcome: inspect the original operation
before retrying. Do not overwrite populated targets, stop unrelated writers or
expand the restore boundary without the required authorization. These are concrete
scope changes, not grounds for repeatedly reconfirming the already approved plan.

## 5. Verify the recovered result

Select independent checks appropriate to the system:

| Recovery target | Useful evidence |
| --- | --- |
| Files | Expected inventory, content or trusted hashes, relevant permissions/ownership, links and metadata; document omissions and sampling. |
| Database | Native recovery/integrity results, required log replay, expected data relationships and representative queries. File hashes alone are insufficient. |
| Machine or application | Boot/startup plus required configuration, dependency connectivity and representative application operations. |
| Volume or object store | Expected data/objects and relevant versions/metadata; restore API success alone does not establish application usability. |
| Service export | Supported import path, expected entities/relationships and explicit limits for excluded identities, attachments or configuration. |

Measure elapsed recovery stages and the recovered data point. Compare with agreed
objectives only when the measurement covers their defined scope. A same-host test
does not prove recovery after host loss, and an isolated restore does not prove a
production cutover. A successful current backup does not validate all older points.
Keep technical results separate from any required operator business-data acceptance.

## 6. Report evidence and finish the authorized work

Report the highest supported evidence level with its scope, not an automatic ladder:

- **Configured:** a backup mechanism is set up.
- **Present:** a specific recovery point was located.
- **Readable/checked:** the stated integrity or content checks succeeded.
- **Restored:** an actual restore completed and its recovered result was checked.
- **Functionally confirmed:** the required application or business operation passed.

No level follows merely from the previous one. State failed and unperformed checks,
measured duration/data age, consistency limits and the next useful action. Unknown
objectives mean no objective verdict, not that the whole assessment failed.

Clean up only task-owned test artifacts within the agreed scope after retaining
necessary evidence. Preserve unrelated work and source recovery points; deleting
backups requires its own authority. Report cleanup independently from test success,
including any remaining resources, access exposure or cost. A failed restore still
provides useful evidence and must not be hidden by a successful cleanup.

## Verification examples

- A completed backup with no authorized restore: finish the inventory/integrity
  assessment and explicitly leave recovery untested; do not block the review.
- An authorized isolated database restore: execute its normal steps without new
  approval prompts, verify native recovery and representative queries, then report
  timings and permitted cleanup.
- The supposed empty destination contains unrelated data: pause replacement, retain
  the data and continue safe source checks while requesting a destination decision.
- No recovery-time target was supplied: report the measured interval and its bounds,
  not an invented pass/fail target.

These are procedural examples, not evidence that a real recovery test has run.
