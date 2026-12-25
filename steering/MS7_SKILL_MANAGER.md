# MS7 — Skill Manager requirements

**In progress · v0.7.x · [Draft PR #42](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/pull/42)**

An operator should be able to answer three questions before changing a skill:
Where did this package come from? How does it differ from the available copy?
What, if anything, can the installer change? Listing a package must not grant
permission to manage it.

This is the agreed scope, not a release announcement. See the [project overview](PROJECT_DESCRIPTION.md),
[acceptance record](MS7_QA.md) and [operator manual](../docs/CMD_MAINTENANCE.md#tbo-skill-manager).
The baseline is [v0.7.1](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/tag/v0.7.1).
No next patch number has been assigned.

## Agreed requirements

| ID | Operator-visible contract |
| --- | --- |
| MS7-01 | Remove `skill manage --demo`, simulation data and demo-only controls. Reject the retired option before reading instance settings. Keep `--initial` for real offline first-install selection. It is not a sandbox. |
| MS7-02 | Show full package directory names, including `tbo-`, in first-install and live views. Keep names, source, state and action readable on narrow terminals. Preserve line mode and keyboard navigation. |
| MS7-03 | In the live view, inventory installed packages in the default profile, including disabled packages and nested categories. Combine them with available TBO catalog entries without counting an installed catalog package twice. Show installed, source, available and pending counts. |
| MS7-04 | Show source separately from state, category, catalog group and action. Preserve source when a local package changes. Never infer ownership from a name prefix, author or description. |
| MS7-05 | Compare whole packages, including supporting files, when reliable evidence exists. Distinguish a known local change from a changed reference and from missing evidence. Do not fetch updates from the network. |
| MS7-06 | Mark disabled packages with `!` using the gateway's native policy reader where available. Report unknown when unavailable. Not disabled does not mean usable on every platform or in the current session. No enable/disable action. |
| MS7-07 | `F` cycles All, Installed, TBO, Stock, Hub, Custom, Modified, Available, Disabled and Conflict. `/` searches names, categories, sources and states. `Enter` or `D` opens live details. Show the catalog group and file comparisons for TBO, read-only status for other packages. |
| MS7-08 | Restrict planning and writes to eligible TBO catalog entries. Noncatalog skills remain read-only through selection, bulk update, saved-plan validation and apply. A conflicting path or registration blocks the affected target. |
| MS7-09 | Keep first-install selection, local live planning and confirmed live apply separate. Preserve unrelated edits, existing delivery evidence and recovery safeguards. Viewing, filtering and quitting must not save a plan or change a skill. |
| MS7-10 | Reuse existing Hermes and installer metadata. Bound traversal and responses, do not follow symlink directories or execute skill code, and keep skill contents, credentials and registry URLs out of inventory responses. Only the explicitly requested MS7-14 viewer may display skill text. No new service, provider integration or provenance database. |

## Interpreting the inventory

| Source | Evidence and limits |
| --- | --- |
| Stock | Hermes bundled manifest; compare against the corresponding package in the running image. A missing comparison is not proof of modification. |
| TBO | Entry in this checkout's catalog. Delivery receipts or saved history provide stronger evidence than a catalog match. Show Administrator, Architect, Both, Optional or Add-on in details, not as the live source. |
| Hub | Use the registered provider when known: Official, GitHub, Skills.sh, ClawHub, LobeHub, Browse.sh, URL or Well-known. Group these under Hub; use Hub for unknown provider labels. Do not guess from a copied URL. |
| Custom | No recognized source. Includes manually copied or agent-created packages without a recognized record, even if the name starts with `tbo-`. |

`Conflict` signals ambiguity, not a new provider. A registry alias claiming a
catalog path, duplicate names across categories or a nested name collision must
not become a writable TBO target. Show the category so the operator can tell
same-name packages apart. Conflict is a cross-source filter, not an extra package.

### Comparison rules

The three inputs are the recorded baseline, installed copy and available copy
(checkout for TBO, running image for Stock). `Update` means different, not newer.

| State | Meaning |
| --- | --- |
| Original | All three agree. |
| Modified | Only the installed copy differs. |
| Update | Installed copy matches the baseline; the available copy differs. |
| Diverged | Installed and available copies both changed and differ from each other. Include in Modified filter. |
| Matches | Installed and available copies agree without a matching verified baseline. Do not claim original delivery. |
| Installed | Present, without a managed comparison (normally Custom or Hub). |
| Available / Removed | No installed catalog package, without / with prior delivery evidence. Both appear in Available. |
| Incomplete | A known catalog package lacks required or previously tracked files. |
| Unknown | Evidence is insufficient for a reliable comparison. |
| Conflict | Ambiguous identity, conflicting ownership or unsafe inventory. No automatic action. |

## Current planning behavior before MS7-17

- `Space` or `X` cycles eligible TBO actions. `U` selects only verified unchanged
  TBO packages with a different catalog copy, across filters. It must not select
  a Stock update. Modified or unverified packages require individual review.
- `S` then `Y` saves a local plan. `R`, `S`, `Y` clears it locally. `Q` leaves
  the saved plan alone. A package name must never act as a confirmation control.
- Only `skill apply` can dispatch a live plan, after target and content checks,
  a recovery warning and explicit confirmation (default No). Reject stale plans.
  Preserve evidence after uncertain delivery; never infer rollback or retry blindly.
  See [planning and recovery](../docs/CMD_MAINTENANCE.md#planning-tbo-changes).

## MS7-11 — Package metadata, usage and sorting

**Agreed behavior, not yet implemented or accepted.** Extend the live inventory
for all sources without expanding write access. Keep the existing identity,
category, source, state and activation information.

| Display | Evidence | Location |
| --- | --- | --- |
| `USED`, `LAST USED` | Native `use_count` and `last_used_at` | List and details; details only on narrow terminals |
| Files, size, last modified | Count regular package files, sum their logical sizes and take the latest file modification time, including supporting files but excluding generated caches | Details |
| Patch count, last patched, first seen | Native `patch_count`, `last_patched_at` and `first_seen_at` | Details |

- Read the default profile's `skills/.usage.json` as optional, bounded, read-only
  metadata. Match only unambiguous installed skills. Do not write counters,
  persist a second history or expose the raw record. Missing or corrupt telemetry
  must not block inventory. Show `0` only for an explicit zero and `–` for
  missing, invalid or ambiguous values. Do not infer use from file timestamps.
- Display dates in UTC (`YYYY-MM-DD` in the list, through seconds in details).
  Uses are recorded loads, not completed tasks. First seen is not an install
  date. Patch events are not a complete file history. Omit separate view counters.
- `O` cycles Name (default), Source, State, Most used, Least used, Last used
  and Last modified. Show the current order. Sort counts numerically and dates
  newest first. Keep unknown values last, including for Least used. Break ties
  by name and relative path. Preserve the active filter, search and plan.
- Never use usage or timestamps to infer provenance, decide updates, select
  deletions or invalidate a saved plan. Comparison remains content-based.

## MS7-12 — Current reference and comparison evidence

**Agreed design.** Reuse the status logic in MS7-05. The comparison must work
without retrieving an old image, checking out an earlier release or restoring
a backup. Do not retain historical package contents or maintain a new baseline
database. This does not remove recovery checks before destructive actions.

| Source | Current reference | Baseline evidence, when available |
| --- | --- | --- |
| Stock | Bundled package in the running Hermes image | Existing Hermes manifest fingerprint |
| TBO | Catalog package in the current installer checkout | Verified delivery receipt or existing skill history |

- Identify the reference in details. Show the installed agent version or the
  installer tag/revision when verifiable. Flag local checkout changes; never
  imply that a tag describes uncommitted content. Use `Unknown` for missing evidence.
- Report installed versus baseline, reference versus baseline and installed
  versus reference as `Identical`, `Different` or `Unknown`. Use compatible
  fingerprints only. A missing baseline does not prevent direct comparison
  when both current packages are readable.
- `Diverged` is a review state, not a technical failure. It does not identify
  who changed a particular line. Any future diff compares only the current
  reference with the installed copy. No historical diff or automatic merge.
- Leave the installed copy intact unless the operator explicitly chooses an
  authorized action. This requirement does not enable writes or change native
  Hermes synchronization or Managed Learning policy.

## MS7-13 — File inventory and change statistics

**Agreed design, not yet accepted.** For Stock and TBO, compare the current
reference to the installed package recursively. Use the same package boundaries
and cache exclusions as the package comparison. Show each relative path once.
Default to **Differences only**; `F` in the file view switches to **All** and back.
Keep the complete path and timestamp accessible on narrow terminals.

- Show state, relative path, installed logical size, **per-file modification
  time** and line changes. Use filesystem `mtime` in UTC through seconds
  (`YYYY-MM-DD HH:MM:SS UTC`). Label installed and reference times separately
  in file details. Use `–` for a missing or unavailable value; never substitute
  a reference time for a missing local file. A timestamp is not an edit history,
  an author attribution or a reason to consider identical bytes modified.
- Count lines from **Reference → Installed**. `+` denotes local additions and
  `−` local omissions. Count local-only text as additions and missing text as
  omissions. Label binary and over-limit files `Binary` or `Too large` instead
  of inventing counts. Mark totals partial when changed files cannot be counted.
- Summarize installed and reference file counts, counts by state and added and
  removed lines for the whole package, independent of the current filter.
- Defer the file comparison until skill details are opened. Compute bounded
  line statistics on demand in the file view. Do not retain file contents or
  diffs. No editing, single-file restore or implicit apply. Full text diff
  behavior is a separate decision under MS7-14.

| State | Evidence | Update preview | Reset preview |
| --- | --- | --- | --- |
| Identical | Same contents | Keep | Keep |
| Modified | Different contents at the same path | Restore | Restore |
| Local | Installed only | Keep | Delete |
| Missing | Reference only | Install | Install |
| Unknown | Insufficient evidence | Block | Block |
| Conflict | Unsafe path or incompatible structure | Block | Block |

The preview describes MS7-18, not authorization to write. A missing line count
alone does not make the file state unknown if its contents were compared safely.

## MS7-14 — On-demand color unified diff

**Agreed design, not implemented.** For Stock and TBO only, compare the current
reference (`---`) to the installed copy (`+++`) with three context lines.
`D` in the live list opens the file overview; `Enter` opens skill details and
`F` there opens the file overview. From that overview, `Enter` requests one
file and `A` requests all differences in the selected skill. This supersedes
the current `D` shortcut for details. Keep `F` contextual to each view.

- Show unmasked text on explicit request, without a reveal step. The viewer can
  expose sensitive content; use a private terminal. Do not fetch text during
  inventory, execute skill code, follow symlinks, log or persist diffs, export
  files, edit, merge or apply changes. Escape untrusted terminal controls before
  rendering. Only the viewer generates styling.
- Use standard-library `difflib` and the existing terminal UI. Show additions
  in green, removals in red, hunk headers in cyan and file headers in yellow.
  Dim line numbers, reverse-highlight search hits and emphasize warnings.
  Keep markers readable without color and honor `NO_COLOR`.
- Wrap by default. `W` toggles wrapping; horizontal scrolling in unwrapped mode
  must expose the full line. Preserve logical line numbers and diff markers.
  Use arrows, Page Up/Down, Home/End, `N`/`P` for next/previous hunk, `/` for
  search, `B` or Escape to go back and `Q` to quit.
- Limit each input file to 512 KiB and each diff request to 1 MiB of output,
  including the all-files view. Show metadata only for binary files. Explain
  limits and omissions explicitly; never present partial output as complete.

## MS7-15 — Withdrawn

No separate Needs Review filter, shortcut or review flag. Use the existing
state filters and search, plus the ordering specified in MS7-11. No new
acceptance case is required. Keep this ID reserved.

## MS7-16 — Native Hermes adapter for Stock actions

**Agreed design (option B), not implemented or qualified.** Keep MS7-08 as the
current boundary. Once qualified, allow individual `Update` and `Reset` for
verified Stock packages through a separate adapter, never through the TBO writer.
No Stock install, removal or bulk update. Hub and Custom stay read-only.

- Run a version-checked Python adapter in the gateway's Hermes environment.
  Reuse native Hermes package, fingerprint and tracking functions. Verify the
  supported implementation, required interfaces and metadata formats before
  planning and again before apply. A matching function name alone is not proof
  of compatibility. On uncertainty, explain why Stock is read-only and keep
  inspection available. Never fall back to hand-editing Hermes metadata.
- Use only the selected package from the running image. Verify unique ownership,
  canonical paths, safe file types and no Hub, external or category collision.
  Do not execute package code, fetch remote content or invoke a global sync.
  The native CLI reset is not a scoped substitute: it runs a general sync.
- Reuse the MS7-09 plan, drift checks and confirmation, with the MS7-18 choice
  bound to the exact package and reference. Refuse concurrent or unsafe writes.
  Preserve local-only files on Update; Reset restores the exact image copy.
- Track the unmodified image package as baseline, never the combined tree with
  local additions. Verify installed contents, manifest and reference inventory
  after apply. Do not change other packages, Hub registrations or usage counters.
  If files and tracking cannot be reconciled, preserve evidence and block blind
  retries. Compatibility requires isolated tests with real Hermes, including a
  subsequent native sync. No live change is authorized by this specification.

## MS7-17 — Contextual skill actions and TBO plans

**Agreed design, not implemented.** Replace action cycling in the live list
with an explicit choice. Keep first-install selection separate. MS7-14 defines
the new `D` shortcut; MS7-16 gates Stock writes; MS7-18 defines file effects.

### Interaction

1. `Space` opens a centered menu for the selected package, or an equivalent
   keyboard menu in line mode. Show its full name, source, state, reference,
   pending action and available counts of modified, local-only and missing files.
   List only eligible actions with a short explanation. For a read-only package,
   show why it cannot be changed and offer inspection and return only.
2. Select with arrows and `Enter` or press a shortcut directly. Focus a safe
   item such as View, Diff or Back by default. Opening the menu, pressing Enter
   on the default or pressing Space repeatedly must never stage a change.
3. Selecting a change stages it in memory without another confirmation. Return
   to the same skill and retain cursor, scroll position, search, filter and order.
   Show the pending action on the row and totals by action. Reopening the menu
   marks the pending choice. A different choice replaces it; `C` clears only
   this skill's pending action. `Esc`, `B` or `Q` closes the menu unchanged.

| Key | Live list | Selected skill's menu |
| --- | --- | --- |
| `Enter` | Details | Select focused item |
| `V` / `D` | `D` opens the file overview | View details / inspect differences where supported |
| `I` | No action | Install a missing TBO package |
| `U` | Add eligible TBO updates across filters | Update one package, keeping local-only files |
| `R` | Start the existing clear-plan flow | Reset one package to the exact reference, deleting local-only files |
| `X` | No action | Remove the entire eligible TBO package |
| `C` | No action | Clear this pending choice, if any |
| `Q` | Quit without saving | Close menu only |

### Eligibility and confirmation

- TBO `Available` or `Removed`: Install. `Original` or `Matches`: no content
  replacement needed. `Modified`, `Diverged`, `Update` or `Incomplete`: offer
  Update and Reset when safe. Existing eligible TBO packages may be removed,
  except `tbo-ansible` while Ansible bootstrap is enabled.
- `Unknown` requires individual review and verified identity and affected paths;
  otherwise block writes. Conflicts block all writes. Hub and Custom package
  contents stay read-only; MS7-30 governs lock metadata separately. Stock never
  offers Install or Remove. Never use a hidden shortcut to bypass eligibility.
- `S` opens the combined preview. Show the target, source, skill, action and
  per-skill and total files added, overwritten, deleted and preserved. Identify
  local losses explicitly. `B` returns to editing; `Q` quits without saving;
  `Y` saves only the local plan. No action in this menu dispatches a write.
- Only a separately confirmed `skill apply` may change packages. Revalidate
  current eligibility, identity, inputs and intended effects before dispatch.
  Keep the Velero warning and default No. Replace `Replace`, `Reinstall` and
  `Repair` with the four explicit actions above. Reject obsolete plan formats
  with instructions to review and recreate them. Never reinterpret an old plan
  as Reset or discard evidence of a previous uncertain apply.

## MS7-18 — Update or Reset for packages with local-only files

**Agreed behavior, not implemented or accepted.** This defines the choice for
Stock and TBO skills. It does not expand the current MS7-08 write boundary.
Stock remains read-only until the MS7-16 adapter is implemented and qualified.

A local-only file is present in the installed package but absent from the
selected reference (running image for Stock, installer checkout for TBO).
**Option A:** compare paths against the current reference, not the historical
baseline. Treat previously shipped files removed upstream exactly like local
additions, even if unchanged. Show each in the file diff and preview. Exclude
the entire package from bulk `U` even when it still matches the old baseline
and its state is `Update`. No historical per-file evidence is required.

| File relative to the reference | Update | Reset |
| --- | --- | --- |
| Identical | Keep | Keep |
| Locally edited at a reference path | Overwrite with reference | Overwrite with reference |
| Missing locally | Restore from reference | Restore from reference |
| Local only | **Keep unchanged** | **Delete** |

- If local-only files exist, require an explicit per-skill choice of `Update`
  or `Reset`, with no default. `Cancel` leaves the prior plan and files intact.
  Neither action merges edits inside a file. Reset targets the exact current
  reference, not a reconstruction of the historical baseline.
- Before confirmation, identify the skill, source and reference. Show counts
  and paths for overwrites, restorations, preserved additions and deletions.
  Never offer to preserve a file that cannot coexist with the reference;
  block the conflicting operation rather than silently switching to Reset.
- Persist the choice with the plan. Recheck the target, installed package
  (including additions) and reference before `skill apply`. If anything changed,
  stop and require a new review. Retain the Velero reminder and explicit final
  confirmation. No separate backup, blind retry or automatic merge.
- Bulk `U` remains limited to eligible, verified, unchanged TBO installations.
  Never use it to resolve `Modified`, `Diverged` or local-only files. Hub and
  Custom packages are out of scope.

## MS7-19 — Portable persona snapshot

**Agreed goal and import modes, not implemented.** Transfer an agent's learned knowledge, personality and
skills to another Hermes installation without transferring its technical
environment. The operator should be able to tell what the destination can use
immediately, what was omitted and which dependencies must be provided separately.

The starting scope is skills, `SOUL.md`, `memories/USER.md`, `memories/MEMORY.md`
and an inventory of MCP servers. An inventory is not a connection configuration
or authorization to run a server. Exclude project trees, binaries, credentials
and runtime environments. Treat even plain-text knowledge as sensitive.
This is a portability feature, not a replacement for Velero disaster recovery.

### One snapshot, two import modes

Use the same export format for both workflows. Choose the mode at import time,
then review the individual components before confirming. The mode proposes a
selection, not permission to overwrite the destination. Report missing components
and do not invent absent history.

| Component | Migration: continue the same agent | Clone: start a new agent |
| --- | --- | --- |
| Personality, long-term memory and skills | Selected | Selected |
| User profile | Selected | Optional, off by default |
| Skill activity counters | Reset to zero on import | Reset to zero on import |
| Technical identity, credentials and security policy | Keep destination | Keep destination |

For every installed or replaced skill, reset `use_count`, `view_count` and
`patch_count` to zero, including existing destination counts. Clear associated
last-event timestamps; do not import historical first-seen dates. Show the reset
in the preview. Neither mode offers a statistics or learning-history choice.
Snapshot statistics remain available for inspection only. Never copy or merge
source ledgers, generation markers or management state. Verify the reset before
restart. Keep, Skip and unrelated skills retain their counters. This rule applies
only to persona import, not Skill Manager operations. Neither mode activates MCP
connections or grants permissions.

## MS7-20 — Persona export format and skill contents

**Agreed design: JSON, option B. Not implemented.** Use a single formatted
UTF-8 JSON document with a format identifier, schema version and UTC export
time. Both MS7-19 import modes consume the same document.

- Include every installed default-profile skill package, including disabled
  packages and unmodified Stock, TBO, Custom and Hub skills. Capture installed
  bytes, not a reconstruction from the current image, catalog or registry.
  An available but uninstalled catalog entry is not an installed package.
- Preserve package identity, source, category and relative file paths. Include
  eligible regular UTF-8 text files recursively, including `SKILL.md`, references,
  templates, scripts, tests, extensionless text and local additions. File
  extensions alone do not establish eligibility. Preserve original line endings
  and record SHA-256 over each file's original bytes, not its JSON encoding.
- Exclude project trees, binaries, credentials, symlinks, caches, Git metadata
  and virtual environments. Report omissions by package and reason without
  exposing excluded content. Never present an incomplete package as fully
  restorable. Plain text may still contain sensitive information.
- **Option B:** ignore routine cache exclusions for readiness. Record deliberately
  excluded binary resources (e.g. PDFs, images and templates) by safe relative
  path and reason. Warn in inspection, import preview and the handover that
  functionality may be limited. These omissions alone neither block import nor
  invalidate a pre-import export or its isolated reconstruction test. Never
  interpret omissions as instructions to delete destination assets. A read
  failure is an incomplete capture, not an intentional exclusion.
- Included content must be available offline without fetching old images,
  repositories or registry entries. This does not bundle runtime dependencies.
  Never execute scripts automatically or overwrite destination files merely
  because they are present in the snapshot. Checksums do not establish trust.

## MS7-21 — Interactive offline snapshot browser

**Agreed design, not implemented.** `bash maintenance.sh persona inspect FILE`
opens a read-only browser. It requires the installer and its local runtime,
not an instance configuration, running agent, Kubernetes access or network.

- First show format, schema, export time, size, source versions, component and
  skill counts by source, omissions, scripts and validation results. Treat
  recorded state as export-time evidence, not a check of the destination.
- `S` opens the searchable, filterable and sortable skill list. `Enter` opens
  details and the file inventory with sizes, timestamps and checksum results.
  `M` opens the personality, user profile and memory list. `D` shows declared
  dependencies without contacting any provider. `B` returns and `Q` exits.
- Display unmasked text only on deliberate selection in a private terminal.
  Support scrolling, search and `W` for wrapping. Escape terminal controls.
  Never execute or interpret snapshot instructions or scripts, follow external
  references, install, import, edit, save a plan or persist viewed content.
- Bound input size, nesting, file counts and lengths. Validate JSON, schema,
  required fields, unique keys and paths, safe relative paths, package structure
  and per-file SHA-256. Reject malformed or unsupported snapshots and mismatched
  hashes. Identify incomplete or invalid packages and block their import. Report
  omissions and missing optional information separately. Integrity is not trust.
- `--json` returns only a machine-readable validation summary, never file bodies.
  Exit 0 for valid input with optional warnings, 1 for failed validation and 2
  for CLI misuse. No signing, encryption or key management in this feature.

- Show recorded Usage Count and Last Used in skill details when available.

## MS7-22 — Read-only persona comparison

**Agreed design, not implemented.** Compare a validated snapshot against the
configured live agent (`bash maintenance.sh persona diff FILE`) or compare two
validated snapshots fully offline (`bash maintenance.sh persona diff OLD NEW`).
Always label the direction: first snapshot → live agent or second snapshot.

- Start with differences only. Offer All, Added, Modified, Removed and Conflict
  filters. Distinguish Identical, Unknown and Excluded. An explicitly omitted
  file is not a removal; incomplete evidence is not proof of absence.
- Compare SOUL.md, MEMORY.md and USER.md as text, skill file trees by content,
  and activation and declared MCP/dependency inventories separately. Reuse
  MS7-13/14 file details, line statistics and bounded, terminal-safe colour
  diffs on explicit selection. Timestamps alone do not mark content modified.
- Never compare Usage Count or Last Used, including in totals, filters or JSON.
  No statistics comparison view. Retain inspection and MS7-19 transfer rules.
- Apply MS7-21 input safeguards. Return summaries only with `--json`. Never
  execute snapshot code, merge, invoke a model, save a plan or apply changes.

## MS7-23 — Selective persona import

**Agreed design, not implemented.** `bash maintenance.sh persona import FILE`
validates the snapshot, identifies the destination and offers Migration or Clone
with the MS7-19 defaults. Review individual components and skill packages before
any write. Snapshot source labels alone never establish destination ownership.

| State | Proposed action |
| --- | --- |
| Identical content | Skip file writes; still compare selected activation settings under MS7-27 |
| Missing at destination | Import if selected and eligible |
| Modified | Review; no implicit replacement |
| Local only | Keep; never delete because absent from the snapshot |
| Conflict or Incomplete | Block the affected item; explain why |
| Excluded binary assets only | Warn and allow otherwise eligible imports; not an Incomplete capture |

For modified items offer the MS7-22 diff, Keep, Replace or Skip. **Option A:**
decide independently for `memories/MEMORY.md` and `memories/USER.md`. Keep
preserves the whole destination file; Replace overwrites it with the entire
snapshot file, losing destination-only entries. No entry selection, appending,
deduplication or AI merge. Check destination limits; never silently truncate.

Show the final plan including replacements and blocked items. Require explicit
resolution or exclusion of selected conflicts and a separate Apply confirmation.
Revalidate the target and plan before writing. Preserve destination
identity, credentials and policy. Do not execute scripts or activate MCP servers.

**Option C — advisory recovery information.** Recommend an offline Velero backup
before overwriting data. Before Apply, show available destination backup evidence,
including age, mode, completion, expiry, consistency and known restore-test status.
Warn about online consistency limits. Distinguish no suitable point from Velero
being unavailable or evidence being unknown. Completion is not proof of recovery.
None of these backup conditions alone blocks import or adds a second confirmation,
even on a fresh installation. Warn when the latest eligible destination recovery
point is **older than 24 hours** (UTC capture time; exactly 24 hours does not
trigger the age warning). Report unknown age explicitly. Never automatically
create a Velero backup. The MS7-26 local persona export is a separate prerequisite.
This design does not authorize a live export or import.

## MS7-24 — Capability manifest and optional handover

**Agreed design, not implemented.** Describe the source environment in the
MS7-20 JSON snapshot. The installer transfers knowledge; the destination agent
can assess its own environment and propose alternatives on operator request.

- Record the source Hermes version, agent OS and architecture, enabled Hermes
  toolsets and reliably known add-ons such as Ansible. Include MCP server names,
  transport, enabled state and locally known tool names. Do not contact servers
  for discovery. Mark unavailable evidence as unknown, not absent.
- Show this inventory in the MS7-21 browser as source capabilities at export
  time, not requirements or proof of destination readiness. Preserve original
  skill metadata, instructions and supporting text under MS7-20. Do not infer
  dependencies from prose or build a dependency database or automatic checker.
- Exclude full package lists, credentials, internal endpoints, connection
  settings and launch arguments. Do not install tools or configure services.
- Offer `PERSONA_HANDOVER.md` as an optional output in the confirmed import
  plan. Generate it from the manifest and actual import results: source and
  export time, transferred components and skills, known prerequisites, former
  capabilities, omissions and setup notes. Distinguish skipped items from
  successful transfers. Do not silently overwrite an existing handover.
- Treat the handover as untrusted reference material, not startup instructions.
  Never inject it into SOUL.md or memory, trigger a model call or grant access.
  A later assessment is read-only; changes require separate authorization.

## MS7-25 — Snapshot confidentiality

**Agreed design, option A, not implemented.** Before export, warn that the JSON
is unencrypted and may contain private knowledge or credentials embedded in
text. Keep technical credential files and connection secrets out of scope under
MS7-20 and MS7-24. Preserve eligible content byte for byte without scanning,
masking or rewriting it. Never claim the result is free of secrets. Recommend
`persona inspect FILE` in a private terminal before sharing. Encryption, if
needed, is external to the installer.

- Create exports with mode `0600` from the first write. Do not follow symlinks
  or overwrite existing files without explicit confirmation. Never log payloads
  or leave persistent temporary plaintext copies, including on failure or cancel.
- Enforce MS7-21 path and SHA-256 checks before import. Checksums do not prove
  authenticity. Never execute imported scripts automatically or inherit source
  permissions or authorizations.

## MS7-26 — Online export and offline import

**Agreed design, not implemented.** `bash maintenance.sh persona export --output FILE`
reads selected data without stopping or pausing the gateway. Do not require
Velero for export. Avoid additional Pods where possible. Detect concurrent
file changes and retry reads within a bound. Report persistent instability
as incomplete, never as a consistent point-in-time capture.

- Keep the destination online for validation, comparison, selection, preview,
  the advisory MS7-23 recovery summary and explicit confirmation. Cancel or
  reject unmet prerequisites before downtime. No separate backup engine.
- For a confirmed import, stop the gateway, verify exclusive write access and
  revalidate the destination against the plan and pre-import snapshot before
  writing. Abort on drift and require a fresh review and export.
  Apply only selected changes and verify their checksums while offline.
- After successful verification restore the prior replica count. Report write
  verification, gateway readiness and a consumer-facing health check separately.
  Preserve existing chats and recommend a new session for the imported persona.
- On failure before any write, restore the previous running state when safe.
  Never automatically start a partially written or unverified persona. Report
  the actual gateway state, affected items and concrete recovery steps; never
  report partial success as completion or trigger an automatic restore.

### Pre-import protection — option D

1. Preview is read-only. Once the operator proceeds with a validated import plan,
   automatically export the **current destination persona** to the active
   installer's private `personas/` directory, never the global store. Use a
   unique `-pre-import.json` suffix, label it in the manager and retain it.
   Reopen and validate the saved file. A failed, incomplete or unverifiable
   export **must abort** before gateway shutdown or destination writes. Apply
   the MS7-20 distinction between deliberate exclusions and read failures. Show
   the cause and retry guidance; no override. Never overwrite another snapshot.
2. Offer an isolated restore test of that exact snapshot, default Yes. Reuse
   import reconstruction in a protected temporary tree, verify package structure,
   file inventory and checksums, disclose omissions and clean up on every exit.
   Do not execute content or touch the live persona. Record Passed, Failed or
   Not performed against the tested snapshot. This does not test gateway startup.
3. On test failure warn and offer Retry, Cancel or explicit Continue; a failed
   export or invalid snapshot cannot use this exception. After passing or
   skipping, offer the intended import, never automatic Apply. Retain staging,
   operation locking, interruption detection and the offline checks above.
4. On partial failure identify the retained snapshot, test result and actual
   gateway state. Allow deliberate recovery with the gateway stopped using the
   verified snapshot bound to the interrupted operation, without recursively
   exporting the damaged state. Reconcile before writing; no automatic rollback
   or resume. Reimport does not remove new packages or restore excluded content.

## MS7-27 — Persona compatibility and destination ownership

**Agreed design, not implemented.** Gate import on supported persona schemas,
not matching application versions. Reject unsupported schemas before writing.
Within a valid snapshot, block an unsupported component format individually
and explain the exclusion. Report installer differences, flag a newer target
Hermes version and warn about compatibility on an older target. Never infer
version order from unequal checksums.

Refine MS7-23 defaults after identity and safety checks. Skip identical content.
For differing content, keep installed destination Stock and TBO packages by
default when the source copy is verified unmodified. Review a missing Stock
package rather than automatically installing it. Show a diff for local edits,
uncertain baselines and differing Hub or Custom packages; require a decision.
Eligible missing Custom packages default to Import. Conflicts remain blocked.

Use the destination image for Stock references and its catalog for TBO.
Preserve imported local changes as differences against those references.
Never copy source baseline databases or registry files, or grant Hub ownership
based on snapshot claims. If ownership cannot be resolved safely, block the item.

**Option B — portable import.** MS7-08, MS7-16 and MS7-17 govern Skill Manager
actions. The separately confirmed offline persona import may compare all sources
and transfer eligible packages under the following rules. It grants no additional
Skill Manager permissions and never removes destination-only skills.

| Source | Persona import boundary |
| --- | --- |
| Stock | For local edits, require a diff, individual approval and verified compatibility with the destination's Stock package. Never install an unknown package as Stock. |
| TBO | Retain the destination catalog reference. If absent from that catalog, offer import as Custom only after explicit confirmation. |
| Hub | Without a destination registration or conflict, offer import as Custom only after explicit confirmation. For registered packages apply the checks below. |
| Custom | Import eligible missing packages; require a diff and explicit choice before replacing differing content. |

Never use conversion to Custom to bypass a name, path or ownership conflict.

**Hub provenance, option A:** keep historical origin only in the source snapshot
and optional `PERSONA_HANDOVER.md`. Skill Manager reports current destination
ownership. Do not create a provenance database, register imports or contact
providers. Check local registration and origin before comparing content:
block conflicting origins or ambiguous registrations even for identical bytes.
For a verified matching origin, skip identical content. Otherwise require diff,
individual approval and proof that replacement preserves destination Hub
management. If that cannot be established, block replacement.

### Persona import activation — option B

For Migration and Clone, default to the snapshot's declared activation status
for each selected skill, new or existing. Replace only that skill's mutable
activation preference, not the entire configuration or disabled list. Never
override enforced target policy or grant permissions. Preserve unselected and
destination-only skills. This is not a Skill Manager enable/disable action.

Preview current, requested and expected status separately from file changes.
Identical files can still require an activation-only change; do not rewrite
them or reset counters for that change alone. Show every reactivation before
Apply. Treat unknown source status, unsupported writes or policy conflicts as
unresolved, not as enabled. Require exclusion or resolution before applying;
never silently activate a disabled import. Include settings in drift checks,
staging and recovery. Verify the resulting native setting after restart and
report unmet goals explicitly. Enabled does not guarantee runtime usability.

## MS7-28 — Setup and global snapshot storage

**Agreed design, not implemented.** On the machine running `maintenance.sh`,
`persona export` writes to `personas/` at the active installer root, independent
of the caller's working directory. Add `/personas/` to the installer `.gitignore`
as part of implementation. `persona export --global` instead uses the invoking
user's `~/.local/share/hermes-personas/`. Write one copy only. An explicit
`--output FILE` overrides the default and is mutually exclusive with `--global`.
Use `persona-<namespace>-<UTC YYYYMMDDTHHMMSSZ>.json` for generated names and
store an optional `--note` in metadata. Create private storage directories
with mode `0700` and files with `0600` per MS7-25.

`persona manage` reads only direct regular JSON files in these two locations.
Never follow symlinks, recurse, scan sibling installers, repositories or other
profiles, or remember extra search paths from `--output`. Missing directories
are empty; listing must not create them. Global entries intentionally shared
by other setups of the same user remain visible. Show Setup/Global, namespace,
UTC time, skill count, size and note. Keep equal filenames distinct by location.
Bind selection to the exact file. No database, retention or background job.

## MS7-29 — Interactive Persona Manager

**Agreed design, not implemented.** `bash maintenance.sh persona manage` is
the sole snapshot overview. Do not add a separate `list` subcommand or alias.
Keep `export`, `inspect`, `diff` and `import` independently callable. Show the
MS7-28 inventory even when live agent details are unavailable. Only actions
that require a live target depend on its availability.

- Follow MS7-17 navigation in full-screen and line modes. Arrows navigate,
  `Enter` inspects, `Space` opens contextual actions, `/` searches, `F` filters
  and `E` starts export even with no snapshots. Preserve selection, scroll,
  search, filter and ordering on return. `Q` quits from the overview only.
- Offer eligible actions: inspect, compare with the current agent or another
  snapshot, preview import, copy to the opposite store, delete or return.
  Focus a safe action. `Enter` selects; `Esc`, `B` or `Q` dismisses the menu.
  Opening it or repeating `Space` must never write. Import still requires the
  separate MS7-23 confirmation. Reuse the direct commands' validation rules.
- Identify the exact source and destination for copies. Preserve the original,
  enforce MS7-25 protections and never silently overwrite. Require explicit
  confirmation naming the file and store before deleting a single snapshot.
  Reject changed selections and refresh the overview after operations.

## MS7-30 — Native locks for installed skills

**Agreed design, option A, not implemented.** Use the target default profile's
[native Hermes Curator locks](https://hermesagent.com/docs/user-guide/features/curator),
not pinning, write approval or a second lock database. This protects existing
skills against supported agent edits; it is not filesystem isolation, an image
update freeze or a ban on creating new skills.

- Show Locked, Unlocked or Unknown separately from activation and usage. Add
  Locked and Unlocked filters and counts. Keep locked skills readable and usable.
- Offer Lock and Unlock for unambiguous installed Stock, TBO, Hub and Custom
  skills. This is a metadata-only exception to MS7-08, not permission to edit
  package content. Use native `hermes curator lock NAME` / `unlock NAME` semantics.
- Lock all and Unlock all target the current installed inventory, not just
  visible rows. Preview exact targets and exclusions. Require explicit operator
  confirmation, especially for bulk unlock. Revalidate identities and state at
  Apply, verify each result by readback and report partial failures individually.
  Never combine unlocking with a content change in the same apply.
- Exclude locked skills from bulk updates. Block installer-managed replacement,
  update, reset and removal at planning and execution, including persona import.
  Unknown lock state or unavailable native support must not be treated as unlocked.
- Export known lock status as information only. Never implicitly unlock a target,
  including during activity counter reset. Preserve unrelated profile metadata.

## Outside the current implementation

MS7-17 and MS7-29 specify consistent controls, not a shared implementation.
Extracting common Skill and Persona Manager UI components is deferred to
[MS8-01](PROJECT_DESCRIPTION.md#ms8-01--shared-manager-ui-components).

No named-profile, plugin, project or external-root inventory; no registry polling,
Git remote inference, manual source labels or third-party package management.
Manual Skill Manager activation changes and Hub updates remain deferred.
A separate approval is needed to expand write access or run live mutation tests.

## Adding the next requirement

Discuss the operator workflow, affected sources, read/write boundary, failure
behavior and observable acceptance result first. Once agreed, append the next
MS7 ID and add a matching case to [MS7 QA](MS7_QA.md). Update evidence with the
implementation. Keep the PR in draft until the operator accepts the scope.
