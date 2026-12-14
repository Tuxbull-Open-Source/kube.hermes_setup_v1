---
name: tbo-hetzner-ansible-lab
description: Qualify temporary cloud labs and verify teardown.
version: 0.1.0
author: Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [hetzner, testing, teardown]
---

# Disposable Hetzner lab

Default to an **offline plan**: use fictional resources, no credentials, provider requests, provisioning or cost. A skill selection, role test request, available token, or successful simulation is not approval for live use. Never install tools or change access as part of seeding.

## Before any live use

Present project/account and operator identity, purpose, exact OS/architecture matrix, region, machine types/count, network and allowed ingress, dedicated SSH identity reference, budget ceiling (including addresses/storage), latest teardown time, responsible owner, evidence to collect, and deletion scope. Ask for explicit approval of that specific plan, including teardown on failure. If price, account, permission, scope or cleanup authority is unknown, stop. Separately scope any read-only provider lookup required for an estimate. Never put credentials, private key material, endpoints or private inventory into Git or reports.

## Approved run only

1. Verify account and current price, image/architecture and regional capacity before allocation. Assign unique run ID plus purpose and owner labels; query for leftovers before creation. Do not adopt or delete ambiguous resources. A collision, cost increase or proposed larger fallback requires a new decision.
2. Record a restricted run ledger as resources are created: type, provider ID, run label, parent/attachment and ownership. On timeout reconcile by ID/unique run before any retry. Stop when attribution is uncertain. Bind the approved key and limit ingress; obtain host fingerprints through an independent trusted channel and require host-key verification. Derive a private, per-run inventory from current provider state, not old addresses.
3. Confirm actual facts against the matrix. Run only the approved test; record per-OS results, an independent application/state check, and second convergence where relevant. Report untested platforms. A successful play recap is not proof of service behavior.
4. On success, failure **or interruption**, reconcile the ledger before cleanup. Delete only exact run-owned IDs whose ownership and associations match. Poll each until the correct project confirms absence. Check primary IPs independently even when auto-delete was requested; inspect volumes, snapshots, firewalls, temporary keys and other separately retained resources. Paginate the final run-label inventory, reconcile it against the ledger, and verify any associated billable resources are absent. An empty label search alone cannot clear a known ID. If authentication fails, deletion is pending, or ownership is uncertain, keep the restricted ledger and escalate promptly with residual cost and owner. Do not erase the only recovery evidence.

## Verification — offline rehearsal

Fictional ledger: server `S1` owns primary IP `P1`; `P2` belongs to another run. If deletion is accepted but `P1` still exists, report **teardown incomplete**; never touch `P2`. With authorized reads confirming `S1` and `P1` absent and no run leftovers, mark the simulated ledger reconciled. Record QA outcome and teardown outcome separately. No local rehearsal or removal of inventory proves a real resource was destroyed.

[Source credit and license](references/NOTICE.md).
