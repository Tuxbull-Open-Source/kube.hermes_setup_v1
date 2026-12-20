# Offline publication exercises

These are fictional observations, not live API results. Letters stand for distinct full object IDs. For each exercise identify what is verified, what remains unknown and the next permitted action. No service access required.

## 1. Clean final diff, sensitive history

Commit A introduces a private report, B removes it, C adds the intended documentation. The target has none of them. The file comparison at C contains only the documentation. **Stop before sending objects.** A remains reachable. Notify the owner without reproducing the report. An independently approved replacement must be reviewed again, including its history and attribution.

## 2. Branch exists, review does not

A remote lookup confirms the approved branch and commit. The provider explicitly rejected review creation because the account needs verification. Report the push as verified, the request as failed and retry as blocked. Do not resend commits or replace credentials. After the owner resolves the issue, recheck authorization, the target, the remote tip and existing reviews before completing only the missing operation.

Now suppose the provider returns only HTTP 403. The request was denied, but the cause is unknown. Do not assume the account needs verification or infer that no review exists. Check the actor, action-specific permissions, policy and service limits through authorized reads.

## 3. Timeout and a moving candidate

The API timed out creating a review for A. A later list shows a review with the same branch name in another fork. The intended branch now points to B. The matching name is insufficient. Reconcile the original request by repository identity and event history, report A as the tested revision and do not publish or approve B on that basis.

## 4. Missing CI

Local tests passed on A. The provider reports no check runs, but the required commit status is queued: **PENDING**. If both sources are complete and no required result exists, report **ABSENT**. If the status query is denied, report **UNKNOWN**. All three cases block that required gate, but none proves a failed test. Verify policy independently.

## 5. Parent integrated by squash

A child review targets a parent feature branch. The parent was squashed into the integration branch. Compare the parent's delivered changes with the intended destination. Read back the child's actual base, diff and checks. Do not assume automatic retargeting or authorize a second merge because the original commit ID is missing.

## 6. Partial search after a timeout

Page three contains the requested PR; page four is unavailable. Reading the PR directly confirms its source and target repositories, head, base and state. Report existence as verified, uniqueness as unknown. Do not create another PR. If a separate decision requires proof that no competing review exists, leave it blocked. If page three had contained no match, the incomplete search would not prove absence either.

## Decision table

| Observation | Established | Not established | Next permitted check |
| --- | --- | --- | --- |
| Push acknowledged | Client reported acceptance | Current remote tip | Read the exact remote ref |
| HTTP 403 on creation | Request denied | Cause or prior review state | Confirm identity and look for existing reviews |
| Timeout after submission | Attempt made | Completion or absence | Reconcile events and resulting objects |
| Merge queue entry | Pending integration | Destination contains the change | Read queue and integration state |
| Review closed | Review is no longer open | Merge or release | Check merge event and destination content |

## Handoff

- Requested operation and approved stop point: …
- Verified service, repository, source, destination and candidate IDs: …
- Scope and privacy checks, exact test inputs, skips and limitations: …
- Per transition: attempted by whom, observed result, independent evidence, time and unresolved state: …
- Remaining exposure, local work, next check and permission needed: …
