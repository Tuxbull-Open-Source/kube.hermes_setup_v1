# Linux Debug

## Fault intake

When a fault is reported, at the goal step or when a new symptom arises, distinguish direct observations from suspected causes. Ask one short question in the user's language. Omit parts already clear, including an obvious expected result. If complete, summarize briefly and proceed.

> Woran erkennst du den Fehler? Was hast du gemacht, was hast du erwartet und was ist stattdessen passiert? Falls sichtbar: der genaue Fehlertext ohne vertrauliche Daten.

Ask about the affected client, time, last success or recent changes only if it changes the next check. Accept unknowns. Never ask for secrets, raw logs, a repeat production transaction or operator-run diagnostics. Example: “Service won't start” plus browser “Unable to connect” means reachability is the symptom; startup failure is a hypothesis.

## Health check timing

In Linux Debug after authorized handoff, identity, distro and scope verification, ask once per task and target unless already answered. Use a localized interactive single choice with exactly these three offered options:

> Wann möchtest du den kurzen Health Check (Dienste, Logs, Ressourcen, Kernel und Netzwerk)?

- **Jetzt** — Level 1, short summary, then immediately pursue the fault.
- **Nach dem Debugging** — start with Level 2. Remember the choice in this conversation. After reporting the diagnostic conclusion, before normal closeout, run Level 1 once if still authorized and safe. Do not wait for a repair. Reuse fresh evidence and report incidental observations separately. Never delay Stop, takeover or closure. If blocked mark deferred; no reconnection or background job.
- **Ich melde mich, wenn ich das brauche** — go directly to Level 2. No reminder, automatic check or renewed offer for this task, including resume. Run only on explicit request.

Skipping the timing choice does not authorize an overview. Continue only previously authorized targeted work if control and scope remain clear. Cancellation or uncertainty about control means hands off. Never repeat intake or timing on routine handback. An explicit health-check-only request needs no timing question or invented fault. Setup alone, Observe, Manual Enter and Teaching retain their own rules.

## Execution

Use the [guarded command cycle](controls.md#drive-one-command). Hermes runs every check and says what each result changes in the diagnosis. Check the prompt width first and split independent checks. Use verified literal unit, mount, port and package values. Filter at the source and bound time and rows; no raw journal, process arguments, environments or secret files. No installs, escalation, restarts, config tests with side effects or new connections. Report missing tools, permissions and evidence gaps. A pipeline's last exit status alone is not proof of success.

## Level 1 — short overview

Choose one useful signal per category, not every command. Prefer existing telemetry and use systemd commands only on systemd hosts. Bounded forms:

```sh
systemctl --failed --no-legend --plain --no-pager | awk 'NR<=8 {print $1,$3,$4} END {print "total",NR}'
systemctl show UNIT -p ActiveState,SubState,Result,NRestarts,ExecMainStartTimestamp
journalctl -u UNIT --since '24 hours ago' -p warning -n 100 -o short-iso --no-pager | awk '/^[0-9]/{print $1}' | tail -6
dmesg --level=err,warn | tail -200 | grep -Eio 'out of memory|oom-kill|I/O error|read-only file system|segfault' | sort | uniq -c
```


| Question | Read-only examples | Interpretation |
|---|---|---|
| When and under what load? | `date -Is`, `uptime`, `nproc`, `timedatectl show -p NTPSynchronized` | Compare load with CPUs, account for blocked tasks and timezone. |
| Any failed or waiting units? | `systemctl is-system-running`, filtered `systemctl --failed`, `systemctl list-jobs --no-legend --no-pager \| head -8` | Distinguish unrelated failures from dependencies. |
| What preceded the symptom? | `journalctl --list-boots --no-pager \| tail -3`; use the scoped journal form with `-p err` and an explicit incident window, otherwise last 24 h. | Show timestamps, counts and allowlisted categories, never raw messages. Note retention, boot and sample limits. |
| Space, inodes and memory? | `df -hPl / /var`, `df -iPl / /var`, `free -h`, `swapon --show=SIZE,USED` | Include verified local data mounts. Check available memory, not just free. |
| Kernel or resource stalls? | Filtered `dmesg` as above; `cat /proc/pressure/{cpu,memory,io}` where supported. | Identify OOM, I/O errors or pressure; no matches are not proof of health. |
| Network ready? | `ip -br link \| head -8`, `ss -s` | Link and socket state alone do not prove reachability. |

Summarize material results: component, evidence, impact, unknowns. Never attribute a cause solely because a warning coincides with the incident.

## Level 2 — symptom first

Choose the least disruptive check that separates competing explanations. Skip unrelated categories. Do not run a disguised general overview.

- **Web unreachable:** distinguish DNS, connect, TLS, HTTP and authentication errors. For HTTPS start with `ss -Hlnt 'sport = :443'` on the verified endpoint. Verify expected bind address, proxy unit, configured backend listener and dependency health. A separate load balancer may own TLS. Check relevant `ip -br addr`, default routes or `firewall-cmd --state` only as needed. Local evidence cannot establish the client's path.
- **Service fails:** inspect selected systemd fields, then `systemctl show UNIT -p ActiveEnterTimestamp,ExecMainExitTimestamp,NeedDaemonReload`. Check relevant dependencies and bounded unit errors around last success and first failure. Verify the consumer operation separately when authorized.
- **Recent change:** `stat -c '%y %a %U:%G' PATH` on a verified non-secret file; `systemctl show UNIT -p FragmentPath,DropInPaths`. RHEL/Rocky/Alma: `rpm -q --last PACKAGE`; Debian/Ubuntu: `dpkg-query -W PACKAGE` for installed version, then `tail -500 /var/log/dpkg.log | awk '$3=="upgrade" {print $1,$2,$4}' | tail -6` where authorized. Correlation is not proof. Do not inspect shell history.
- **Permission denied:** `namei -l PATH`, `systemctl show UNIT -p User,Group`; SELinux where present: `getenforce`, `ls -ldZ PATH`; AppArmor where present: `aa-status --enabled; echo $?`. Count matching denial events in a bounded window without exposing audit data. Do not disable controls.
- **Slow or hanging:** `vmstat 1 5` (first data row is since boot), `ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head -6`, `findmnt -rn -O ro -o TARGET,FSTYPE | head -8`. Inspect relevant mounts only. Avoid recursive scans and potentially hanging remote mounts.

## Level 3 — targeted deep dive

Follow an evidence-backed hypothesis only. If installed and safe, use short samples such as `iostat -xz 1 3` or `mpstat -P ALL 1 3`, selected earlier boot evidence or a filtered change timeline. Bound to pane size and cost. Obtain separate approval for expanded scope, significant load or writes. Never silently change access route. Distinguish local dispatch, observed outcome and verified client recovery. End with impact, confirmed facts, remaining hypothesis and next discriminating check; honor deferred timing before normal closeout.
