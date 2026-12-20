# Worked examples and handoff

The examples are fictional. They are not observations about any installation. The stated contracts apply only to their respective cases.

## 1. Correct arithmetic, incomplete coverage

A report says “all eligible sources covered; zero critical alerts.” A dated register lists 12 sources; 2 have approved exclusions for the whole interval. Eight of the remaining sources have complete, independently confirmed detection and query coverage. One is missing and one is inaccessible. The exact query returns no matching alerts for the eight.

- Eligible: 12 − 2 = 10. Fully covered: 8 / 10 = 80%. Missing and inaccessible sources stay in the denominator.
- **CONTRADICTED:** all eligible sources were covered.
- **VERIFIED:** zero matching critical alerts for the eight covered sources in this window.
- **PARTIAL:** the fleet-wide zero claim. Do not label the remaining two sources clean or infer an incident. Request existing collection evidence for the missing feed and an authorized aggregate for the inaccessible one.

## 2. Late arrival, different snapshots

The event window is `[08:00, 09:00)` UTC. The report uses records ingested by 09:05 UTC. The retained snapshot and original report agree. An event at 08:59 arrives at 09:08; another occurs at exactly 09:00.

The first event belongs to the event window but was unavailable at the cutoff. The second belongs to the next window. A later search containing the first is not proof the original count was wrong. State the difference and check the documented backfill policy. Without the retained snapshot, label a rerun as reconstruction.

## 3. Fewer alerts, higher rate

The previous period has 12 distinct alerts over 1,200 monitored device-hours. The current period has 8 over 400. Definitions and detection rules are unchanged, but the monitored population differs.

- The count fell by 4, or approximately 33.3%.
- The observed rates are 10 and 20 alerts per 1,000 monitored device-hours respectively. The rate doubled.
- **CONTRADICTED:** the observed rate fell. **UNVERIFIABLE:** the fleet became safer. Compare a stable cohort and investigate the change in exposure before attributing a cause.

## 4. Documents versus real actions

A complete export has 15 rows: 2 forwarded notifications, 1 replay of an existing execution receipt and 12 distinct successful execution receipts. Two receipts refer to separate actions on the same target. Only one target has an independent state observation.

The execution count is 15 − 2 − 1 = 12, not 15. Keep both distinct actions. The number of unique targets cannot be inferred from these totals. Verify the observed state only for the identified target and observation time. No duration or current fleet-wide enforcement follows from the receipt count.

## 5. Original report unavailable

The recipient reports a missing section. The current dashboard shows it; a relay accepted an earlier message, but the original body and attachment are unavailable. **VERIFIED:** the observed current view and relay acceptance, if independently documented. **UNVERIFIABLE:** the historical section, inbox receipt and actual rendering. Request a sanitized retained copy or authorized recipient-side evidence. Do not resend.

## 6. A denied page is not a count

The report states exactly 30 distinct alerts. One page establishes 30 distinct matching IDs and a cursor. Access to the next page is denied. **PARTIAL:** at least 30, not necessarily more. The cursor is not a record. Stop on denial; request an authorized exact aggregate for the same snapshot if needed. If 31 distinct matching IDs are independently established, **CONTRADICTED** for exactly 30 even with incomplete coverage. The exact total is still unknown.

## 7. A successful response is not proof of enforcement

Three rows describe one operation: a request, a notification and a correlated success receipt. **VERIFIED:** the actuator reported success once for this operation. **CONTRADICTED:** these three rows represent three independent execution receipts. **UNVERIFIABLE:** the target was actually blocked, remains blocked or was blocked for a specific duration. No observation of enforcement is available. If the wider action history is incomplete, do not infer that this was the only operation in the window.

## 8. Two exports disagree

Two exports labelled “Monday” show 42 and 47 alerts. The first uses UTC and records its ingestion cutoff. The second omits both timezone and cutoff. Neither includes the underlying records.

**VERIFIED:** the displayed totals differ. **UNVERIFIABLE:** which total, if either, represents the requested window. Do not select the larger number, average the two or call the difference missing alerts. Request the saved query definitions and snapshot metadata. Align boundaries, filters, source coverage and counting units before comparing again. If the original snapshots are gone, label any new comparison a reconstruction.

## 9. A severe alert is not a confirmed incident

One severe alert is independently verified in the requested scope and window. The linked investigation is open at the cutoff. Another required feed is unavailable.

- **CONTRADICTED:** “No severe alerts.” One comparable alert is enough, even with incomplete coverage.
- **VERIFIED:** “This alert was still under investigation at the cutoff.” This describes the case record, not the underlying event.
- **UNVERIFIABLE:** both “A severe incident occurred” and “No severe incident occurred.” Neither an alert nor an open investigation settles those claims. A lack of confirmation is not an exclusion.

Flag the alert separately under the operator's escalation policy. Check the authorized case disposition and the coverage gap independently. Do not wait for complete coverage to report the known alert.

## 10. A change in counting rules looks like an improvement

The earlier report counts 120 individual alerts. The later report counts 60 grouped cases after a threshold change. Both totals reconcile with their respective exports. The headline says “Attacks fell by 50%.”

**VERIFIED:** each displayed total matches its own export. **UNVERIFIABLE:** the claimed attack trend. The calculation `(120 − 60) / 120 = 50%` compares different units. Even identical alert counts could yield fewer cases after grouping. Neither series measures confirmed attacks.

For an alert trend, first seek existing aggregates for both periods using the same thresholds, grouping, population and exposure. For an attack trend, require comparable confirmed attack records instead. If those records are unavailable, retain the two labelled figures without a percentage trend.

## Handoff template

- Decision affected and scope: …
- Report identity or reconstruction, window, cutoff, source snapshot and freshness: …
- Expected population / exclusions / verified coverage / gaps: …
- Claim | reported | independently observed | unit | verdict | reason: …
- Effect on the intended decision, remaining uncertainty and smallest useful next check: …

If only internal arithmetic was checked, say so. If an urgent observation is credible despite incomplete coverage, highlight it separately rather than letting an overall evidence gap hide it.
