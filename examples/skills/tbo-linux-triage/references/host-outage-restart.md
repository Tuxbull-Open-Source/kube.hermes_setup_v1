# Host outage and restart evidence

For delays without a confirmed restart, first use [Latency and storage evidence](latency-and-storage.md).

Investigate read-only. Report four findings separately, even if only one is confirmed.

1. **Loss of access.** Compare the last successful client request with the first failed one. Was a second service, network path or management console still reachable? A missed probe is not proof of a stopped host. Normalize timestamps to UTC and note clock uncertainty.
2. **Stop trigger.** Match the machine or guest identity to the incident. On systemd hosts, use `journalctl --list-boots --utc --no-pager -n 5` to identify the relevant boot. Inspect only the affected units and time window for that boot ID. Compare shutdown messages with authorized controller or hypervisor events. If the journal was volatile, check retained telemetry. A log gap alone does not establish a crash.
3. **Reset mechanism.** Compare configured watchdog policy with an actual reset record from the platform or device. Check the effective watchdog unit, overrides and selected status fields without dumping configuration. Distinguish a stop request in the previous boot from the mechanism that eventually restarted the machine. An enabled watchdog does not prove that it fired. Do not open a watchdog device, alter timers or force a reset to test the theory.
4. **Return to service.** Correlate the new boot ID, any operator intervention and the first successful consumer request. A later boot does not prove automatic recovery. If the boot ID never changed, investigate service or network recovery instead.

Example: a manual power-on and a successful application request confirm how service returned. If records stop before the outage, the original fault and shutdown trigger may both remain unknown. Name the next available evidence that could distinguish them.

When the previous boot is unavailable, check the narrow incident window in rotated logs, persistent crash records and authorized controller events. Record the last observable event and the blind interval. Compare shutdown requests, process exits, network loss and any operator intervention. A controller signal does not prove a graceful guest shutdown, and a nearby automation login does not identify the task that caused the outage.
