# Verify an Unbound override from a Linux consumer

A Linux host, its resolver frontend and an upstream appliance are separate targets. This guide grants no access to the latter. Verify platform, configuration owner, listener, approved access window and applicable API version. Stop if scope, identity or TLS trust is uncertain. Do not follow redirects or expose configuration exports.

## Establish the baseline

From the affected client compare application resolution, the OS lookup and the configured resolver. Where authorized, compare a direct query to the verified Unbound listener, including its port. Record response status, answer and negative SOA TTL. Check relevant record types and an unrelated control. Distinguish a missing name from an existing name with no matching data or a resolver failure.

## Separate persistence from activation

Before proposing a change check aliases, wildcard records, forwarding, local zones, reverse mappings and other clients. Confirm the intended address with its owner. Agree on name, type, value, TTL, reverse policy, impact, rollback and checks. A local revision is not independent recovery coverage.

For an approved change recheck the revision and exact target. On a timeout reconcile before retrying. Read back the saved record by stable ID and compare the persisted revision privately. Stop on unrelated differences or concurrent edits. A save is not proof of activation. Reconfigure only within the approved scope and verify service state separately.

## Verify or recover

Repeat direct, frontend, OS and application checks plus the control. If direct resolution works but the frontend returns a negative answer with a decreasing TTL, retest after expiry. Do not flush a shared cache or reverse a change solely on that evidence. Report remaining application failures separately.

Before any approved rollback recheck ownership, revision and linked aliases; removal may cascade. Restore only the approved delta, verify persistence and activation, then compare consumer results with the baseline.
