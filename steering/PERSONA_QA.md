# Persona Manager — verification matrix

Baseline: installer v0.8.0 (`6806e1b`). Runner: Debian 13, Linux, Python 3.14.9.
The installer version does not identify the gateway image. See the [operator guide](../docs/CMD_MAINTENANCE.md#persona-manager), [requirements](MS7_SKILL_MANAGER.md) and [full acceptance cases](MS7_QA.md).
The v0.7.2 Kubernetes trial in the acceptance record is historical, not a pass on the current deployment.

## Operator path and evidence required

| Case | Goal | Observable result | Separate boundary |
| --- | --- | --- | --- |
| P01 | MS7-28/29 | Open `persona manage` offline; distinguish Setup and Global even with identical names. Browsing never creates a store. | Does not establish live access. |
| P02 | MS7-19/20/24/25 | Export one private plaintext snapshot after warning. Verify installed text bytes, hashes, omissions and capability metadata. | A valid document need not contain every dependency or asset. No automatic redaction. |
| P03 | MS7-21 | Inspect summary, validate schema and reject tampering without disclosing contents. | Summary is not a backup. |
| P04 | MS7-21/24 | Explicitly open memory, skills and capability details; no execution. | Declared capability is not connectivity. |
| P05 | MS7-22 | Compare two files in both directions. Ignore activity-only changes. | Incomplete data is not removal. |
| P06 | MS7-22/27 | Compare with destination; verify native activation and memory evidence. | Do not infer native defaults when the adapter declines a version. |
| P07 | MS7-25/28/29 | Copy between stores without replacement. Reject stale selection. Delete exactly the confirmed item. | Never delete a retained recovery point. |
| P08 | MS7-19/23/26/27 | Preview Migration versus Clone, activation, policy and counter effects. Cancel without writes. | Preparing a local recovery file is a distinct step; never implies Apply. |
| P09 | MS7-26/27 | Verify offline changes, interrupted recovery and retained evidence. | Live acceptance requires a named test destination, verified recovery coverage, explicit downtime approval and consumer checks. |

## MS8-01

Shared terminal session, layout and diff helpers already exist. Preserve manager-specific ownership and transfer decisions. Test repeated Space, Enter, Esc, shortcuts, filters and return selection in both interfaces. Never equate a rendered menu with safe dispatch.

## Scope of the v1 adapter

The v1 envelope only permits three component paths. Reject malformed or unknown
paths as invalid input, not as optional data. This differs from a valid component
that cannot be applied because the destination lacks capacity or evidence.
The current schema has no independent component-format discriminator. Future
format support needs an explicit compatibility contract; do not silently drop
unrecognized fields. Missing Stock is not permission to install a package from
a snapshot. The installer currently refuses it without an installed identity.

## Visual acceptance (MS8-01)

The initial preview passed navigation tests but failed operator review: raw
snapshot rows had no headings, column alignment or useful selection context.
Keyboard coverage alone is not visual acceptance. Use Skill Manager as the
reference rather than inventing a separate palette or card layout.

- Compare both real terminal captures at the same size, including a compact
  terminal, the operator’s approximately 114×21 layout and a wide screen.
- Match title, target and inventory regions, aligned headings, selection
  marker, status colours, left-side shortcuts and right-side state. Distinguish
  offline, configured and verified live access. Show UTC and human-readable
  sizes. Maintain identity across sorting, search, resize and navigation.
- Actions start at the top. Group by purpose. Restrict highlighting to the
  action column and show the selected file and consequence to the right.
  Enter never performs Copy or Delete. Check Esc, repeated Space and Back.
- Inspect and Compare must preserve context and use the shared file viewer.
  Check that narrow and line-mode fallbacks remain usable. Do not expose
  private file bodies in the overview or include real snapshots in evidence.
- Review Export, Import, preview and final confirmation separately before
  claiming parity throughout the workflow. No operator acceptance implied.

## Execution record

- `test_persona_terminal.py`: isolated terminal tests reproduced exit on
  shrink to 22×5 and selection drift after filtered Global → Setup copy. Both
  passed after the manager corrections. No live stores or gateway involved.
- `test_persona_acceptance.py`: synthetic Clone, Migration, offline interruption,
  bound recovery and two-store selection covered. An unrelated chat sentinel
  survived. This does not prove a running gateway or browser login.
- `tests/native_fixture.py`: opt-in source-contract test. The initial focused
  run passed 72 tests using the exact 1.0.8 Git source with a synthetic build
  stamp and runner dependencies. It is not the original container image.
  Normal discovery retains the runner checks. [PR #55](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/pull/55)
  added separate checks for 1.1.1. Never substitute one build's evidence for another.

### Combined offline run

197 tests passed without skips in 67.658 s on the combined candidate. Scope:
all `test_persona*.py` modules plus `test_skill_stock`, `test_skill_stock_flow`,
`test_skill_locks` and `test_skill_transport` under the source pin described
above. Not full installer discovery. The sandbox used disposable homes, Linux
Landlock and seccomp. An initial run denied directory traversal needed by the
fixtures (11 failures, 35 errors); allowing directory listing without adding
file read access resolved the harness issue. No product gate was relaxed.

| Requirement | Evidence added |
| --- | --- |
| MS7-19/23 | Missing components reported before selection; whole-file decisions and activity reset checked. |
| MS7-20/21/25 | Dedicated credential paths rejected before destination lookup. Eligible plaintext remains unredacted. |
| MS7-22/24 | Comparison and handover distinguish unavailable, empty, enabled and disabled MCP evidence. |
| MS7-26/28 | Interrupted publication, bound offline recovery, duplicate names and separate store selection checked. |
| MS7-27 | Replacement requires private diff then individual confirmation. Version direction and current/requested/expected activation shown separately. |
| MS7-29/MS8-01 | Full-screen and line interactions exercised. Remaining shared UI refactoring is not MS7 acceptance. |

### Final focused regression run

After integrating PR #55, 255 tests passed without skips across 25 modules
for each of the 1.0.8 and 1.1.1 source revisions. Both runs used disposable
Linux sandboxes, synthetic install stamps and the runner's dependencies.
The 1.1.1 run used commit `4f19896848cf7d09d934ec99c12f1c2e6c7de6ec`
in place of the fixture's default 1.0.8 pin, with matching stamp metadata.
Coverage included Persona, Stock, locks,
transport, both terminal managers and shared screen navigation. This was not
full installer discovery. After the live exercise, regression tests caught two
cases: destination-only files prevented activation-only changes, and short
terminals lost filter labels even when space was available. Both fixes were
verified offline, not deployed to the live test installation.

## Live round trip

Tested the candidate runtime on a dedicated Kubernetes installation using the
official Hermes 1.0.8 image. No image changes were needed. The terminal check
and the live import were separate: the former exercised list selection,
Actions, Inspect, Escape and Quit; the latter used the public maintenance CLI.

| Check | Observed result |
| --- | --- |
| Export and inspection | One component and 58 skills. No limited or blocked skills or read errors. Live diff: zero. |
| Migration cancellation | Cancelled before Prepare. No journal or restart. |
| Offline backup | 11 of 11 objects; matched claim, payload and completed snapshot. No warnings or errors. |
| Import | Reconstructed the pre-import snapshot in isolation. Imported only a comment in the existing `SOUL.md`. A fresh export after restart matched the expected bytes; live diff: one. |
| Inverse import | Reconstructed again and imported the original `SOUL.md`. A fresh export matched the original bytes; live diff: zero. All 58 skill package digests and enabled states matched after both imports. |
| Final checks | One ready gateway, same bound claim, no helper or pending journal. Doctor: 30 OK, no warnings or failures. Skipped installer SSH transport, inactive native password Secret and effective agent PATH/aliases. HTTPS and OIDC login initiation verified. |

Two harness issues were corrected before the successful runs: the preview
initially blocked the read-only PVC list, and the backup rehearsal lacked the
Ansible seed templates needed to compare deployed settings. Neither failure
required a product change. Temporary exports were removed; the two private
pre-import snapshots and their reconstruction receipts were retained.

This verifies a component round trip, not a Velero restore, authenticated login,
new chat, skill replacement or a live Clone. The live trial preceded the
integration of PR #55. Neither source run is a live 1.1.1 deployment test.
