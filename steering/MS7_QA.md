# MS7 — Skill Manager acceptance record

**MS7 acceptance criteria.** The v0.7.2 results below are historical. See the
[Persona verification matrix](PERSONA_QA.md) for the v0.8.0 baseline and the
[live round trip](PERSONA_QA.md#live-round-trip). Pending
means operator sign-off is outstanding, not that no tests have run.

Use the IDs in [MS7 requirements](MS7_SKILL_MANAGER.md). The [operator manual](../docs/CMD_MAINTENANCE.md#tbo-skill-manager)
explains the commands. [Skill QA](SKILLS_QA.md) covers the separate question of
skill content and delivery quality. A passing inventory test does not qualify
live writes, recovery or the behavior of an installed skill.

## Acceptance matrix

The inventory baseline in [PR #42](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/pull/42)
is extended by [PR #43](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/pull/43).
The test links identify relevant coverage, not proof of every live scenario.

| ID | Check and expected result | Isolated coverage |
| --- | --- | --- |
| MS7-01 | Help retains `--initial`, omits `--demo`; the removed flag exits 2 before configuration access. | [Screen](../tests/test_skill_screen.py), [selection](../tests/test_skill_selection.py) |
| MS7-02 | Confirm full names in both modes and previews. At 62 columns the longest catalog name and source remain visible. Inspect state and action on the second row. | [Screen](../tests/test_skill_screen.py), [live](../tests/test_skill_live.py) |
| MS7-03 | Mix nested, disabled, installed and absent packages. Check summary totals, distinct paths, and agreement between filter and conflict count. | [Inventory](../tests/test_skill_inventory.py) |
| MS7-04 | Check a Hub registration, unknown provider, uncatalogued `tbo-` name and a catalog match without delivery history. No origin claim from the prefix alone. | [Inventory](../tests/test_skill_inventory.py), [live](../tests/test_skill_live.py) |
| MS7-05 | Exercise a local edit, support-file edit, image change, divergent edits and missing baseline. Cache-only changes must not appear as edits. | [Inventory](../tests/test_skill_inventory.py), [screen](../tests/test_skill_screen.py) |
| MS7-06 | Disabled names and paths remain listed and searchable. When policy status is unavailable, inspect for Unknown rather than a positive enablement claim. | [Inventory fixtures](../tests/test_skill_inventory.py); unavailable reader still needs live qualification |
| MS7-07 | Cycle filters, search by category and source, inspect details and quit. Verify Modified includes Diverged and Hub includes registered providers. | [Inventory](../tests/test_skill_inventory.py), [live](../tests/test_skill_live.py) |
| MS7-08 | Reject noncatalog packages in TBO batches, conflicting Hub aliases, nested collisions and duplicate names. Check separate Stock and lock plans under MS7-16 and MS7-30. | [Inventory](../tests/test_skill_inventory.py), [apply](../tests/test_skill_apply.py) |
| MS7-09 | Check cancel, save, reopen, clear, target drift, changed files, abandoned staging and lost acknowledgements. No implicit apply or blind retry. | [Apply](../tests/test_skill_apply.py), [selection](../tests/test_skill_selection.py) |
| MS7-10 | Check invalid paths, symlink markers, malformed locks, private fixture strings and a package named like a confirmation panel. Verify no private content is displayed or action confirmed by a name. | [Inventory](../tests/test_skill_inventory.py) |

## Pending acceptance — MS7-11

**Specification only.** Use disposable fixtures for [metadata and sorting](MS7_SKILL_MANAGER.md#ms7-11--package-metadata-usage-and-sorting).

1. Cover Stock, TBO, Hub and Custom packages, duplicate names, absent packages,
   explicit zero, missing fields, malformed values and an unreadable usage file.
   Inventory remains usable. Unknown usage never appears as zero or as never used.
2. Verify UTC conversion, list and detail precision, narrow layout and the three
   learning fields. Change a nested reference and a generated cache separately;
   only the reference affects package count, size or latest modification time.
3. Cycle all seven orders with `O` while filtered. Check numeric order with
   0, 2 and 10, unknown values last, stable ties and unchanged plan selections.
4. Open details, sort and quit. Compare telemetry and saved plan bytes before
   and after. Changing only telemetry must not affect eligibility or stale a plan.

## Pending acceptance — MS7-12

The existing state tests cover part of the [comparison design](MS7_SKILL_MANAGER.md#ms7-12--current-reference-and-comparison-evidence).
The following checks remain open for the reference display:

1. Use Stock and TBO fixtures with three distinct fingerprints but only two
   current packages. Expect `Diverged`, three `Different` results and no request
   for historical files, network sources or recovery media.
2. Remove the baseline. Both historical comparisons must be `Unknown`. Verify
   that direct equality and inequality remain distinguishable. Make a current
   package unreadable and check that no equality is inferred from missing data.
3. Check a running image, tagged checkout, untagged commit and locally edited
   checkout. Verify reference labels and ensure that inspection changes neither
   package, existing evidence nor plan. Do not attribute edits to an author.

## Pending acceptance — MS7-13

Use disposable Stock and TBO packages for the [file comparison](MS7_SKILL_MANAGER.md#ms7-13--file-inventory-and-change-statistics).
These are planned checks, not recorded passes.

1. Include nested files covering all six states. Verify the default differences
   view, `F` toggle, full paths on narrow terminals and unchanged package totals.
2. Set distinct known modification times on each side. Check UTC to the second,
   including a date boundary. A missing local file shows no installed time.
   Changing timestamps alone must not change state or planned actions.
3. Check line direction with added, removed and edited text. Binary and over-limit
   files must not report fabricated zeroes. Mark incomplete line totals partial.
4. Verify Update and Reset previews against the decision table, including blocked
   paths. Confirm no eager content transfer at startup, persistent diff or write.

## Pending acceptance — MS7-14

Use synthetic Stock and TBO fixtures for the [diff viewer](MS7_SKILL_MANAGER.md#ms7-14--on-demand-color-unified-diff).
No live content or credentials are required. These checks are pending.

1. Verify list, detail and file shortcuts, single-file and all-files scope,
   reference-to-installed direction, three context lines and hunk navigation.
2. Check colors, monochrome and `NO_COLOR`. Toggle `W` on a long line, scroll
   horizontally, search, resize and return. Confirm no text becomes inaccessible.
3. Use a harmless mock token and terminal escape sequences. Verify unmasked
   text only after explicit request, inert controls and no log, plan or file writes.
4. Exercise binary files, symlinks, input and aggregate output limits at and
   beyond each boundary. Every omission must be visible. No Hub or Custom diff.

## Pending acceptance — MS7-16

Test the [Stock adapter](MS7_SKILL_MANAGER.md#ms7-16--native-hermes-adapter-for-stock-actions)
in disposable profiles using the actual Hermes implementation for each supported
version. No version is qualified by this design decision alone.

1. Verify unsupported versions, missing functions, incompatible metadata and a
   version change between plan and apply prevent writes but not inspection.
2. Verify ambiguous ownership, Hub aliases, external shadows, unsafe paths,
   concurrent changes and stale plans block writes. Stock must not enter the
   TBO writer, bulk update, install or removal paths.
3. Run both MS7-18 strategies. Compare the full result and verify that the
   native baseline and shipped reference list describe only the image package.
   Confirm no global sync during apply and unchanged unrelated packages, usage
   records and Hub registrations. Then test a separate native sync against a
   changed image fixture and document how retained additions are handled.
4. Interrupt between package replacement and tracking updates. Require explicit
   reporting of the uncertain result, retained evidence and no automatic retry.

## Pending acceptance — MS7-17

Test the [contextual menu](MS7_SKILL_MANAGER.md#ms7-17--contextual-skill-actions-and-tbo-plans)
in terminal and line mode using disposable profiles. These are planned checks.

1. Exercise every source and state, including unsupported Stock, conflicting
   ownership, disabled actions and an enabled Ansible bootstrap. Check both the
   displayed choices and direct shortcuts. No menu key may bypass a restriction.
2. Open with Space, press Space again and try the default Enter selection.
   No change is staged. Verify arrow selection and direct keys produce the same
   plan. Test `U`, `R`, `X` and `Q` separately in list and menu contexts.
3. With multiple actions pending, filter and sort, inspect a diff, cancel,
   replace one choice and clear another. Check focus, scroll position, remaining
   selections and totals. No plan is written before explicit save.
4. Compare preview totals and named losses against the fixture trees. Verify
   Back, Quit and Save; reopen the saved plan. Only separately confirmed apply
   may write. Reject stale or legacy plans without migration or loss of evidence.

## Pending acceptance — MS7-18

**Specification only. No implementation, test pass or live approval claimed.**
Exercise each case independently for Stock and TBO with disposable packages
once the corresponding execution path is agreed. See the [decision table](MS7_SKILL_MANAGER.md#ms7-18--update-or-reset-for-packages-with-local-only-files).

1. Prepare an unchanged file, an edited reference file, a missing reference file
   and a local-only file. Check that the preview names the reference and lists
   the exact effects. Verify that Enter alone never chooses a strategy and
   cancellation preserves the existing plan and all installed bytes.
2. Save and reopen each choice separately. After confirmed apply, compare the
   complete tree: Update keeps the additional file byte-for-byte; Reset removes
   it. Both restore the missing file and overwrite the edited reference file.
3. Change the target, reference, or a local-only file after planning. Each must
   block stale apply. A file/directory collision must not trigger silent deletion.
4. Verify bulk updates bypass neither the individual choice nor the recovery
   confirmation. Hub and Custom packages remain untouched.
5. Remove a previously shipped file from the new reference only. With the
   installed tree still identical to the old baseline, verify bulk `U` skips
   the package. Repeat with a local edit to that file and without historical
   hashes. In each case show its path, require an individual choice, preserve
   its exact bytes on Update and delete it only on confirmed Reset.

## Pending acceptance — MS7-19

Use one synthetic snapshot on separate disposable destinations for both
[import modes](MS7_SKILL_MANAGER.md#one-snapshot-two-import-modes).

1. Verify Migration preselects the user profile and Clone makes it opt-in.
   In both modes preview the mandatory reset. Seed nonzero source and target
   statistics; verify installed and replaced skills have zero use, view and
   patch counts and no previous last-event timestamps before restart. Confirm
   Keep, Skip and unrelated entries remain unchanged. Never copy source ledgers.
2. Verify that absent components are reported, deselected data stays untouched
   and cancellation makes no changes. Preserve destination identity and policy.
3. Check that project files, binaries and credentials stay out and no MCP
   connection starts. Verify knowledge and skill discovery in a new session,
   report missing dependencies and distinguish copied files from working capabilities.

## Pending acceptance — MS7-20

Use disposable packages to test the [JSON export](MS7_SKILL_MANAGER.md#ms7-20--persona-export-format-and-skill-contents).
Distinguish isolated round trips from the historical Kubernetes preview below.

1. Cover every source, unchanged Stock, a modified skill, disabled packages,
   nested categories and a catalog-only entry. Verify the installed files,
   not the reference files, are captured and the absent entry is not bundled.
2. Round-trip Unicode, CRLF, missing final newline, extensionless text, local
   references and scripts through JSON. Compare paths, bytes and SHA-256 values
   offline. Check a sentinel proving no script ran and no target was overwritten.
3. Use synthetic credential, project, binary, symlink, cache, Git and virtual
   environment fixtures. Confirm their contents are absent and omissions are
   reported. A partial package must not be described as fully restorable.
4. Verify cache exclusions cause no readiness warning. Exclude PDF and template
   fixtures, report relative paths and reasons, allow import with a warning and
   preserve existing destination assets. Verify these exclusions alone do not
   fail pre-import export or isolated reconstruction. A missing SKILL.md blocks
   the package; a read error must still abort the pre-import export.

## Pending acceptance — MS7-21

Test the [offline browser](MS7_SKILL_MANAGER.md#ms7-21--interactive-offline-snapshot-browser)
with synthetic snapshots. Record line and full-screen results separately.

1. Without a configured instance, agent or network, open the overview, filter
   and sort skills, inspect files, browse memory and dependencies, search text,
   toggle wrap, return and quit. No content should appear before explicit selection.
2. Verify summary-only JSON and exit codes for valid input, warnings, invalid
   input and CLI errors. Distinguish omitted files from corrupted files.
3. Reject duplicate keys and paths, unsafe paths, unknown schemas, missing
   required fields, altered bytes and excessive inputs. Identify incomplete
   packages without presenting them as ready to import.
4. Include inert script and terminal-control fixtures. Verify no execution,
   network access, persistent output, saved plan or modification of input bytes.

## Pending acceptance — MS7-22

For [persona comparison](MS7_SKILL_MANAGER.md#ms7-22--read-only-persona-comparison):

1. Compare snapshot → agent and offline snapshot → snapshot. Reverse inputs
   and verify Added/Removed direction, filters, conflicts and omission handling.
2. Change only Usage Count and Last Used. Expect no differences or statistics
   comparison in the UI or JSON; confirm both remain visible in inspection.
   Timestamp-only changes must not count as content edits.
3. Check text and skill changes, line counts, activation and dependencies.
   Verify bounded, escaped diffs, summary-only JSON and no writes or execution.
   Reject invalid snapshots and distinguish unavailable data from removal.

## Pending acceptance — MS7-23

For [selective import](MS7_SKILL_MANAGER.md#ms7-23--selective-persona-import):

1. Verify both mode defaults, every state and action, and a read-only preview.
   Preserve local-only items and block incomplete or ambiguously owned packages.
2. Keep MEMORY.md and replace USER.md, then reverse the choices. Check exact
   bytes, no merged entries, no model calls and rejection rather than truncation
   for oversized replacements.
3. Reject stale plans and unconfirmed writes. Verify cancellation leaves data
   unchanged. Check target identity, policy, credentials and MCP remain intact.
4. Exercise offline, online, expired, missing and inaccessible backup evidence.
   Verify accurate advice before the regular Apply confirmation, no automatic
   backup, no extra acknowledgement and no backup-only block on replacement.
5. Test the latest eligible destination Velero point below, at and above 24h.
   Only the last triggers an age warning. Report unknown age separately; never
   let a newer failed or foreign backup hide the warning.

## Pending acceptance — MS7-24

For [capabilities and handover](MS7_SKILL_MANAGER.md#ms7-24--capability-manifest-and-optional-handover):

1. Distinguish agent and installer platforms. Test known, disabled and unknown
   MCP/tool inventories without network discovery. Exclude fixture credentials,
   internal endpoints, launch arguments and full package inventories.
2. Verify offline browsing labels source evidence correctly. A skill without
   declarations retains its instructions; no dependency verdict is inferred.
3. Exercise opt-out, cancellation, existing handover and partial import. Check
   generated Markdown against actual results and omissions. Verify no automatic
   context injection, model call, installation or MCP configuration change.

## Pending acceptance — MS7-25

For [snapshot confidentiality](MS7_SKILL_MANAGER.md#ms7-25--snapshot-confidentiality):

1. Verify the pre-export plaintext warning. Preserve a harmless token-like
   fixture in eligible prose exactly but exclude dedicated credential files.
   Check logs and errors for leaked fixture content.
2. Verify mode `0600` even with a permissive umask, refusal of symlink targets,
   no silent overwrite and no temporary plaintext after success, error or cancel.
3. Reject unsafe paths and checksum mismatches before import. Verify no script
   execution, permission inheritance or changes to destination authorizations.

## Pending acceptance — MS7-26

For [online export and offline import](MS7_SKILL_MANAGER.md#ms7-26--online-export-and-offline-import):

1. Export without Velero or gateway interruption. Simulate transient and
   persistent changes; verify bounded retries and explicit incompleteness.
2. Verify preview and cancellation cause no downtime. An unavailable Velero
   check must not bypass normal confirmation or prevent an eligible import.
   Reject competing writers and post-confirmation drift before any write.
3. Check offline writes and checksum verification precede replica restoration.
   Verify chat preservation and distinguish readiness from consumer health.
4. Inject interruption, partial writes and checksum failures. Check recovery
   guidance, no unsafe restart, no automatic restore and no false success.
5. Simulate an unwritable local store, full disk, unstable capture and invalid
   readback. Require hard abort with no override, downtime or live writes.
6. Verify setup-local retention and labeling. Test the exact saved snapshot
   in isolation, including success, skip, retry, failure, explicit continuation,
   cancellation and cleanup. No test outcome implicitly confirms Apply.
7. Interrupt a write. Verify controlled stopped-gateway recovery from the bound
   snapshot without recursive export or automatic rollback. Reject stale or
   substituted snapshots and report limits of persona-only recovery.

## Pending acceptance — MS7-27

For [persona compatibility](MS7_SKILL_MANAGER.md#ms7-27--persona-compatibility-and-destination-ownership):

1. Vary installer and Hermes versions independently of schema support. Reject
   unknown schemas before writes and isolate unsupported component formats.
2. Verify Keep for installed targets with unchanged Stock/TBO sources, Review
   for missing Stock or differing local edits and Import for eligible missing
   Custom packages. Never rank versions by hash or trust ambiguous ownership.
3. Check post-import differences against destination references and confirm
   no source baseline database, registry or Hub ownership was adopted.
4. Compare both managers on the same fixtures. Confirm reviewed Stock edits
   require destination compatibility and unknown Stock is not installed as Stock.
   Test opt-in Custom import for uncatalogued TBO and unregistered Hub packages.
   Reject collisions even with confirmation. Preserve destination-only skills,
   registered Hub ownership and Skill Manager write restrictions.
5. Verify an unregistered Hub import appears as Custom, with historical origin
   only in the snapshot and optional handover. For registered targets, reject
   conflicting or ambiguous origins even with identical content. Test same-origin
   Skip and refusal of replacement until registration preservation can be proven. Verify no provider
   requests, new registration or local provenance database.
6. In both modes verify source activation for new and existing selected skills
   in both directions. Include identical content with different preferences:
   preview reactivation, verify native status after restart and preserve files
   and counters for activation-only changes. Test policy denial, unknown status,
   configuration drift and unsupported writes. Never silently enable a skill
   or alter unrelated settings, destination-only skills or enforced policy.

## Pending acceptance — MS7-28

For [snapshot storage](MS7_SKILL_MANAGER.md#ms7-28--setup-and-global-snapshot-storage):

1. Invoke from outside the checkout. Verify setup default, Git exclusion,
   global opt-in, explicit output, mutually exclusive flags, timestamp, note,
   private modes and exactly one output per export.
2. Use two installer roots and a shared per-user store. Verify each manager shows
   only its own setup plus global entries. Exclude nested files, symlinks,
   foreign profiles and arbitrary output paths. Do not create missing stores.
3. Give both stores identical filenames with different contents. Verify source
   labels and exact selection for inspection, comparison and import preview;
   selecting import must not write or interrupt the gateway.

## Pending acceptance — MS7-29

For the [Persona Manager](MS7_SKILL_MANAGER.md#ms7-29--interactive-persona-manager):

Assess observable behavior only. Shared UI components are not an MS7 release gate.

1. Verify one `manage` overview, no separate listing command, and direct export,
   inspect, diff and import. Test offline browsing and export from an empty view.
2. Check MS7-17 navigation in both modes, preserved filters and selection, safe
   defaults, repeated Space, cancellation and import preview without writes.
3. Exercise copying in both directions, collisions, changed selections and
   explicit deletion with duplicate filenames. Check private modes, unchanged
   originals on copy, isolation of the other store on delete and refreshed rows.

## Pending acceptance — MS7-30

For [native skill locks](MS7_SKILL_MANAGER.md#ms7-30--native-locks-for-installed-skills):

1. Exercise all sources and disabled skills. Verify filters, counts and native
   readback after confirmed individual and bulk changes. Verify cancellation,
   hidden rows, identity drift, ambiguous names, unsupported versions and partial
   failures. Preserve usage, pins, activation and unrelated profile settings.
2. Verify a locked skill remains readable, agent edits are refused and installer
   plans, stale Apply, bulk updates and persona replacement respect locks.
   Neither imported metadata nor counter resets may unlock a destination skill.
3. Verify Lock all does not lock a subsequently created skill. Unlock all must
   require confirmation and must not apply package edits in the same operation.

## Recorded evidence

### v0.7.2 qualification

| Revision | Verified | Limits |
| --- | --- | --- |
| [cd292e9](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/commit/cd292e958e0c0ef30812d0781fd50dfd450a463e) | The Kubernetes preview matched all 255 files and executable bits. Hermes v1.0.8: TBO install/remove, individual locks, TBO and Stock Update/Reset, persona export, inspection, comparisons, cancellation, Clone and Migration. After cleanup all 58 skills matched the initial content, sources and activation. | OIDC initiation only, not a browser callback. Online and offline backups completed; the destructive restore stopped at confirmation. |
| [9229932](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/commit/92299328554ded4711392a60542a4985368f9cbb) | Python 3.14.9: 724 passed, one opt-in large-disk fixture skipped. Migration and Clone now reject registered Hub changes and hidden package files in preview, leaving eligible siblings selectable. | Both fixes tested locally, not deployed to the preview. |

**Release preparation, 2026-12-25.** Re-ran the unchanged `9229932` code
and tests on Python 3.14.9 during the documentation update. With
`HERMES_LARGE_BACKUP_TEST=1` and `PDF_CREATE` pointing to the native PDF
script, `python -B -m unittest discover -s tests` passed all 725 tests
with no skips in 516.6 seconds. The 100,001-entry backup fixture tests
the payload locally, not a Kubernetes restore. All 25 CLI help invocations
passed. A disposable Git fixture switched the installer from v0.7.1 to the
candidate and back, and excluded draft releases from selection. It used
local source trees and a simulated release listing, not a published tag.

Do not infer qualification of other Hermes images from v1.0.8. Outstanding
live scenarios include v1.1.0 upgrade and adapter compatibility, bulk locks,
credential rotation, the standalone restart command and destructive recovery.
The per-ID checklists above remain acceptance criteria, not blanket passes.

### Earlier inventory preview

| Stage | Revision and result | Limits |
| --- | --- | --- |
| Implementation | [647e646](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/commit/647e646f475903eb346ec1b657699613d6a89311) added live inventory. [f3201ee](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/commit/f3201eea233e915ef13c8676e57212604ffaf17c) integrated v0.7.1. | Draft, not a released patch. |
| Isolated | Combined revision: 496 passed, one opt-in large backup fixture skipped. Focused MS7 documentation check: 55 skill tests passed on Python 3.14.9. | Apply used disposable fixtures. The skipped backup test is not a pass. |
| Live, read-only | Inventory preview at `647e646`: confirmed source counts, Installed filter, search, Stock details and quit. Combined revision `f3201ee`: confirmed the list still opened, quit without saving, unchanged protected-state metadata and gateway readiness. | No live apply, recovery exercise or proof of platform-specific availability. No operator data or fixed site counts required for reproduction. |
| Operator acceptance | Positive feedback on the inventory preview. Further requirements expected. | Not final acceptance. Do not mark MS7 reached. |

## Reproduction and follow-up

Use a trusted isolated checkout, without operator credentials or cluster access.
Review test code before executing. Record the exact revision, Python version,
local changes, command, pass count and skips. These commands do not approve a
live operation.

```sh
git rev-parse HEAD
git status --short
python3 -B -m unittest discover -s tests -p 'test_skill*.py' -v
python3 -B -m unittest discover -s tests -v
```

Additional fixtures have their own prerequisites. See [Skill QA](SKILLS_QA.md).
For an approved live preview, verify the saved target, checkout, profile and
protected-state metadata. Open `bash maintenance.sh skill manage`, compare the
summary with an independent inventory, inspect a read-only row, then quit with
`Q`. Recheck saved state and gateway readiness. Do not save or apply a plan.

Before closing MS7, record any added requirements, verify the final candidate,
review remaining skips and live coverage with the operator, and record the
acceptance decision. Keep untested scenarios explicit. A draft update does not
authorize deployment, merge or publication of a release.
