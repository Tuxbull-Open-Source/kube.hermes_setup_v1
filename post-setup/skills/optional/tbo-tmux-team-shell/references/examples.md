# Evidence and examples

## History and privacy

Before handoff and during login read nothing. Afterwards use the guard's `read`, which starts at the last guarded command. “history 100” never reaches further back. Filter at the source to counts, timestamps or status codes. No raw logs, payloads, shell history files or recording. If safe filtering is impossible, ask for a sanitized excerpt and report the gap.

## Teaching in the shared terminal

Goal: understand recent installs on an authorized RPM-based host.

1. **Chat before:** “We will look at recently installed packages. `rpm` queries the local package database, `-q` selects query mode, `-a` includes all packages, and `--last` sorts by installation time, newest first. The pipe sends that list to `head`, which shows the first ten lines.”
2. **Terminal:** actually run it through the guard.

   ```sh
   rpm -qa --last | head
   ```

3. **Chat after:** describe the actual packages and timestamps, the real error or the missing evidence. Install time alone does not show who started a transaction or why. A successful `head` can hide an upstream error. Continue with the next useful read; ask questions only in chat.

## Other examples

- **SELinux:** “First I will check whether SELinux is enforcing policy.” Enforcing alone does not establish a denial. Correlate filtered AVC counts with service and time. Never disable enforcement as a shortcut.
- **Spam trainer:** distinguish the scheduled run from its success counters, and examined from learned counts. Do not read messages or start training.
- **Linux service:** begin with consumer impact and scoped state. No restart under investigative authority.
- **Ambiguous destination:** “Which exact host do you mean?” Wait. No search. After handoff compare the first identity result with the answer, not with the prompt.
- **Approval for one line:** “The next step is `sudo systemctl restart postfix`. Mail delivery pauses for a few seconds. Run exactly this line?” Approval covers this line once.

## Protocol acceptance rehearsal

Use an approved disposable local session and synthetic data, never a production shell.

| Rehearsal | Required observation |
| --- | --- |
| Two drivers request the same pane | Only the first claim is stored. The other sends no keys. |
| Driver disappears with a partial command | Blocked. No Enter, replay or automatic reclaim; the old claim cannot send. |
| Handoff cancelled | No new writer. The operator resolves the line and hands back explicitly. |
| Server restarts with a recycled session ID | Old identity not reused; blocked until reconciled. |
| Mode Observe | `read` works from the handoff on; every turn is refused. |
| Unfamiliar command in Debug | Refused before the first key until that exact line is approved. |
| Marker typed in the shell | Blocked until Stop, handback and resume. |
| Detach during typing | No further keys. |

Also check blank invocation versus direct task, both selectors, 30 ms without prompting, invalid speed, SSH echo lag, an explicit Keep open and later verified closure. Repeat closeout with an unreachable server and an interrupted reservation: neither proves closure. Record only what was observed; a local rehearsal is not remote qualification.
