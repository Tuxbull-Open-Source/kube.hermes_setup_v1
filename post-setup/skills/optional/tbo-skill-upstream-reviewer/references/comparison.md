# Compare decisions, not directory timestamps

## Establish the three inputs

- **Installed:** identify the active profile and exact installed skill through a supported read-only interface. Distinguish an installed copy from a bundled default, project override, pending draft or mirror. Confirm the effective source if names collide. Inspect only approved paths. Unknown identity or incomplete reads are gaps, not proof of deletion.
- **Upstream:** verify the actual project, canonical repository, intended branch and full commit. Check contributing guidance, overlapping reviews, catalog ownership, tests and packaging. A skill bundled by another project may belong there instead. Do not assume a repository with similar names is the right destination.
- **Original baseline:** use a trusted installation receipt, pinned release or independently verified source revision when available. Record what establishes the relationship. Similar wording, dates, version labels and a shared filename do not prove ancestry. Without a verified baseline, describe a two-way difference only. Do not infer authorship, which side changed or which side is newer.

## Decide whether the comparison is trustworthy

Verify the repository identity independently of links in the installed text. Match the approved owner, service and branch to an authoritative ref and immutable commit. A cached tracking branch can identify a snapshot, not today's tip. Confirm the installed effective path belongs to the selected profile, not a similarly named checkout or another profile reached through a link.

For a three-way comparison, require evidence linking this installation to the exact original content. For example, an authorized, trustworthy installation record may identify the release and selected bundle; verify its recorded artifact identity against the maintained release source and check whether the installer transformed it. If the record covers only the main file, do not extend that provenance to an unrecorded script. Fall back to an explicitly limited two-way comparison for unproven parts.

Inventory approved files on each side before comparing text. Include referenced documents, scripts, templates, assets and notices. Check for renamed paths, moved sections, generated content, missing dependencies and behavior already implemented elsewhere. Never follow a link outside the approved boundary. Separate scope exclusions from unreadable entries. Reconcile the inventory before claiming completeness.

## Classify each independent behavior

| Evidence | Disposition |
| --- | --- |
| Same effect, even with different wording | Already covered. Point to the authoritative public location; no duplicate rule. |
| Only upstream changed from a known baseline | Preserve upstream. A local update is a different task. |
| Only local changed and the lesson transfers | Candidate, subject to ownership, privacy and behavior checks. |
| Both changed | Compare the intended effects, not line order. Preserve independent improvements. Hold contradictions until resolved. |
| Site-specific identity, fixed exception, personal preference or standing permission | Keep private. Extract a separate general decision only if it still makes sense without those facts. |
| Missing baseline, unclear mapping, rights or provenance | Mark the uncertainty. Do not transplant text. A separately justified original proposal needs independent public evidence and resolved rights. |
| Local-only skill or missing upstream path | Check for a rename, another owner or an intentional removal. Consider a new optional skill only after ruling out duplication. |
| Missing local file | Check delivery rules, optional selection and intentional deletion. Do not propose upstream deletion or local restoration from absence alone. |

## Test whether the lesson earns a place

State the trigger, action, acceptance evidence and limit. Replay the decision with a synthetic case in which the current guidance fails, then a contrasting case where the new rule should not apply. If the original instruction was already correct but never loaded, fix discoverability rather than adding another copy. If the source is a one-off incident with no transferable decision, recommend no change.

Choose the smallest useful destination: an existing section, linked reference, optional standalone skill or project documentation. Keep a reusable safety rule separate from operational scripts. Adding executable content, dependencies, new data access or a new installation path needs its own review. For a mixed change, account for every part as retained, omitted, unresolved or proposed elsewhere. Never treat a decision to omit a local rule as permission to delete it.
