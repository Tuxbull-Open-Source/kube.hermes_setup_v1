# Evidence and coverage

Confirm the installed Hermes version, active profile, interfaces and access. Keep the working ledger private and transient. Do not export transcripts, raw stores, credentials or unrelated personal details. Use permitted redacted reads; do not bypass access restrictions. Report inaccessible evidence as a gap.

## Snapshot both queues

- Check `/skills pending` and `/memory pending` or equivalent complete read-only listings. Check the installed implementation for pagination, skipped files and disabled gates. In versions exposing `approval.write_approval`, use `list_pending('skills')` (plural) and `list_pending('memory')`. Reconcile IDs against the pending file inventory for each subsystem when supported. A disabled approval gate does not imply an empty queue.
- Record subsystem, exact ID, origin, time, action, target, payload identity and ordered operation indices. Expand batches, including supporting files, removals and multi-target skill edits. If the payload is a standalone action, wrap it as one operation for indexing; a deletion may have no `operations` key. Preserve the original record for native preview and identity checks. Treat an explicitly empty or malformed batch as a gap, not a standalone action. Reconcile unique IDs, payloads and operation totals programmatically. Duplicates, malformed or unreadable records, unknown operations, partial listings and lookup errors are not zero.
- Maintain a row per operation: request/index → current target → actual effect → source session IDs and evidence → dependencies → proposed disposition. Track each distinct session once with links back to every relevant row. Process large sets in bounded chunks across turns, not a smaller sample.

## Reconstruct the entire history

1. Verify explicit provenance when available. Origin labels, proximity in time and generated summaries do not identify a session. Search for request IDs, distinctive safe text, tool results, affected names, original user corrections and later reversals. Include user, assistant and tool roles. Do not invent a date filter. Follow references to other affected sessions, continuations and relevant child sessions until no new links remain.
2. `session_search` matches are ranked discovery windows, not a complete history even with full detail. Vary searches and exhaust available results; use an authorized exhaustive history index if ranking limits prevent reconciliation. Verify the actual staging event or a reliable source mapping. Distinguish direct user statements from model inference. Flag ambiguous, absent or untraceable background origins.
3. Read each identified session by `session_id` without a query, from start to end. For head/tail results scroll with `around_message_id` using real returned IDs and overlapping windows in both directions. Never increment IDs by arithmetic. Reconcile unique messages against reported totals and boundaries per session. Check tool outcomes, compression lineage, missing spans, `truncated` and individual `content_truncated` flags. Retrieve omitted content through authorized complete reads or mark incomplete. A summary is not the original.
4. Record the request, context, correction, action, verified result and subsequent exceptions. Cite safe session titles with the exact returned link when available; otherwise use verified IDs. Do not quote private conversations. Recheck ID sets and payload identity before presenting decisions. A changed set invalidates the affected coverage even when totals match.

## Correlate missing session IDs locally

Use authorized, read-only logs for this profile only. Confirm the installed log format, runtime clock, time zone and rotation coverage. Stream agent.log and its available rotations; retain only timestamp, session ID, tool type, duration and review start/end markers. Do not copy log lines, prompts or tool arguments. Missing logs are a gap, not evidence that no request exists.

Match each creation time to the execution interval ending at the corresponding successful skill_manage or memory completion. Allow only measured timestamp and duration rounding. Check the enclosing review or foreground turn, origin, profile and session record. Require one-to-one pairing in both directions. Reject collisions, unexplained clock skew and nearest-time guesses. Label this a correlation, not proof of what the user intended. Verify the proposed lesson against the entire original conversation and related corrections. A detached review may not persist its own messages. Never substitute log records for the conversation.

## Isolate gaps without losing the global view

After complete inventory, connect whole IDs across queues by shared decisions, required evidence, conflicting edits, replacements, ordering constraints and shared memory capacity. Include every part of mixed batches. Block missing or ambiguous histories and propagate to all dependent decisions until stable. Recompute after each change. An unreadable record with unknown scope blocks the whole pass. A missing session for A also blocks B relying on A and C relying on B, but not a fully verified unrelated D. Keep blocked IDs pending, name the missing evidence and continue unrelated work. If evidence returns, reread the full history before unblocking.

## Reconcile histories and results

Report origin correlation, message retrieval and substantive reading separately. A log match, row count or keyword scan does not establish that the full conversation was read. Compare unique active message IDs to the session count. Track inactive, compacted and superseded rows separately. Inspect available originals for omissions; a clipped search result is not necessarily a clipped source. Keep a transient redacted coverage ledger with gaps and stop the affected decision when originals are unavailable.

For retrospective reviews prefer explicit approval receipts. A file ledger records operations, not approvals. Follow the before/after chain for each path in execution order; compare only the final state of each path to disk. A deletion requires verified absence. Distinguish subsequent changes, missing evidence and unresolved outcomes. If only grouped changes can be established, say so and never invent decision IDs or attribute them to the operator.
