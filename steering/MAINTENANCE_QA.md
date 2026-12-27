# Maintenance QA report

**Historical evidence: v0.3.5 maintenance repairs and output improvements.**
The matrix covers that release only. For supported commands and runtime limits,
use the [maintenance manual](../docs/CMD_MAINTENANCE.md).
Final validation: **327 isolated tests passed**, Ruff (Python 3.10 target), shell
syntax and whitespace checks passed. Live tests used a separate QA source snapshot;
the operator's release checkout and saved configuration were verified unchanged.

## Result meanings

- **PASS / live**: real CLI/API operation and outcome readback.
- **PASS / isolated**: executed tests with local files, real archive fixtures or
  simulated Kubernetes/HTTP responses. Not a substitute for live failure injection.
- **Expected refusal**: a negative path rejected safely, not a successful mutation.
- Historical results and failures found during this run are retained below.

## Command matrix

| Command / options | Isolated coverage | Live outcome |
| --- | --- | --- |
| Main/nested `--help`, `--config` | Parsing, missing config, grouping, bad selectors | PASS: main help without configuration |
| `check-release` | Complete pagination, malformed/oversized responses, HTTP/network failures | PASS: real release listing |
| `status` | Ready, stopped, pending settings, unclassifiable drift | PASS: ready state and Ansible enabled-to-disabled pending difference |
| `restart` | Cancel, no TTY, UID/generation drift, API/rollout failure | PASS: cancel unchanged; successful restart changes Pod, retains home PVC |
| `plan` | Tested-baseline resolution and downgrade guard | Expected refusal: running v1.0.3 versus baseline v1.0.2, with explicit diagnostic |
| `plan --latest-stable` | Registry parsing/platform/digest failures | PASS: real registry lookup and current-version no-op |
| `plan --version VERSION --output PATH` | Version validation, protected output, no-op, revision races | PASS: v1.0.3 no-op, policy plans and real v1.0.2-to-v1.0.3 plan |
| `upgrade PLAN` | Tampering/staleness, ambiguous patch, failed health/save, bounded HTTPS convergence | PASS: Ansible disable/re-enable; actual v1.0.2-to-v1.0.3 upgrade; obsolete plan rejected |
| `backup create --online` | Sockets, concurrent changes, private provenance, no scaling, cleanup failures | PASS: Completed archive; existing app identities unchanged; new inventory fix exercised |
| `backup create --offline` | Stale Unix sockets, strict files/metadata/hardlinks, devices rejected | PASS: 63,802 entries, two recorded socket exclusions, Completed and app resumed |
| Pre-creation backup failure | Identity/operation guards, original zero, missing/ambiguous state, cleanup failures | PASS: real one-byte pack-budget fault, nonzero exit, helper removed, gateway restored |
| `backup list` | Sorting, aligned columns, full names, empty list, missing versus zero counts | PASS: real aligned table; absent counters shown as `-` with legend |
| `backup delete BACKUP` | Exact name, ownership/cancel/deletion guards | PASS: newly created disposable QA backup deleted; absence verified |
| Cold `restore BACKUP --accept-data-loss` | Archive integrity, unsafe extraction, identity/resource/PVR guards | PASS: CLI exit 0; fresh home PVC; 63,802 entries verified; post-backup file/ConfigMap removed |
| Online `restore BACKUP --accept-data-loss` | Additional-Pod classification, exact restore selection, ignored-filter rejection | PASS: CLI exit 0; 63,808 captured entries verified; two omissions/one detected change disclosed |
| `show-passwords` | OIDC guidance, native hash-only storage, no-TTY safeguards | PASS: OIDC guidance and native hash-only explanation |
| `rotate-passwords --prompt` | Validation, OIDC/cancel refusal, mutation/auth failure boundaries | PASS on v1.0.2: real hidden prompts and post-rotation HTTPS login |
| `rotate-passwords --from-env` | Validation/redaction, OIDC/cancel and failure paths | PASS on v1.0.2: private environment input and HTTPS login |
| `rotate-passwords --generate` | Private-terminal output, failure redaction, OIDC refusal | PASS on v1.0.2: generated secret captured privately and HTTPS login; no credential in report |
| Post-upgrade authentication | Authentication contract tests | PASS: native HTTPS login and doctor after actual upgrade to v1.0.3 |
| Final OIDC restoration / no-op lifecycle | Configuration preservation checks | PASS: restored cold OIDC state; doctor 29 OK / 0 WARN / 0 FAIL / 3 SKIP; configure/install no-op |

## Defects found and corrected

1. **Cold sockets:** stopping writers did not remove persistent Unix-socket entries.
   Cold capture now excludes only sockets with bounded private provenance; ordinary
   file/source-stability checks remain strict. Devices/unknown types remain errors.
2. **Cold pre-creation failure:** a payload error stranded the application stopped.
   Recovery now proves no active/ambiguous capture, verifies ownership/UID/spec,
   deletes the verified helper and restores original replicas. Failure exit remains.
   Unknown helper identity or lost create responses still require operator recovery.
3. **Online archive inventory:** Velero additional-item actions included an active
   gateway Pod despite initial selectors. New captures record its identity; restore
   classifies archival-only Pods and uses an exact resource policy to exclude them
   from data restore. The helper remains gated until payload verification.
4. **Pending optional-feature state:** original policies inherited desired Ansible/SSH
   flags instead of deriving the running baseline. Original and revision policies now
   use observed managed volumes; full policy/template/ownership checks remain intact.
5. **Post-rollout HTTPS:** immediate probing could fail during ingress convergence.
   Upgrade now waits for bounded HTTPS convergence; persistent failures still abort
   without advancing saved state or pretending automatic rollback.
6. **Presentation:** create output is grouped and progress deduplicated; list columns
   align without truncating names. Missing counters are not converted to zero.
   Offline listings describe capture mode, not an invented restore-test history.

## Test execution and retained failures

- The original operator cold failure was diagnosed read-only: two sockets, zero
  gateway replicas and one leftover helper. Manual guarded recovery restored service
  before testing the repaired automatic path.
- The first cold-restore harness had a 240-second deadline and timed out despite
  completed recovery. The restore was rerun with an adequate deadline and CLI exit 0
  captured. This harness failure is distinct from application success.
- The initial online restore refused an inventory mismatch before deletion. A new
  capture and restore with the corrected selection path passed. Older online archives
  whose additional Pod identities cannot be independently established still fail closed;
  do not infer their recoverability from Completed alone.
- The first feature-upgrade attempt exposed the HTTPS race. The verified cold backup
  restored the operating state; the repaired transaction then passed in both directions.
- For native credential and cross-version tests, an explicitly authorized disposable
  v1.0.2 fixture replaced the test installation temporarily. Its data had its own cold
  recovery point before upgrade. Final restoration returned the saved OIDC data/config.
  This fixture reset recreated the namespace; individual clean restores retained their
  target namespace identity. No claim is made that the namespace UID survived the reset.

## Final state, footprint and evidence

- Original OIDC mode, Hermes v1.0.3, Ansible/SSH enabled and skill approval true restored.
- One ready gateway Pod; one Bound home PVC; no restore lock or staging helper remains.
- Original operator backup retained. Four QA recovery points retained for review:
  repaired cold capture, an earlier online capture with the discovered inventory issue,
  corrected online capture, and the native v1.0.2 pre-upgrade fixture backup.
- Only the additional backup expressly created for deletion testing was removed.
- Per-operation Velero records/filter ConfigMaps remain as recovery evidence; no global
  Velero policy was changed. Retiring retained QA recovery points requires explicit consent.
- Sanitized execution evidence and source hashes are retained under the existing local
  `.qa/` directory, excluded from Git. Temporary remote source/password artifacts are
  removed at closeout; the operator checkout and configuration are unchanged.

## Remaining boundaries

- Online capture remains best-effort, not a transactional database snapshot, even after
  a successful restore. Omitted runtime endpoints are not reconstructed from old data.
- Native password rotation was restricted to the tested v1.0.2 runtime. Native
  login after upgrade to v1.0.3 was verified; rotation on v1.0.3 was not enabled/tested.
- The v0.3.5 default plan used the explicit v1.0.2 installer baseline, not the
  installed version or latest release.
- Full payload verification occurs on fresh storage after destructive replacement;
  pre-delete metadata checks are not independent full-payload verification.
- Browser SSO/MFA and user-specific application data acceptance remain operator checks.
  CLI/API tests do not establish effective agent-shell aliases or every browser workflow.
- Not every failure was injected into the live cluster; the matrix distinguishes local
  fault simulations from the real capacity fault and observed live rollout/restore failures.

## Reproduction

Commands recorded for the v0.3.5 checkout:

```bash
python3 -m unittest discover -s tests -q
uvx ruff check --target-version py310 lib tests
bash -n configure.sh install.sh doctor.sh maintenance.sh lib/entrypoint.sh
git diff --check
```

Live destructive tests require a separately authorized disposable target and retained
recovery points. Do not copy QA actions blindly into a production installation.
