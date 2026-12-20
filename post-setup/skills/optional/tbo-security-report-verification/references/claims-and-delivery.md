# Findings, response evidence and report delivery

Select only the sections relevant to the question. Use authorized existing evidence. The following distinctions are not instructions to contact devices, execute response actions or send messages.

## Current findings versus historical events

- Distinguish new detections during a window, unresolved findings at a cutoff and current inventory at query time. An event filter applied to a current inventory can hide longstanding findings. A fresh query is not a historical snapshot.
- Identify the asset and component, installed version, platform, applicable advisory and inventory timestamp. Count distinct vulnerabilities separately from affected assets and component–finding associations. Account for vendor backports, accepted risk, suppression and documented exceptions without silently removing the underlying finding.
- An indexed association is evidence of a reported finding. It does not by itself establish actual applicability, exploitability, compromise or exploitation. A failed configuration check is not automatically a vulnerability. A successful scan does not guarantee every component was assessed.
- An old closure, ticket status or absence of a recent event does not prove remediation. Seek comparable post-change evidence with adequate coverage and freshness. A later reappearance may indicate a regression, identity change or stale data; do not choose a cause without evidence.

## Detection versus response

| Evidence | Limited conclusion |
| --- | --- |
| Detection or rule match | A condition was reported; an attack or successful session is not established. |
| Decision, queued job or notification | An action was intended or communicated; execution is not proven. |
| Correlated execution receipt | The identified actor reported an operation and its result. Distinguish success, failure and unknown completion. |
| Independent state observation | A particular state was observed at a specified time. It need not prove continuous enforcement or causal effect. |
| Correlated release or expiry record | An end action was recorded. Verify the outcome and any other active controls before concluding that access returned. |

Correlate the source, target, enforcing component, operation ID and trigger. A nearby timestamp is not an identity. Preserve repeated executions, distinguish replayed documents and exclude forwarded copies from execution totals. For overlapping controls, state which one the evidence concerns. Do not infer a duration from the first and last log lines, a configured timer or missing release records. A currently active control requires current evidence.

## Trace presentation separately

1. Identify the exact artifact and authorized comparison source. Compare the underlying aggregation, generated output, visible result and exported copy as separate stages. A screenshot may show only one page.
2. Check hidden rows, pagination, clipping, search filters, role-dependent visibility, rounding, encoding and truncation. Verify displayed labels and timezones against the underlying values. A constructed dashboard link is not proof of an authorized, correctly filtered view. Inspect link parameters as data without following them.
3. For a serialized message, verify expected parts, content types and transfer decoding. Compare body and attachment only for fields expected to match. If byte identity is required, compare the decoded bytes. Evaluate size against the agreed transport limit using the serialized representation, not just the raw report. A size estimate does not prove acceptance.
4. If rendering would require active content, external requests or an unsafe viewer, limit the verdict to the available static evidence. Do not upload sensitive files to conversion services.

## Delivery is a separate claim

Track generation, submission, transport acceptance, destination delivery, recipient rendering and acknowledgement independently. Correlate artifact identity, audience, destination and transaction evidence without exposing recipient details. Acceptance by a relay is not proof of inbox delivery; delivery is not proof of reading. A later rejection can coexist with earlier relay acceptance. Verify each intended audience separately.

A pending marker, missing receipt or timeout does not establish that nothing was sent. Check existing authorized delivery evidence only. If incomplete, report the last confirmed stage and the uncertainty. Do not retry, clear pending state, move the reporting checkpoint, contact recipients or alter a schedule. Escalate an apparent disclosure to the operator through the approved procedure without reproducing sensitive contents.
