# Build a defensible source trail

## Start with the claims that change a decision

For each prerequisite, default, compatibility statement, privilege, irreversible action or expected outcome, identify the evidence a reader could inspect. For a small correction a short note suffices. For a longer investigation keep a private working table:

| Claim | Source and locator | Applicable version and date | Actually inspected | Decision |
| --- | --- | --- | --- | --- |
| Example: a setting survives restart | Release-specific manual, persistence section | Documented release only | Section read, not reproduced | Attribute the claim; do not call it tested |

Prefer the version-specific upstream manual, release notes, schema, source or reproducible observation that answers the exact question. A standard describes a requirement; product documentation describes intended behavior; a test describes what happened under stated conditions. None automatically proves the other two. Preserve useful community reports as attributed observations rather than official support claims.

## Handle gaps and disagreements

1. Record the component, edition, platform, release, feature flags and relevant date. Separate client, server, plugin and deployment versions. A current manual may not apply to a maintained older release.
2. Compare the same operation, inputs and environment. Check whether sources share one origin. Several copies of one announcement do not independently confirm it.
3. If both accounts apply to different versions, label the paths separately and tell readers how to select one. If comparable sources still disagree, describe the disagreement and the smallest discriminating check. Do not publish a risky step as established while its prerequisite is disputed.
4. Label material as read, partly read, discovered only or inaccessible. A title, search snippet or working URL is not verification of the full text. Preserve an inaccessible citation only with its limitation; do not invent a quotation or infer that the claim is false.
5. Cite material close to the statement it supports using the project's style. Link to stable release pages, sections, commit references or timestamps when possible. Keep exact quotations short and attributed. Check reuse rights and licenses. Private evidence is not public merely because the author has access.

## Turn a collection into a useful guide

- Define the collection boundary and authoritative index. Record stable identifiers, titles, dates, ordering and access gaps. Deduplicate by identity, not similar titles. Reconcile available, duplicate, unavailable and omitted entries without silently changing the denominator.
- For a full catalog, give each accessible item one primary entry. For an outline, use short references only. Provide a task-oriented index and preserve original sequence separately if needed. Retain historical variants with visible version labels rather than mixing their commands into a current procedure.
- For recordings, distinguish creator chapters, descriptions, inspected transcript segments and direct observation. A publication date is not a recording date or proof of the demonstrated software version. Label uncertain versions and check timestamp links against the actual segment. Do not claim to have watched, transcribed or fact-checked inaccessible material.
- Before scaling a format, try one representative entry. Verify that links, search terms and essential explanations remain usable when embeds are unavailable. Do not reproduce an entire transcript or redistribute media without permission.

### Example: outline only, incomplete access

Fictional series in source order: A, B, C. The reader wants an outline, not an article.

- Prepare the workspace — A (title and creator chapters inspected; no transcript).
- Check the result — C (description inspected; version not established).
- Access gap — B (listed between A and C, restricted; topic and contents unverified).

Keep B in the inventory. Do not invent a topic or silently close the gap. If B could contain required prerequisites, do not claim the outline is a complete executable sequence. Stop at the outline.

## Keep it maintainable

Record which upstream release, interface or policy change should trigger a recheck. For replacements, find inbound links and translated variants before proposing moves. Do not mark an entire guide current because one paragraph was updated. Report superseded content and unresolved references separately.
