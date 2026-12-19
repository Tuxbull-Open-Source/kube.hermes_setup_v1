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

## Verify the project before a live lookup

Even a read needs an approved purpose and scope. Check the selected project and
account against the approved plan. Ensure inherited credentials, endpoint or
context overrides cannot redirect the CLI. Never print their values. Filter both
stdout and stderr before they reach the model. Return only approved status fields,
sanitized error categories and the minimum evidence needed for a decision. If project
identity is uncertain, stop. A failed or partial listing means the resource
count is unknown, not zero. On HTTP 401 report authentication failure; do not
switch accounts or replace credentials. Read access is not provisioning authority.

## Approved run only

1. Verify account and current price, image/architecture and regional capacity before allocation. Assign unique run ID plus purpose and owner labels; query for leftovers before creation. Do not adopt or delete ambiguous resources. A collision, cost increase or proposed larger fallback requires a new decision.
2. Record a restricted run ledger as resources are created: type, provider ID, run label, parent/attachment and ownership. On timeout reconcile by ID/unique run before any retry. Stop when attribution is uncertain. Bind the approved key and limit ingress; obtain host fingerprints through an independent trusted channel and require host-key verification. Derive a private, per-run inventory from current provider state, not old addresses.
3. Confirm actual facts against the matrix. Run only the approved test; record per-OS results, an independent application/state check, and second convergence where relevant. Report untested platforms. A successful play recap is not proof of service behavior.
4. On success, failure **or interruption**, reconcile the ledger before cleanup. Delete only exact run-owned IDs whose ownership and associations match. Poll each until the correct project confirms absence. Check primary IPs independently even when auto-delete was requested; inspect volumes, snapshots, firewalls, temporary keys and other separately retained resources. Paginate the final run-label inventory, reconcile it against the ledger, and verify any associated billable resources are absent. An empty label search alone cannot clear a known ID. If authentication fails, deletion is pending, or ownership is uncertain, keep the restricted ledger and escalate promptly with residual cost and owner. Do not erase the only recovery evidence.

## Avoid misleading lab results

- Use separate fixtures for a published role and a proposed patch. Verify the
  resolved role path and selected task files for each run. A role beside the
  playbook can shadow the intended release. Report the two results separately.
- Scope temporary directories to the connection user on each execution host.
  A remote root-only path may break unprivileged tasks delegated to localhost.
  Do not enable privilege escalation to work around that mismatch.
- A stale assignment can outlive a server deletion. Within the approved cleanup
  window, recheck the recorded primary IP by ID in the verified project. Detached
  does not mean deleted. Never delete on a label or address match alone. If the
  window closes without proof of removal, report possible charges and escalate
  to the owner rather than assuming success or extending deletion authority.

## Verification — offline rehearsal

Fictional ledger: server `S1` owns primary IP `P1`; `P2` belongs to another run. If deletion is accepted but `P1` still exists, report **teardown incomplete**; never touch `P2`. With authorized reads confirming `S1` and `P1` absent and no run leftovers, mark the simulated ledger reconciled. Record QA outcome and teardown outcome separately. No local rehearsal or removal of inventory proves a real resource was destroyed.

[Source credit and license](references/NOTICE.md).
