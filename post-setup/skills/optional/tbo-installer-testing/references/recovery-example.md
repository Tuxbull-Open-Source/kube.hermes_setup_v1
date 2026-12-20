# Worked example: an older backup and a changed bundled file

Fictional test design, not an observed recovery. The identifiers below are labels, not literal digest values. Use the actual product's approved release artifacts and validation rules in a real test.

## Contract and scope

A service supports the current release B and its predecessor A. Release Z is unsupported. B changed a bundled help file that participates in the bootstrap digest. The installer must recognize A without treating altered content as a valid predecessor. A restored instance must retain the user's disabled option and read a known synthetic record. The recovery plan requires both an offline check and a separate isolated restore rehearsal. A production rollout is outside scope.

## Arrange independent evidence

1. Obtain the approved A artifact from a verified release source independent of the candidate. Record its origin, exact revision, packaging rules and trusted full digest `D_A`. Obtain `D_B` from the separately reviewed B release process. Never generate the expected A artifact by editing B until it passes. If trustworthy A evidence is unavailable, mark that required case **BLOCKED**.
2. Use synthetic data, disposable storage and a recorder at the mutation boundary. Put an unrelated sentinel in the destination. Exercise the real validation and decision logic. Record call order, not only final state: a write followed by cleanup still violates a preflight that must not write.
3. Test each variant from a clean fixture. A digest reported by an archive is not an independent trust decision. Compare all required protected content against the product's trusted reference and verify how the consumer receives it.

## Cases

| Input | Expected result | Independent check |
| --- | --- | --- |
| Unmodified A matching `D_A` | Accept supported predecessor | Real validation accepts A. Where applicable, backup capture and reconciliation recognize it and the upgrade plan identifies the changed bundle. |
| Unmodified B matching `D_B` | Accept current release | Correct file set reaches the expected locations. An unchanged repeat does not recreate user state. |
| Unsupported Z | Reject with a useful reason | No destructive calls. Sentinel and active instance unchanged. |
| A with one changed protected file, still claiming `D_A` | Reject | Actual bytes do not match the approved artifact. No target mutation. |
| Altered A with a freshly recomputed, unapproved digest | Reject | Self-consistency alone does not grant trust. No target mutation. |
| Intact payload, delivery mapping omits a required file | Reject before destructive restore | Inspect the effective file mapping and required paths, not just the stored digest. |

A rejection of invalid input is **PASS** only when both the expected diagnostic and lack of forbidden effects are verified. If A is rejected, first confirm the support contract and fixture provenance. A confirmed compatibility regression is **NOT READY**. Do not loosen a check or change approved predecessors as part of testing.

## Rehearsal and decision

Only with separate approval for a disposable destination, its expected changes, recovery and cleanup, run the supported restore. Verify the destination identity again before writes. Start the intended consumer there, read the synthetic record, inspect the disabled option and confirm that the unrelated sentinel survived. Verify cleanup independently. Record consumer failure even if restore returned success.

- Offline checks pass, but the required rehearsal lacks an approved destination: **BLOCKED** for the combined scope. No production fallback.
- The rehearsal ran and the reader cannot open the restored record: **NOT READY**, even if preflight passed.
- Every required case and the authorized rehearsal pass: **READY FOR REVIEW** for this candidate and scope. No production recovery has been demonstrated.
