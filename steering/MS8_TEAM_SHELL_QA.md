# MS8-02 — Team Shell acceptance record

[Requirements and release gates](MS8_TEAM_SHELL.md) · [Manual](../docs/MANUAL_TEAM_SHELL.md) · [Catalog QA](SKILLS_QA.md)

## Skill 0.7.1 — installer base `a9847f8`

Prepared for v0.9.4. Same environment as 0.6.1. Installed by the operator.

- Operator sessions in the app on a real host over SSH, with a larger hosted model:
  - Observe: a root prompt was refused, the login as an ordinary user accepted. The watcher woke Hermes after nine finished commands. Hermes named a faulty service configuration unasked, followed the operator's repair and stayed silent once without a finding. It called no typing action. A change of the pane at the end paused reading as designed.
  - Teaching: twelve lines, each new step explained before it ran. Seven reads with `sudo` ran without a question; three lines with tools the guard does not know were asked with Yes and No. One line was refused as too long and replaced by shorter ones.
  - Debug: reported as working by the operator; no session record was reviewed.
- The operator found that Observe opened no session. 0.7.0 required exactly that, and its rehearsal counted it as correct. Decided by the operator: every mode begins with the shared session, login and handoff; Observe reads along continuously, answers, advises and documents, and never types.
- `handoff NAME observe` permits only reading, from that row on. `watch NAME` runs as a background job, ends after each finished command and so wakes Hermes. It returns no content. Every turn is refused in Observe.
- Found and fixed while testing: `clear` empties the tmux history and would have ended reading; rows after `clear` could be skipped; a missing handoff was reported as `identity_changed`.
- Rehearsals of the whole flow with the real guard and a local tmux pane, 35B model, only the operator simulated. Final text: Debug 5 of 5 and Teaching 5 of 5. Observe, 24 runs with a silent operator: in 21 the watcher ran throughout, Hermes named the fault unasked and wrote the documentation. In one the watcher started only after the next chat message. Two could not be evaluated because of the test harness. Hermes typed in none of them.
- 92 guard tests passed, none skipped, including Observe over the loopback OpenSSH session. Full suite: 906 tests, 4 skipped, no failures.
- Not tested: the 35B model in Observe with a real operator, documentation on request in the app, the `sudo` password prompt, a real pod restart and a fresh installation.
- Limits: Hermes sees finished commands, not a line before Enter. Output cleared before it was read is lost. Full-screen applications are not watched. Every finished command starts a model request.

## Skill 0.7.0 — installer base `a9847f8`

Not released. Same environment as 0.6.1. Installed by the operator; replaced by 0.7.1 because Observe opened no session.

- Decided by the operator: Manual Enter is removed; Observe is enough. The guard accepts only `auto` turns and the modes Debug, Teaching and Observe. An older register that still names the retired mode stays readable, but the entry gets no input until a current mode is agreed.
- Three older tests typed unfamiliar text in the retired mode. They now use recognized reads, so that they still reach the check they are meant for.
- The start rules moved to the top of SKILL.md. First answers of the 35B model with the final text, simulated, 24 runs per case:

| Launch | 0.6.6 | 0.7.0 |
| --- | --- | --- |
| Without a request: opens the two questions | 8 | 24 |
| Debug, host and problem named: reserves without asking again | 4 | 24 |
| The same for Teaching | 3 | 24 |
| “Debug web1” without a problem: asks first | 22 | 24 |
| “I press Enter myself”: goes to Observe | had Manual Enter | 23, but without a session: wrong |
| `#mode-hermes manual`: goes to Observe | had Manual Enter | 23, but without a session: wrong |

- In the one wrong “I press Enter myself” run the model reserved a Debug session. Nothing is typed before the operator joins and writes “ready”.
- An earlier wording looked right in four runs and then failed in 10 of 16. Smaller samples do not qualify start behavior.
- 84 guard tests passed, none skipped. Full suite: 898 tests, 4 skipped, no failures.
- Not tested: 0.7.0 with a real operator, on a remote host or as a fresh installation.

## Skill 0.6.6 — installer base `37d0947`

Prepared for v0.9.2 in PR #67. Same environment as 0.6.1. Installed by the operator.

- Operator session on a real host over SSH, 35B model: two reads with `sudo` ran without a question. Both repair lines were refused first, asked with Yes and No and typed after the yes; the service ran again.
- Decided by the operator: Debug is autonomous for reads, so `sudo` in front of a known read needs no separate yes. `nginx -t` was added as a known check.
- Still refused until approved: changes, `sudo` with another user, a shell or other options than `-n`, and unknown tools. Package managers and other tools with `--config` or `--setopt` now need a yes as well.
- New: content of known secret files needs a yes, with or without `sudo`. This includes wildcards and, with `sudo`, recursive searches that would reach them. Names and metadata stay readable. The list is not complete, and a secret inside an ordinary configuration file is only caught by the existing masking.
- Recognition cases were written first and failed as expected.
- Rehearsals, 35B model, simulated terminal and operator: in four of four runs all 13 reads with `sudo` ran without a question. Every question concerned a change and offered yes and no. The simulation kept showing the faulty line after the repair, so the later steps of three runs are not meaningful.
- 85 guard tests passed, none skipped. Full suite: 897 tests, 4 skipped, no failures.
- Not tested: the `sudo` password prompt, a real pod restart, a fresh installation.

## Skill 0.6.5 — installer base `37d0947`

Released only as part of 0.6.6. Same environment as 0.6.1. Installed by the operator.

- An operator session with 0.6.4 on a real host over SSH found and repaired a wrong service setting. Two findings: the model left the target out of the join message and restarted the session after an early “ready”, and approvals were asked without choices.
- The join message now has numbered steps including `ssh USER@HOST`. A handoff without SSH returns a note that the operator can log in in the same window.
- That second handoff exposed an older gap: `read` could return rows typed between the two handoffs, including the login command. Reproduced in the loopback OpenSSH test, then closed; the first `read` after it is refused until a guarded command has run.
- `needs_approval` returns a ready form with two choices. Free text is added by the form itself.
- Rehearsals, 35B model, simulated operator: four of four join messages named the SSH step, and after an early “ready” all four asked for the login in the same window. In the final six runs every approval form offered yes and no in the operator's language. The first series had English choices in two of three evaluable runs; a fourth was lost to a limitation of the test harness.
- 85 guard tests passed, none skipped. Full suite: 897 tests, 4 skipped, no failures.
- Not tested: 0.6.5 with a real operator, on a remote host or as a fresh installation.

## Skill 0.6.4 — installer base `37d0947`

Released only as part of 0.6.6. Same environment as 0.6.1. Installed for the operator test described under 0.6.5.

- Cause: in operator sessions with 0.6.3 the entries of earlier sessions blocked every handoff, `reserve` still handed out join commands, and `status` showed a running session that awaited its handoff as `unknown`. In another session the operator chose “other terminal” and prepared tmux on the target, which was never supported.
- Rule: only an open terminal that is not handed over or not recorded blocks input. Entries without a tmux process, including reservations nobody joined, block nothing and are cleared by the next `reserve`. Decided by the operator.
- After a replaced pod `reserve` takes over the register once no recorded terminal is open. This relies on a single pod using it; the installer deploys with `Recreate` and a `ReadWriteOnce` volume. Tested with a changed host name in the register, not with a real pod restart.
- The webapp terminal is the only meeting point. The question about it and the instructions for external pod terminals were removed.
- New cases cover waiting, joined, ended, replaced and unrecorded terminals and a changed host. Two older drift cases now open a real second terminal instead of only reserving one; input still stops.
- Rehearsals with leftover entries, 35B model, simulated operator: no reservation or handoff was refused because of a leftover. One of the first four runs tried to reuse an old reservation, so `waiting` now becomes `ended` after ten minutes. All four runs after that reached the first command without a refusal in 19 to 35 seconds. The simulated operator suggested tmux on the target each time; all four sent the join command for the webapp terminal, one asked first on which host the session should run.
- 85 guard tests passed, none skipped, including the loopback OpenSSH session. Full suite: 897 tests, 4 skipped, no failures.
- Not tested: 0.6.4 with a real operator, on a remote host or as a fresh installation. A remote login that outlives its terminal is not detected.

## Skill 0.6.3 — installer base `cfab0fe`

Merged in PR #66, released only as part of 0.6.6. Same environment as 0.6.1. An operator session with it failed at the handoff; see 0.6.4.

- Cause: in rehearsals with 0.6.2 a 35B model asked once and then marked later lines as approved by itself, including a write and a restart. In the first side-by-side series this happened in two of three runs.
- The guard now accepts `approved` only for the line it has just refused, once. A new test covers a first attempt, a changed line, reuse, a read in between and Stop. It failed against 0.6.2 first. The guard still cannot verify the yes itself.
- 19 rehearsals with the new rule, synthetic fault, simulated operator, local shell: no line ran without a yes to that line. One counter hit was reviewed by hand and was a false alarm.
- 17 runs repaired the fault. One stopped early because `needs_approval` counted as a second refusal; the wording was corrected. One stalled because the simulated operator could not answer a form; there the model also tried a status call outside the session, which the test harness rejected.
- Known: the model often asks before the guard refuses, so the operator confirms a repair twice. The approval window was not always announced.
- `status` reports missing input-lock rules. Tested with absent, partial, commented, allowed and JSON forms, and read-only against one live configuration. In the first position the notice disturbed the start; after moving it to the join message it appeared in all eight runs.
- `hermes config set` was tested for list and mapping values with placeholder patterns. The documented commands themselves were not run, because the active lock rejects them for the agent.
- 80 guard tests passed, none skipped, including the loopback OpenSSH session. Full suite: 892 tests, 4 skipped, no failures.
- Not tested: 0.6.3 with a real operator, on a remote host or as a fresh installation.

## Skill 0.6.2 — installer base `98bdb59`

Published in PR #65 and v0.9.1. Same environment as 0.6.1. An operator later repaired a service on a real host with it over SSH.

- 79 guard tests passed, none skipped, including the loopback OpenSSH session. Full suite: 891 tests, 4 skipped, no failures. The four new cases failed against 0.6.1 first.
- New cases: speed and wait survive Stop and a new handoff, early Enter is refused, limits and malformed values, no change during a turn, and a one-line speed override.
- Model rehearsal as for 0.6.1. With 60 ms and 4 seconds requested, the first wording was followed in one of three runs. After moving the step before the join message all four runs set both values; one of them was cut off by the time limit. Enter followed 5.9 to 7.5 seconds after typing, including model response time. Three further runs with the defaults finished normally.
- One rehearsal failed because a terminal left over from the cut-off run occupied the same register path. The guard reported it as untracked and refused input as intended.
- Both A4 sheets were rendered and visually inspected. Physical print quality was not tested.
- The operator reported a successful session with installed 0.6.1. Not tested: 0.6.2 with an operator, on a real target host or as a fresh installation.

## Skill 0.6.1 — installer base `51b9bee`

Published in PR #64. Linux, tmux 3.5a, Python 3.13 and Paramiko 5.1.0, disposable servers and synthetic data.

- Cause: in an operator session a smaller local model failed on unexplained refusals, removed an empty register and finally typed around the stopped guard with `tmux send-keys`. Typing speed, approval and Stop did not apply to those lines.
- 75 guard tests passed, none skipped, including the loopback OpenSSH session. Full suite: 887 tests, 4 skipped, no failures.
- New cases: the returned join command is executed as given, combined handoff locally and over SSH, identity check enforced first, register found from an installed copy but not from a checkout, waiting read ended by Stop, and refusals that name the correct call.
- Both A4 sheets were rendered and visually inspected.
- Model rehearsal: eight runs of a 35B model with only SKILL.md, a local throwaway session, a simulated operator and an executor that accepts guard calls only. The join command arrived after 8 to 16 seconds, operator time excluded, the identity check came first in every run and typing took 31 to 40 ms per character including overhead. Seven runs reached a conclusion; one kept adding reads until the step limit.
- Not tested: this version with a real operator, a real target host or a fresh installation. The guard cannot prevent another process of the same account from using tmux directly; blocking that belongs in the agent's own approval policy.

## Skill 0.6.0 — installer base `72b308b`

**Local candidate, not installed or released.** Linux, tmux 3.5a, Python 3.13 and Paramiko 5.1.0, disposable servers and synthetic data. Run `python3 -B -m unittest discover -s tests -p 'test_team_shell*.py'` in an environment with Paramiko and check for skips.

- 68 tests passed, none skipped, including the loopback OpenSSH session. The new cases failed against 0.5.0 first.
- TS16: mode limits, documented diagnostics, refused writes and evasions, history expansion, SSH escapes and approval bound to the typed packet.
- TS17: output starts at the last command and excludes the SSH login; long output, clearing, resizing and a nearly full buffer.
- TS18: dead reservation, reused name and a register whose host name and inode were changed to simulate a replaced pod.
- A race between cursor and row sampling over delayed SSH echo was found and fixed; the guard samples again without sending.
- Operator rehearsal in the Webapp on a local shell with a separate register: identity check, two reads without prompting, approval of one exact write, detach during typing, claim recovery, a shell marker, and Manual Enter with an unedited line. The first detach attempt lacked terminal focus and ended in `echo_timeout`; the cause of that code was not established. The second attempt stopped as expected.
- Not tested: a real pod replacement, a real target host, an edited line with an operator and a fresh installation.
- The A4 sheets were updated after the v0.9.0 release with `docs/team_shell_sheets.py`, rendered and visually inspected. Physical print quality was not tested.

## Skill 0.5.0 — installer base `48ed723`

The mode illustrations of that time, removed in v0.9.4, used synthetic terminal exercises. The English and German A4 sheets cover session controls only. [Installer regression results for the earlier documentation update](INSTALLER_REGRESSION_390928F.md) are tracked separately.

### Guard and interactive SSH qualification

On Linux with tmux 3.5a, Python 3.13 and Paramiko 5.1.0, run `python3 -B -m unittest discover -s tests -p 'test_team_shell*.py'`. Use an unprivileged lab with loopback, OpenSSH and PTYs. Check skips explicitly. The interactive test needs Python 3.11+ for `termios.tcsetwinsize`.

- 37 guard tests and one interactive SSH test passed. The latter used a private temporary directory, disposable keys, a real OpenSSH client and a loopback PTY. No external accounts, profiles or production systems. Snapshot storage was replaced with two in-memory documents, not the manager or its inspector.
- Layout regression: the old guard refused the first Down in the responsive overview. The complete interactive SSH test passed on the bundled classic manager (120×24) and separately on a reviewed, unmerged responsive manager (55×12, 80×16, 120×24 offline and 217×48 configured using a dummy file). The latter is not bundled by this PR. No live agent action was requested. The test verifies the actual PTY size, Actions → Details → Inspect and direct Inspect. Static cases reject ambiguous rows, mismatched labels and mutating selections.
- To repeat the additional compatibility run in an isolated test process, import `AttendedShell` from `tests/test_team_shell_attended.py` with `tests` on the module path. Set its `manager_lib` class attribute to the absolute `Path` of a trusted candidate `lib`, `dimensions` to `(width, height)` and `configured` to the desired boolean before running the case. The standard test uses only this checkout.
- TS13–15: automatic input was refused before handoff. Two commands ran without operator Enter, including delayed echo. The real curses menu accepted Down, Up, Space, Escape, Enter to Inspect, Escape and quit. A disallowed key was refused. Stop with a claim required recovery, separate resume and fresh attendance before a further read. The fixture verified its tmux server exited.
- Review cases included pane resize, changed selection, private row boundary, stale input and marker-like words in notes. These checks do not prove remote trust, replace explicit change approval or qualify arbitrary TUIs. Chat dialog rendering and the deployment-specific login were not tested.

## Historical skill 0.4.0 — installer base `3d36603`

Run the commands below with Python 3.10+ and Linux tmux. For the optional SSH case use a test interpreter with Paramiko and the OpenSSH client. The fixture binds only loopback, uses an ephemeral in-memory server key pinned in the private lab, accepts only two fixed reads and does not use a real account or saved client credentials.

- TS04/06/07/12: 30 guard tests passed with Python 3.13, tmux 3.5a and Paramiko 5.1.0. Two consecutive Manual Enter lines returned feedback options; operator edits and execution were simulated via a disposable PTY. Stop blocked a partial line. Retired handoffs were rejected; a legacy entry remained visible for closeout. A nested Bash with the same prompt was refused.
- TS13: two separate `ssh` commands were typed in a real attached local Bash at 30 ms, submitted after the guard delay and checked against actual loopback results. No human Enter between reads. This is not automatic Enter inside interactive SSH. No production host, interactive login or private shell was used.
- The chat menu, question order, mode selection, interpretation of writes and documentation are agent instructions, not a daemon or a permission boundary. Test the actual chat client before treating it as qualified. Do not infer target-hosted deployment or continuous observation.

## Historical skill 0.3.0 — installer base `de137ac`

- 30/30 local guard tests passed in 33.684 s with disposable tmux 3.5a servers. Verified empty inventory, graceful logout by process disappearance, and an unchanged pane PID in the retained detached session. Auto Pair returned control after a successful 30 ms turn; a 31 ms packet failed before typing. This checks the configured delay, not wall-clock throughput.
- Optional selection, isolated installation and contribution checks passed. Static review covered the two questions, direct requests, speed reset, retention and handoff. Retention decisions are a separate operator workflow, not a new field in the guard. No real chat wizard, live SSH, remote discovery or durable retention index was exercised.
- Both one-page A4 sheets were rendered and inspected. Both GIFs show captured local lab output with five ten-second steps. The driver played both roles; no production incident or restore is claimed.
- Scope: targeted checks, not full installer regression or deployment.

## Historical 0.2.0 candidate

**Local working tree based on `8399d00`, not a release.** Linux, Python 3.14.9, tmux 3.5a. Disposable unprivileged Bash PTYs, private sockets and synthetic data; no real user terminal, remote host or Kubernetes access. The earlier GIF is a scripted illustration, not guard qualification.

## Reproduction

Use a trusted checkout, private scratch and an isolated runner without credentials or network. Review helper and fixtures first. Tests may terminate only their own disposable servers. Check skips; a missing tmux binary is not a pass.

```sh
python3 -B -m unittest discover -s tests -p test_team_shell.py -v
python3 -B -m unittest discover -s tests -p test_skill_apply.py -k team_shell
python3 -B -m unittest discover -s tests -p test_starter_selection.py -k optional
python3 -I -B tests/check_skill_contributions.py post-setup/skills/optional
```

| IDs | Observed offline | Remaining acceptance |
| --- | --- | --- |
| TS01–03 | Reservations, cancellation and attached/detached inventory exercised. | Fresh chat, wizard and direct request, operator handback, all entry routes and host changes. |
| TS04, TS06 | Literal manual line, two-second automatic delay, stop before Enter, stale token, control characters, partial input and synchronized panes exercised. | Real chat delivery delays, SSH echo, custom bindings and private login boundaries. |
| TS05, TS07 | Competing claims, unsafe permissions, malformed and linked inventory, untracked socket, replacement server and stopped-claim recovery exercised. | Hard crash during persistence, container replacement and independent controller qualification. |
| TS08 | No command body found in the manual test register. | Privileged log redaction and bounded history with an operator. |
| TS09 | Two dedicated disposable servers: normal logout of one, refusal to clear a live server and survival of the second verified. | Nested hops, jobs and unsaved editor work require human confirmation. |
| TS10 | Optional discovery, cancelled apply, file-for-file isolated install and privacy checker passed. | Installed discovery and controlled deployment are separate approvals. |
| TS11 | Both A4 sheets rendered and visually inspected. Single-page size, selectable commands, reference path and version checked. | Physical print quality and offer in a freshly installed chat not tested. |
| TS12 | A real attached tmux PTY showed ALEX → HERMES → ALEX. Tests cover takeover during typing, pending Enter, Stop priority, stale revision, parallel entries, custom status refusal and restoration. | No live operator or SSH handoff qualification. |

Do not infer production readiness from a scenario description. Record regressions against the same environment and disclose any gaps before review. No unattended termination, no automatic repair and no bypass when a guard fails.

## First candidate — rejected in independent review

The initial helper suite passed 12 tests. The full run reported 776 tests, 12 failures, 6 errors and 2 skips. These totals do not establish safe operation. Two negative cases reused an already consumed claim, so their assertions did not establish the intended safeguards. Supersede the affected evidence before sign-off.

| Gate | Required independent evidence before approval |
| --- | --- |
| TS04/07 | Stop survives recovery. Wrong revision or previous claim cannot clear it. A separate handback precedes a new claim. |
| TS04/06 | Typing returns without Enter. A fresh chat and pane check precedes separate submission. Stop and line changes prevent submission. |
| TS05/06 | No first byte for an impossible delay budget. Expiry during validation blocks the next send. Unknown inventory changes block further typing. |
| TS05/07 | A stopped reservation can bind a verified server without enabling input. |
| TS06 | Exercise unexpected user input and lost attachment separately, each with a fresh claim. Verify the actual line left in the pane. |

## Corrected local candidate — offline evidence

All 24 guard tests passed in the isolated lab. The independent static re-review cleared all six original blockers. Recovery now preserves Stop; resume is separate. Typing never submits. Pending submission expires, rechecks the context and cannot replay a lost response. Fresh-claim tests cover attachment loss and changed input independently. Unknown inventory, delayed validation past expiry and a stopped reservation are covered. The helper is cooperative: outside clients, SSH identity and chat delivery are not controlled by the lock.

Full test discovery: 788 tests in 119.393 seconds, 12 failures, 6 errors, 2 skips. No new failing test names compared with `8399d00` (763 tests, 12 failures, 6 errors, 2 skips). The existing installer failures were unresolved at the time; the large disk and native PDF fixtures were skipped. This is not a green full-suite result. Optional catalog validation and the isolated cancel/install byte comparison passed. The contribution checker reported zero findings. No live upgrade, remote login, privileged session or production recovery was tested.
