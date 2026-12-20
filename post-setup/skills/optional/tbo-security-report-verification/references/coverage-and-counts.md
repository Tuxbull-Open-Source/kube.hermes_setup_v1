# Coverage, counts and comparisons

## Freeze the time basis

- Recover the report's actual start, end, timezone, boundary convention and generation cutoff from its contract or retained metadata. Distinguish event time, ingestion time, processing time and the time an action took effect. Preserve offsets when converting to UTC. Do not assume a local calendar day lasts exactly 24 hours.
- For consecutive half-open windows, include the start and exclude the end. Apply the report's actual rule if different. Compare adjacent cutoffs for overlap or gaps. Scheduler start time, mail acceptance time and displayed date need not equal a cutoff.
- Check the lateness allowance, clock uncertainty, replay and backfill policy. Separate what was available at generation from what is known now. If the original snapshot is unavailable, state which effects cannot be reconstructed. Do not silently add late arrivals to a historical figure.

## Establish coverage before interpreting silence

1. Build the expected population from a dated roster, source manifest or approved inventory independent of the alert list. Verify ownership, scope and effective dates. Resolve aliases and reused identifiers using stable identity and time. Distinguish devices, collectors and required feeds per device. A shared collector may represent many sources.
2. Subtract only documented exclusions effective in the window. Keep excluded, unexpected and unresolved identities visible as separate counts. Never exclude a source simply because it was silent. For joins and retirements, evaluate the interval in which the source was expected.
3. For each required feed check collection health, relevant data freshness, interval continuity, parser or rule availability, retention and visibility. A recent heartbeat does not prove complete event history. Separate fully covered, partially covered, missing, stale and inaccessible evidence. Assign one primary coverage class per unit for totals and list overlapping causes separately.
4. When appropriate report `fully covered expected units / eligible expected units` with both numbers, the unit and the coverage rule. If the denominator is unknown, do not report a percentage. With no eligible units, report not applicable, not full coverage. Distinguish source count from hours of coverage.
5. For a central query verify filters, tenant, routing, source mapping, partitions, failed segments, timeouts, pagination, sampling, truncation and whether totals are exact or lower bounds. Use consistent snapshots or stable pagination where supported. Reconcile changing result sets. Prefer bounded aggregate queries over bulk exports. Stop at the agreed limit and disclose what remains unexamined.

**Zero gate:** require the correct scope and window, complete relevant coverage, a functioning detection path, a successful complete query and independent evidence that the scoped data path worked. Use existing control evidence, not generated test traffic. A control on another feed is not proof. Report “no matching records observed under these conditions”, never “no incidents occurred”. If the gate fails, state the covered subset or mark the conclusion unverifiable. A verified positive record can establish existence without a complete listing; it cannot establish the exact total.

## Reconcile a count

- Define the unit first: source records, distinct events, alerts, cases, affected assets, asset–finding pairs or executions. Identify whether groupings overlap. Recompute from the most independent authorized evidence available. Preserve precision until the final rounding step.
- Deduplicate copies only with a documented stable key and source scope. A repeated action or repeated alert with its own identity is not a duplicate. Missing identifiers, reused keys and identical timestamps require explicit treatment. Do not invent a unique count if attribution is uncertain.
- Reconcile disjoint groups to the total, including unclassified and missing values. Use a union for overlapping groups. A top list describes only its subset; verify the denominator, truncation and remainder. Check boundary values against the report's severity mapping, not a vendor-independent default.
- Do not extrapolate a sample to an exact population. A lower bound above the reported exact total contradicts it only after confirming equivalent units, filters, time basis and deduplication. A lower bound below that total does not confirm it.

## Compare periods fairly

Check changes in source population, collection duration, retention, rule versions, suppression, severity mapping and counting unit. Recalculate both periods on the same definition and exposure if possible. Label a common-cohort analysis separately from the original populations. A falling count may reflect lost coverage. A rising rate is not proof of more attacks.

Report counts and denominators alongside rates. Use `(new − old) / old` only for comparable, nonzero baselines. With a zero baseline report the absolute change and no relative percentage. Distinguish percentage-point differences from relative changes. Do not infer a cause from temporal association alone.
