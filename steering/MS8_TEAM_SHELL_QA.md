# MS8-02 — Team Shell acceptance record

[Requirements and release gates](MS8_TEAM_SHELL.md) · [Manual](../docs/MANUAL_TEAM_SHELL.md) · [Catalog QA](SKILLS_QA.md)

## Skill 0.5.0 — installer base `48ed723`

### Documentation follow-up after #52 — comparison with `390928f`

The [Persona Manager walkthrough](../docs/MANUAL_TEAM_SHELL.md#teaching-lab-inspect-a-snapshot-in-persona-manager) shows the responsive preview, not a new installer build. The new GIF uses a disposable tmux lab with two synthetic snapshots. Both one-page A4 sheets distinguish `[V] Inspect` from `V Details` and `Inspect:`. The installer, optional skill and tests are unchanged.

**Full discovery was not green.** On Debian 13, Python 3.14.9 and Hermes 1.1.1, the baseline and documentation checkout produced the same sorted failure and error IDs. No additional failing tests were observed.

| `python3 -B -m unittest discover -s tests -v` | Run | Passed | Failures | Errors | Skipped |
| --- | ---: | ---: | ---: | ---: | ---: |
| Main `390928f` | 802 | 781 | 12 | 6 | 3 |
| Documentation candidate | 802 | 781 | 12 | 6 | 3 |

The matched runs used temporary homes, read-only sources, network restrictions, a short scratch path, `TERM=dumb` and `PDF_CREATE` pointing to the trusted native renderer. The native PDF and localhost Ansible tests passed. Earlier sandbox runs also failed on directory traversal, terminal mode, local Git metadata and Ansible IPC; the initial candidate run reported 20 failures, 39 errors and 2 skips. These were not the matched comparison conditions.

The opt-in `test_large_home` passed with `HERMES_LARGE_BACKUP_TEST=1` in the initial run (100,001 entries, pack and online pack, verified restore). The two optional SSH tests skipped without Paramiko passed separately with Python 3.13, Paramiko and disposable loopback fixtures (`-p 'test_team_shell*.py' -k ssh`). No live cluster or production restore was tested.

The remaining failures affect native Persona capture/writes, skill locks, Stock and transport. This runtime differs from the 1.0.8 version and module fingerprints required by some native checks. Reproduce in the qualified image before attributing individual failures or changing compatibility gates. This comparison is not a release qualification.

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

Full test discovery: 788 tests in 119.393 seconds, 12 failures, 6 errors, 2 skips. No new failing test names compared with `8399d00` (763 tests, 12 failures, 6 errors, 2 skips). The existing Persona, skill lock, Stock and transport failures remain unresolved; the large disk and native PDF fixtures were skipped. This is not a green full-suite result. Optional catalog validation and the isolated cancel/install byte comparison passed. The contribution checker reported zero findings. No live upgrade, remote login, privileged session or production recovery was tested.
