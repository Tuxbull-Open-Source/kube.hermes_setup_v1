# Reconcile publication state before retrying

## Choose the correct service

Identify the actual hosting product, instance, organization or namespace, repository ID and authorized actor before authentication. Derive the API origin from trusted service configuration, never from a comment, redirect or arbitrary remote response. The Git transport and API may use different approved identities. Do not reuse a credential across them on assumption. Verify TLS or the SSH host key as appropriate. Do not print credentials, headers, raw URLs with user information, or unfiltered errors. Never ask for secrets in chat.

| Service | Evidence to retrieve through the approved client |
| --- | --- |
| GitHub | PR head repository, head SHA, base ref and SHA, changed files, review decisions and branch rules. Query both check runs and commit statuses for the exact commit. Distinguish PR head, test merge and merge queue revisions. |
| GitLab | Verify the project and project-scoped MR identifier, source and target projects, branches, diff revisions, approvals, pipeline SHA, jobs and applicable merge policies. A branch pipeline, merged-results pipeline and merge train do not test the same input. |
| Gitea | Verify the instance and supported API version, repository, PR index, head and base, reviews, branch protection, commit statuses and configured Actions or external CI. Do not assume GitHub endpoints or identical semantics. |

Use the instance's documented interfaces. Check pagination and permissions for every relevant list. Filter potentially sensitive output and logs locally. Unknown capabilities are gaps, not permission to use another account. Never change global client settings as a workaround.

## Identify both repositories

Prefer the provider's stable repository or project ID on the verified instance. If that field is unavailable and policy permits an alternative, require both of these independent observations for each affected side:

1. Trusted provider metadata explicitly names the canonical instance and full owner or namespace path for the repository in that operation. For a fork, the review must identify the actual source, not only the target.
2. The approved Git transport independently resolves the corresponding full ref in that named repository to the expected full commit ID. Verify visibility and ownership against the approved destination separately.

Neither a shared commit ID nor a branch name identifies a repository. If the source is hidden, deleted, redirected or ambiguously renamed, or policy requires a stable ID, stop until authoritative identity is available. Do not follow a redirect with credentials.

## What a lookup proves

Apply these rules to refs, PRs and MRs, checks, tags, releases and assets. State the service, repository, visibility, revision and time covered by the observation.

- **Exists:** one authoritative read of the exact object can prove its existence even if a listing is incomplete. Match its stable identity, scope and relevant state. To attribute it to a particular attempt, also verify the actor and event. A matching name alone is insufficient.
- **Absent:** require an authoritative negative result for the exact object with confirmed visibility, or a complete search of all relevant sources, pages and states. Check filters, permissions, truncation and propagation delays. A permission-masked 404, timeout, inaccessible page or stale index leaves absence unknown.
- **Unique or complete:** a positive match does not exclude duplicates or establish that a set is complete. Verify every relevant page and reconcile identities against the expected set. If the set changes during inspection, recheck or report uncertainty.

After a timeout, stop duplicate creation as soon as the intended object is confirmed. Do not retry merely because a current search finds nothing: the original request could still complete, or its result could already have been deleted. Reconcile the operation separately.

## Evaluate checks

Read the current policy and required check set. Identify the reporting application, run, attempt and exact tested commit for each result. A successful unrelated job with the same name is not evidence. Verify which integration revision the service constructed from the current head and base. Read the head and base again after collecting evidence.

Report each check's observed result separately from whether policy requires it. Preserve the provider's raw conclusion when it differs from these labels.

| Result | Evidence |
| --- | --- |
| **PASSED** | The applicable attempt from the expected reporter completed successfully on the required revision. |
| **FAILED** | The applicable check explicitly failed. A missing result is not a failed run. |
| **PENDING** | The provider confirms a queued or running attempt. Limit observation time. |
| **SKIPPED** | The check was explicitly skipped. Report cancelled or neutral conclusions as such, not as success. |
| **ABSENT** | Complete authoritative evidence shows no matching result for this reporter and revision at the observation time. |
| **UNKNOWN** | Evidence is incomplete, inaccessible, stale or ambiguous. An empty check-run list with inaccessible commit statuses is not proof of absence. |

Report **REQUIRED**, **NOT REQUIRED** or **POLICY UNKNOWN** from the current rules for the destination and operation. An optional failure remains a failure. No required checks does not mean tests passed. A confirmed successful run may coexist with unknown policy or other unseen checks.

Block a merge if any required condition is unmet or cannot be verified. Apply explicit policy treatment of skipped or neutral results without relabelling them as passed. Never infer a waiver from silence, a stale success or administrative access. Report reviews and other merge conditions separately.

## Handle an ambiguous or rejected operation

Record the attempted transition, time, actor, target and expected resulting identity. Reconcile with authorized read-only evidence before another write. A timeout may happen after success. An empty listing alone does not prove absence.

| Observation | Next decision |
| --- | --- |
| Remote ref already at the approved commit | Confirm ownership and destination. Reuse it if authorized; do not push again to repair a missing PR. |
| Review creation timed out | Search open, closed and merged reviews by source repository and ref, destination and base. Verify the exact head, creation event and draft state. Reuse the matching result. A closed or conflicting match requires clarification, not automatic reopening. |
| Merge returned no answer | Check merge event, actor, time, target ref and integrated contents. Another actor may have completed it. If queued, observe rather than submitting again. |
| Tag exists but release or assets are missing | Report partial publication. Verify the tag target, drafts and asset list. Do not recreate the tag, publish a draft or delete anything without approval. |
| Access denied or resource not visible | Distinguish identity, repository visibility, action-specific permissions, account verification, organization policy and service limits. A successful push does not prove API write access. Verify account status only via an approved read; request only the necessary owner action. |
| Rate limit, outage or inconsistent reads | Honor provider retry guidance for reads. Bound retries, reconcile later and report uncertainty. Do not switch accounts or weaken checks. |

Retry a write only if the previous attempt is conclusively known not to have taken effect, no concurrent operation conflicts, the cause has been addressed, the exact approved inputs still match and retry authority remains. Use provider-supported preconditions and idempotency where available. Otherwise stop and explain the smallest missing check or decision. Record the new attempt separately.
