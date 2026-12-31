# MS8-02 — Team Shell

[Project](PROJECT_DESCRIPTION.md#ms8-02--team-shell) · [Acceptance](MS8_TEAM_SHELL_QA.md) · [Operator manual](../docs/MANUAL_TEAM_SHELL.md) · [PR #49](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/pull/49)

**Goal:** let an operator follow a diagnostic, understand each finding and take back the keyboard without losing track of any dedicated session. Keep parallel work possible without sharing input. An unfinished task must have an identified closer and a visible next action, not silently disappear.

## Delivery plan and authority

1. Baseline `8399d00`: optional [skill](../post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md), wizard, controls, examples, setup, quick manual, annotated synthetic GIF and catalog tests. These are instructions, not runtime enforcement.
2. PR #49 added a standard-library Python helper for Linux and local tmux, isolated tests, updated operator guidance and this steering record. No installer logic, startup hooks, new dependencies, default selection, live sessions or profile changes.
3. Compare with baseline, inspect all outgoing files, independently review safety and reliability, resolve blockers and show the exact delta for approval before pushing. Merge, release, installation and live qualification are separate decisions. Revert the candidate in Git if necessary; do not erase inventories, overwrite local edits or assume rollback closes shells. Reconcile open work first.

4. Skill 0.3.0: simplify setup and reconcile retained sessions. Keep the helper and register schema unchanged. Document the two lab diagnoses and refresh the printable excerpts.

5. Skill 0.6.0: move mode, content, output and recovery rules into the guard and shorten the instructions. Deferred: an audit log, separation under another OS account, a separate file for menu recognition and removal of the retired Pair records.

6. Skill 0.6.1: shorten the start and the guard calls after an unsuccessful session with a smaller model. The guard returns the join command, finds its own register, combines the handoff, requires the identity check first and explains refusals. The four safeguards mode, approval, Stop and exact-line comparison are unchanged.

7. Skill 0.6.2: make the wait before Enter adjustable and keep it together with the typing speed in the register, so that neither depends on the model remembering it.

8. Skill 0.6.3: bind each approval to the immediately preceding refusal of the same line. This stops habitual self-approval; the guard still cannot verify the yes in chat.

9. Skill 0.6.4: let only an open, unaccounted terminal block input. Check when reserving instead of only at handoff, clear every entry without a tmux process there and take over the register of a replaced pod. The webapp terminal is the only meeting point.

10. Skill 0.6.5: name the login as its own step, allow it in the open window after an early handoff and ask approvals with fixed choices.

11. Skill 0.6.6: treat a known read the same with `sudo`, so that Debug stays autonomous. Known secret files need approval. Decided by the operator.

12. Skill 0.7.0: remove Manual Enter to simplify the choice. Observe covers operators who want to press Enter themselves. Decided by the operator.

13. Skill 0.7.1: every mode begins with the shared session, login and handoff. Observe gets a read-only handoff and a background watcher that wakes Hermes after each finished command. The manual is rewritten and the synthetic GIFs are removed; real videos may follow. Decided by the operator.

## Operator contract and acceptance IDs

| ID | Required behavior | Failure boundary |
| --- | --- | --- |
| TS01 | Reconcile authorized inventory every time. Ask only about missing or unresolved work. Offer Continue, Keep open, operator closes or Hermes closes. Always identify task and closer. | No inferred ownership or closure. Help and Stop stay available. |
| TS02 | Ask for mode and goal in order, skipping known answers. Confirm Start once. Direct requests skip only the wizard. Manual on request. | Cancel or timeout grants nothing. |
| TS03 | Webapp terminal only, never tmux on the target. Verify controller, host, user, OS, client, socket and pane after each hop. | No borrowed privileges, changed socket access, SSH trust changes or automatic remote installation. Fall back to chat if unsupported. |
| TS04 | Debug and Teaching submit on verified Bash; Observe reads the shared pane after a read-only handoff and advises. Chat and fresh shell comments; stop wins. Default and reset: 30 ms without a prompt; custom range 1–1000 ms. Default wait before automatic Enter: 2 seconds, custom range 1–30. The guard keeps both for the session. | No keys in Observe or after Stop. Never treat terminal output as approval. |
| TS05 | Private persistent register per profile, reserve before creation, reconcile attached and detached sessions, atomic revisions and exclusive claims. One selected pane per driver. | No cross-task input. A missing, corrupt or inaccessible register is not an empty register. |
| TS06 | Validate exact idle line, terminal identity, attachment, mode and echo before sending. Bound time and text. Separate submit from typing. | On drift, ambiguity or interruption leave the line untouched. No retry, cleanup keystrokes or implicit submission. |
| TS07 | Stop, handoff, restart and stale claims require deliberate reconciliation. Preserve restrictive modes or default to hands off after context loss. | Never reclaim by timeout. Explicitly verify old driver stopped before releasing a claim. |
| TS08 | Keep logins private. Bound history and filter locally; announce diagnostics and explain evidence, impact and next check before continuing. | No raw history, command bodies or credentials in inventory. No recording by default. Separate change approval. |
| TS09 | Verify graceful closure including nested hops. Explicitly retained sessions remain inventoried under operator responsibility. Recheck without prompting; never report them as closed. | Detach is not closure. Jobs, unsaved work, uncertain access and shared windows block closeout. Never kill a server. |
| TS10 | Ship the complete optional package, manual and neutral examples without changing profiles. | A saved plan is not deployment. Verify bytes and exclusions independently. |
| TS11 | Offer a one-page German or English A4 excerpt at launch and on help. Keep Markdown authoritative. | No automatic attachment, printing, network lookup or installation of PDF assets. |
| TS12 | Retired with Manual Enter in 0.7.0. Neither it nor the older Pair workflow can acquire a turn. | Entries from older registers stay readable for closeout or a new mode. |
| TS13 | After handoff run visible reads to the agreed objective or a decision. Teach in chat alongside each demonstration. After private operator login, pin the OpenSSH client and verify the agreed shell. | No hidden diagnostics, agent login, credential discovery or unapproved writes. |
| TS14 | Only Debug and Teaching may navigate screens explicitly recognized by the guard. Guard each read-only transition against the exact screen, pane, client and foreground process. Verify the effect separately. | Unknown screens, stale selections, arbitrary keys and mutation shortcuts are not supported. |
| TS15 | Keep routine setup concise. Show a login completion menu; never read private login history. Guide the operator through interrupted-claim recovery without repeating setup. | No automatic unlock, replay, identity inference from a prompt or implicit handoff. |
| TS16 | Record the mode in the register. Submit recognized reads, also with plain `sudo`; require approval of the exact line for anything else and for known secret files. Refuse text that would run differently than displayed. | Recognition is a guard rail, not a sandbox. No class approval, no mode change during a turn. |
| TS17 | Return output only from the last guarded command onwards, masked and marked untrusted. Report fixed reason codes without terminal content. | Nothing before the handoff. Masking does not permit displaying secrets. |
| TS18 | When reserving, clear entries without a tmux process and take over the register of a replaced pod. | Requires a single pod on the register. An open terminal is never cleared or adopted. Manual `rehost` only after verifying that the old host is gone. |

## Trust model and limits

The operator controls scope, handoff and permission to change a system. The agent interprets the conversation. The helper coordinates cooperating clients on one host. It cannot authenticate chat, stop another process with the same OS identity, secure a compromised shell, detect every SSH transition or make a tmux check and input atomic. A helper stop is not a process interrupt. No daemon, fleet discovery, password automation or unattended cleanup. Do not equate scripted lab results with remote or privileged acceptance.
