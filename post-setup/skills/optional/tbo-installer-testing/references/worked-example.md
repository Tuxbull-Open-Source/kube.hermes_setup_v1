# Worked example: an optional report template

This is a fictional exercise, not a test result. Replace its rules with those of the actual installer.

## Contract

A report feature defaults to enabled on a fresh install. An explicit saved `false` must survive upgrade. A command-line choice wins over saved settings. The wizard saves only on confirmation. When enabled, the installer creates a template and its stylesheet once. Later user edits and intentional deletions are preserved. The report reader needs both files. A discovery error must not trigger installation.

The change moves the stylesheet into a subdirectory. A release manifest includes both files. The operator asks whether the upgrade is safe for existing users.

## Arrange

Use an approved disposable root with a synthetic prior-release fixture, an unrelated sentinel and a local discovery double. Record every write, restart and discovery call. Exercise the actual configuration parser, copy logic and report reader. Do not stub the reader with a success response. No published artifact or live service is needed.

## Cases and independent observations

| Case | Action | Required observation |
| --- | --- | --- |
| Fresh | Install with no saved choice. | Both files arrive at the expected relative paths. The actual reader opens the stylesheet and renders the expected sample. |
| Opt-out | Upgrade with saved `false` and no override. | Saved and effective values remain false; no template creation or feature activation. |
| Override | On a fresh copy of the opt-out fixture, explicitly enable. | Effective value becomes true, the bundle is available and the sentinel remains unchanged. Check persistence only if specified. |
| Cancel | Change the wizard selection, then cancel before confirmation. | No save, provisioning or restart. Compare files and recorder, not just the cancellation message. |
| Repeat | Modify the template and remove the stylesheet deliberately after completed installation. Run again. | The edit and deletion survive. If rendering now fails, report that limitation separately; preservation alone does not imply a functioning reader. |
| Interrupted | Stop after the first copy and before the receipt. Resume with the same revision. | Consult the documented partial-install policy. If absent, ask whether to resume or stop; do not infer intentional deletion from an incomplete run. |
| Unknown | Return a discovery timeout instead of a confirmed absence. | No install or destructive fallback. Recovery guidance does not claim the target is missing. |

## Example interpretation

Suppose the manifest lists both files, the installer returns success, but the consumer cannot open the new stylesheet on a fresh install. **FAIL: fresh delivery.** Inspect the staged tree, mapping and effective permissions before blaming the reader. Do not compensate by recreating a deliberately deleted file on existing systems. The upgrade verdict is still open until the upgrade cases run. A separate live deployment would require its own approval.

## Handoff template

- Decision and scope: …
- Candidate and baseline revisions, local edits, environment and substitutes: …
- Case / precondition / action / expected / observed / forbidden effects checked / verdict: …
- Focused reproduction, regression commands and original runner counts: …
- Skipped cases (reason, mandatory or optional, effect on verdict) and separately justified exclusions: …
- Cleanup, remaining state, unverified claims and next check: …
