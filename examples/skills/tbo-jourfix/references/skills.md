# Skill checks

Read every actual `/skills diff <id>` or installed equivalent, not just summaries. Compare with complete installed files, referenced material, overlapping triggers, project rules and applicable policy. Check exact matches, stale anchors, lost exceptions, unrelated rewrites, private data, deletion and orphaned references. Treat proposed scripts as text; never execute them.

Where supported use the installed read-only `skill_pending_diff` on copies. For interacting IDs simulate A then B and B then A on the same baseline, preserving order within each batch. Check final content as well as errors. At the end of a queue pass refresh both inventories where in scope, distinguish new arrivals from unresolved work, and do not silently expand the agreed snapshot. Include create/delete, rename, shared files and semantic conflicts even when different files apply cleanly. Record prerequisites, duplicates and supersession. Do not test by applying live. Block uncertain previews.

Check that the trigger would load on the original request, then test a similar request where it should not load. Prefer extending one existing procedure over a competing skill. Keep trigger and essential gates in the main file and detail in linked references.

If the operator chooses revision, draft the replacement without executing it. For each edit error show the operation number, affected file, cause and smallest fix. Recheck a failed match against the actual installed revision.

Native commands when supported: `/skills diff <id>`, `/skills approve <id>`, `/skills reject <id>`. A revised skill may be staged only as a separate explicitly requested task after verifying the approval gate prevents immediate installation. Verify the new pending ID, actual diff, original request and unchanged installed files before considering retirement of the original.

## Reconcile a starter with an installed profile

Identify the source of truth first. A starter supplies defaults; a backup mirror receives only authorized installed files. Pin the verified revision and derive the intended selection from its manifest. Compare the full relative path sets and bytes, including scripts, templates and references. Report optional components, local additions, missing files and changed content separately. Different need not mean obsolete.

Reconcile pending requests against old and new names before migration. Keep a private mapping of every old ID and operation to the verified replacement file and behavior, retained exception or explicit decision to drop it. Check the whole batch, not just the headline. Test both orders with overlapping drafts. Distinguish changed order from a failed match, a lost safeguard or duplicate content. A syntactically valid insertion may still duplicate a link. Do not add overlapping error counts together.

Publish only with separate authority for the destination. Verify the exact committed tree, then read the installed result back separately. Never infer that a merge updated a running profile. Preserve prior content and unresolved edits. Retire a predecessor only after its successor is installed, discovered and exercised, all references are redirected, and any remaining losses have been explicitly resolved.
