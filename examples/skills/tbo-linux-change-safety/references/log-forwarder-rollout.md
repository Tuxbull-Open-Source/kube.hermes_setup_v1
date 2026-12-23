# Log-forwarder rollout and receipt checks

1. Trace the input, forwarder, destination and searchable store. Identify the configuration owner and where offsets and queued events persist. Restoring configuration may not restore a lost queue. Record backlog size, oldest pending event and a baseline delivery delay without exposing payloads.
2. Agree on a canary, verification window and acceptable backlog before rollout. Require a searchable event unless the operator explicitly accepts a narrower result. Confirm access to the destination first. Use an existing distinguishable event or obtain permission for a harmless test marker.
3. For a controller-managed workload verify its maintained source, not just a live object that reconciliation may replace. Compare pre- and post-change workload identity and running image digest so that an old instance cannot satisfy the canary check. After the approved canary change, verify the running version, readiness, offset progress, retries and backlog. Match an event generated after the change to that source and time window. Distinguish the following evidence:
   - **Local:** the forwarder consumed the input.
   - **Transport:** the intended receiver acknowledged bytes. This does not prove parsing or indexing.
   - **Search:** the expected event appears in the intended store within the agreed window. Check for duplicates.
4. Report the highest verified level and any gaps. Stop before expanding if the agreed check fails, the backlog exceeds its limit or events are lost. Preserve buffered data and use only approved recovery steps.
