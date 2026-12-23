# Verify coverage before changing retention

## Reconcile intended and observed protection

1. Identify the authoritative list of systems, volumes and applications in scope. Resolve defaults, exclusions, overrides, blackout windows and disabled schedules. A configured job is not a protected asset. Reconcile distinct assets, not configuration files. Report disabled, missing, stale, failed and unknown outcomes separately; show overlaps without counting an asset twice.
2. Confirm the repository is the expected mounted or remote store, not an empty fallback directory. Check capacity, object or inode limits, write failures and competing consumers using authorized metadata. Do not scan payloads to estimate use.
3. Verify the installed format and time zone before interpreting catalogs. Compare completed points and transfer errors with the required recovery window, including partial runs. A maintenance wakeup is not a completed backup. Check time coverage inside rotated records and report gaps. Separate a slow job from a stopped one using comparable progress intervals.

## Assess integrity and expiry

- Count warning events and distinct affected objects separately. Record sampling coverage and retries. With deduplication, shared objects can affect many recovery points. Neither a warning count nor a clean sample establishes how many files are lost. Preserve evidence and isolate the failure domain before proposing repair.
- Preview the exact points that will expire for each asset. Account for age, minimum counts, dependencies, synthetic or materialized copies, per-asset overrides and the next automatic cleanup. Restoring a setting cannot resurrect removed data. Agreement to reduce retention is not approval to erase specific history.
- Before authorized destructive work, establish an independent, consistent recovery path for catalogs, metadata, keys and data together. Identify irreplaceable history and what can be rebuilt. Stop on unknown dependencies or insufficient capacity.

## Prove recovery

Propose a recent and a historical restore, including affected and control objects. Obtain separate authorization. Compare against trusted content and application-level expectations. Record scope, elapsed time, consistency, missing data and limitations. Verify monitoring delivery and operator access separately. A usable latest point does not clear a historical integrity warning.
