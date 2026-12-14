---
name: tbo-linux-triage
description: Use when diagnosing Linux service or host failures.
version: 0.1.0
platforms: [linux]
---
# Linux triage: investigate, do not repair

Use this skill to explain a symptom on a named Linux target within the operator's approved investigation scope. An alert is a reason to investigate, not permission to change a system or expand access.

1. **Establish impact.** What operation failed, for whom, and is it still failing? Distinguish the caller's observation from a monitoring signal. A ready process is not proof of working service; recovery now does not invalidate the earlier failure.
2. **Verify where the evidence comes from.** Identify the intended host or workload and the command's actual execution context. For OS-specific checks, use that target's OS information, not the agent container's. Follow the operator's restrictions and evidence-source order; do not assume direct SSH, elevated privilege, or a particular monitoring system. If blocked, name the missing access or evidence rather than working around it.
3. **Build a bounded timeline.** Start with the narrowest approved evidence for that target, service and time window. Compare last known success, first observed failure, and relevant changes using explicit time zones. Collect only the fields needed; do not dump full logs, environments or credentials. Prefer existing telemetry to a probe that could worsen load. Avoid unbounded journal queries and full disk scans. Expand only to answer a specific question.
4. **Distinguish competing explanations.** Pick the least disruptive read-only check whose possible outcomes distinguish them. For example, after a package update, compare the first service error with dependency health before blaming the package. Do not restart, reload, refresh caches, generate production transactions, or alter logging to test a theory. If the next check needs a write, extra access or material load, explain why and stop.
5. **Hand off the result:** **impact → evidence → verdict → next step**. Label the cause **confirmed**, **likely**, or **not established**, and give the reason, not a numeric confidence score. If inconclusive, name the single most informative next check. If a repair is warranted, propose the smallest change and how success would be verified; do not execute it under triage authority. If no action is warranted, say so. Routine triage needs no report file unless the operator or incident procedure requires one.
