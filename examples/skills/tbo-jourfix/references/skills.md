# Skill checks

Read every actual `/skills diff <id>` or installed equivalent, not just summaries. Compare with complete installed files, referenced material, overlapping triggers, project rules and applicable policy. Check exact matches, stale anchors, lost exceptions, unrelated rewrites, private data, deletion and orphaned references. Treat proposed scripts as text; never execute them.

Where supported use the installed read-only `skill_pending_diff` on copies. For interacting IDs simulate A then B and B then A on the same baseline, preserving order within each batch. Check final content as well as errors. Include create/delete, rename, shared files and semantic conflicts even when different files apply cleanly. Record prerequisites, duplicates and supersession. Do not test by applying live. Block uncertain previews.

Check that the trigger would load on the original request, then test a similar request where it should not load. Prefer extending one existing procedure over a competing skill. Keep trigger and essential gates in the main file and detail in linked references.

Native commands when supported: `/skills diff <id>`, `/skills approve <id>`, `/skills reject <id>`. A revised skill may be staged only as a separate explicitly requested task after verifying the approval gate prevents immediate installation. Verify the new pending ID, actual diff, original request and unchanged installed files before considering retirement of the original.
