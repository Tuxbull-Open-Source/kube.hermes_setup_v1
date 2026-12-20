# Choosing installer tests by risk

Use only rows supported by the product or affected by the change. The examples below are probes, not universal defaults. For each relevant row record the expected outcome from the project's contract. Prefer a small set that distinguishes competing explanations over an unexamined cross-product.

## Select the scope first

Use the highest credible impact of the change, not the file extension or diff size. Follow project-specific mandatory checks. These are starting points, not cumulative quotas.

| Impact | Example | Select checks for |
| --- | --- | --- |
| Minimal | Non-delivered typo with no behavioral consequence | Text, meaning and affected links only |
| Low | Help output with unchanged behavior | Affected invocation, output and exit status |
| Medium | New setting without privileged effects | Precedence, invalid values, persistence and repeat |
| High | Changed bootstrap or upgrade behavior | Fresh install, supported upgrade, interruption, ownership and consumer delivery |
| Critical | Access, migration, destructive recovery or a changed trust decision | Relevant integrity and failure paths, protected state, recovery boundary and consumer verification |

Distinguish a change to protected content from a change to the rules that decide what to trust:

- **High:** a bundled help file changes the installation digest but the acceptance rules stay the same. Verify fresh delivery, upgrades and recognition of supported predecessors. A one-line edit is not automatically low risk.
- **Critical:** the change adds a trusted predecessor, alters validation before destructive restore, rotates credentials or changes authorization. Test acceptance and refusal, including proof that refusal precedes mutation. If both categories apply, use critical.

Risk determines evidence needed, not permission to run tests.

## A. Inputs and operator decisions

| Trigger | Exercise | Evidence to collect |
| --- | --- | --- |
| More than one input source | Give the same field distinct valid values in defaults, saved settings, files, environment, flags and prompts as supported. Remove the winner and repeat. | Verify actual precedence and fallback at the consumer, not just the menu. Preserve unrelated fields. Never assume a universal order. |
| Default or schema change | Try omitted, explicit false, zero, empty, null, wrong type, unsupported value and old field name where meaningful. | Distinguish missing from disabled. Assert validation, migration or rejection, including no partial save on rejected input. |
| Wizard | Use a pseudo-terminal for accept, edit, back, repeated visit, invalid input, cancel, end of input and interrupt at confirmation. | Check focus, displayed defaults, masking, terminal restoration, exit status, files and calls. Confirm cancellation cannot fall through to apply. |
| Unattended mode | Close stdin, omit required data, supply conflicts and exercise the equivalent complete interactive choice. | Require bounded completion, no hidden prompt or implicit consent. Compare effective outcomes, not identical formatting. |
| Plan or preview | Compare planned targets, removals, privileges and required restarts with a controlled execution. Change the target between plan and apply. | Enforce documented read/write limits, drift detection and reapproval where required. A plan may perform discovery; verify the call trace. |

## B. Installation state and ownership

Separate the saved configuration, actual resources and health signal. Vary one while holding the others constant.

| Observation | Expected distinction |
| --- | --- |
| Confirmed absent, saved config present | A saved choice does not prove installation. Confirm the intended fresh-install or recovery branch. |
| Matching owned instance, healthy or intentionally stopped | A repeat run preserves settings and the expected running state. A stopped service is not an absent service. |
| Partial state, interrupted initialization or stale receipt | Resume only under the documented identity and version constraints. Do not silently adopt or recreate data. |
| Conflicting owner, wrong destination or replaced resource | Stop before mutation. Verify the unrelated resource is unchanged. |
| Timeout, incomplete listing, permission denied or malformed reply | State is unknown. Show an actionable diagnostic; no destructive fallback or second dispatch. |

For every mutating case, compare a scoped before/after inventory: owned paths, content, permissions, identities, active configuration, restart counts and external calls. Keep a sentinel outside the intended change. Include read-only storage, insufficient capacity, existing files, symlinks, path collisions and concurrent modification when relevant. Require safe refusal or documented recovery, not an imaginary guarantee of atomicity. A second run may update an audit log; define allowed differences before comparing.

## C. Delivery, updates and interruption

1. **Delivery:** Resolve each affected profile and optional feature independently. Include a negative selection. Compare the documented catalog with the actual installed tree and links. Verify a consumer can open required supporting files with its intended identity. Check whether packaging delivers a directory or only one file. For mounted configuration, compare payload, selected keys, paths, permissions and what the consuming process actually sees.
2. **Preservation:** For create-once assets, edit one owned example and intentionally delete another. Rerun and verify neither is silently reseeded. For managed assets, check only the documented reconciliation scope. Disabling a feature is not automatically deletion, access revocation or a rollback.
3. **Upgrade:** Test the documented prior release and relevant compatibility boundary, including the oldest supported input and an unsupported predecessor if claimed. Compare an upgraded instance with a fresh one using equivalent choices. Preserve user data and explicit opt-outs. Check that a source-only change requiring work is not reported as a no-op.
4. **Failure injection:** In a disposable harness interrupt before a write, after persistence but before acknowledgement, and before the completion receipt. Restart the process against the same state. Reconcile ambiguous results using identity and recorded operations. Count actual mutations; verify no duplicated allocation, credential rotation or destructive retry. If idempotency cannot be established, require a safe stop.
5. **Compatibility:** Keep a verified historical artifact independent of current rendering. Record release, revision and provenance. Do not update an expected digest to hide a failure. New accepted revisions need a separate decision and tests for both legitimate input and modified content. Cross-check backup capture, restore preflight, reconciliation and upgrade planning where those paths share validation.

## D. Recovery and credentials

- Identify what a backup excludes, the recovery point, required keys, restore owner and irreversible boundary. Use synthetic data with known records. Test missing, incomplete, incompatible and altered inputs against the real validator. Verify refusal before destructive steps using a call recorder and a protected sentinel.
- For a supported restore rehearsal use a separate authorized disposable destination. Verify the reopened data, ownership, application-level read, feature choices and access policy. Check disabled accounts remain disabled. A configuration round trip alone does not establish a usable restore. Never assume a downgrade is supported after a schema migration.
- Use distinct synthetic markers for sensitive fields. Inspect captured prompts, standard output and error, tracebacks, command arguments, process logs, plans, generated files and retained artifacts locally. Assert no disclosure outside approved protected destinations, including on failure. For explicit reveal, test authorization, cancellation, redirection and noninteractive denial. Do not send raw output to the model. Never use real credentials as fixtures.

## E. Integration and handoff

Test supported combinations that interact through shared state. For related branches record both exact revisions and the combined tree tested. Preserve Git history when tests require it. Compare discovered tests and skips across runs. For each unverified claim, name the smallest additional check that would support it. Use a live target only with separate approval for that target, effects, recovery and cleanup.
