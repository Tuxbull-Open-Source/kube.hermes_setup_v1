---
name: tbo-cross-component-configuration
description: "Use when settings across components must work together."
version: 0.1.0
platforms: [linux, macos, windows]
---
# Design configuration across component boundaries

Use when a requirement depends on settings in at least two components, or their
interaction causes a problem. Examples include proxies, applications, queues,
identity providers and storage. For one local setting, use ordinary diagnosis
and change-safety procedures. Use `tbo-architecture-decision` for architectural
alternatives; this skill verifies how configuration implements the chosen intent.

This is analysis and design guidance, not permission to change services, external
providers or access controls. Seeding it installs no tools and executes no checks.
Keep depth proportional to impact; do not turn a small change into an exhaustive
architecture audit.

## Procedure

### 1. Define observable intent

State the required end-to-end behavior, affected users/operations, success criteria
and constraints. Trace the relevant request, data or control path. Distinguish the
reported symptom from the desired policy; resolve only ambiguities that materially
affect the design. Do not start by copying a value into similarly named settings.

### 2. Map components and ownership

Build a compact table for the relevant layers:

| Component/version | Owner | Native setting | Effective value/source | Meaning/unit | Proposed value |
| --- | --- | --- | --- | --- | --- |

Include hidden enforcement layers only where relevant, such as client deadlines,
proxy limits, queue retries, token refresh or backup retention. Mark external
components as externally owned; a documented expectation is not enforced state.
Do not infer permission to inspect private configuration from its relevance.

### 3. Establish actual semantics and effective state

Use `web_extract` for versioned vendor documentation/source, and approved
`read_file`, `search_files` or bounded `terminal` checks for the target. Verify:

- Supported setting, type, unit, range and documented default in that version.
- Effective precedence: files, environment, startup arguments, managed policy and
  runtime overrides. Keep observed values separate from defaults and desired state.
- Scope: per request, connection, user, worker, object or whole service.
- Activation: immediate, reload/restart, new sessions/connections only, or migration.
- Relevant behavior: deadline origin, renewal, retry accounting, inheritance and
  failure defaults. Similar names and equal numbers do not establish equivalence.

Read only necessary non-secret fields. Do not dump environments, tokens or mixed
credential-bearing configuration. Label unavailable evidence instead of assuming
that generated configuration is active or that latest documentation matches the
installed version.

### 4. Derive relationships, not uniform numbers

Determine which settings must agree, which constrain others and which must differ.
Express required relationships and translate units explicitly. Calculate budgets
using a tool; identify assumptions rather than inventing universal ratios.

| Scenario | Relationship to verify |
| --- | --- |
| Timeouts | Outer budgets must account for relevant inner work, queueing, retries and response overhead; inspect cancellation propagation. A deliberate fail-fast boundary may need a different ordering. |
| Upload limits | Every applicable layer must admit the intended payload, considering framing/encoding overhead and buffered versus streamed processing. |
| Retries | Multiple retry layers can multiply attempts. Define retry ownership, bounded backoff, total deadline and idempotency before recommending values. |
| Retention | Primary data, replicas, caches and backups have different deletion/recovery contracts. Equal retention values do not prove complete erasure or recoverability. |
| Authentication | Application sessions, SSO sessions and access/refresh tokens can expire or renew independently; silent reauthentication can hide application expiry. |

Prefer the smallest policy set that expresses the intent honestly. Map each policy
to native controls; do not invent unsupported options or imply one literal runtime
variable is shared by independent services. Report gaps requiring external owner
work or upstream changes.

### 5. Prepare a safe transition

For a proposed change, describe order, compatibility during mixed old/new state,
activation steps and effects on existing data, sessions and in-flight work. Include
failure behavior, stop conditions, rollback and irreversible effects where relevant.
A configuration rollback does not necessarily restore deleted data or revoked
sessions. Identify each owner and required approval; do not execute the plan under
analysis authority or silently expand access to complete it.

### 6. Define verification at the right level

Choose checks proportionate to the requirement:

- Static: accepted values, units, ranges, translations and conflicting settings.
- Rendered/effective: intended output, source precedence and loaded service values.
- End-to-end: observable behavior at normal and boundary conditions, plus relevant
  failure, retry, cancellation or partial-rollout paths.

Use approved disposable environments for shortened lifetimes, deliberate failures
or disruptive boundary tests. Browser-based requirements need real browser checks
when execution is authorized; API readiness alone does not establish login/logout
behavior. Separate planned checks, observed results and untested assumptions.

## Handoff and verification

Return **intent → mapping table → required relationships/recommendation → change
and verification plan → remaining limits**. Keep it concise. Every consequential
mapping should have version-specific evidence or an explicit unresolved status.

Tabletop review: equal proxy/application timeouts do not prove a usable total
budget; an expired application cookie does not prove a new credential prompt;
deleting primary data does not prove backup deletion. Explain the missing
relationship and the check that would settle each case. This rehearsal is not
runtime acceptance. Finish with a decision-ready recommendation, not an automatic
configuration change.
