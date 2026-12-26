# Team Shell: debug together without losing track of sessions

**This Markdown manual is the reference.** For the wall, print the one-page A4 excerpt: [Deutsch](TEAM_SHELL_DE.pdf) · [English](TEAM_SHELL_EN.pdf). The sheets cover common controls, not the complete safety and recovery procedure. Check the skill version in the footer. When controls change, update this manual first, then refresh both sheets together.

Use one tmux pane to watch Hermes type, take over the keyboard or ask it to observe. Several tasks can stay open. Only one person or agent types in the selected pane at a time.

## Count warnings and close only the finished session

![Two lab sessions are listed. A warning count is typed, submitted and verified. Only the unrelated review session remains.](images/team-shell.gif)

Five steps, ten seconds each. The terminal text comes from an isolated tmux rehearsal with synthetic data. This illustrates the workflow, not the guard: a test driver plays both roles; the captions explain who would act. `clients: 0` means detached, not closed. In a real session attach and confirm control before typing.

1. **Check the inventory.** Keep `review` open for its current task. Select `logs` for the diagnostic. Assign yourself to close `logs` and agree who will close `review`.
2. **Inspect the sample.** To reproduce this in an empty disposable directory, create a new sample with `printf '%s\n' INFO WARN INFO WARN > demo.log` only if the file does not exist. Run `cat demo.log` yourself.
3. **Request Manual Enter.** In chat: “Count lines containing exactly WARN in demo.log. Type the command, but I will press Enter.” Hand over the empty prompt. Wait until Hermes hands it back.
4. **Read before submitting.** Check `grep -c '^WARN$' demo.log` and press Enter yourself. The result is `2`. This counts matching lines; it does not diagnose a fault.
5. **Close `logs`.** Check for jobs or unsaved work. Exit its dedicated shell normally. Ask for `#status-hermes` in chat. Verify that `logs` disappeared and `review` still has its original identity and closer. Close `review` separately when its task ends. The rehearsal did this after the last frame.

## Set up once

Install the complete [optional package](../post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md) following the [catalog instructions](../post-setup/skills/README.md#install-a-catalog-skill). It does not install tmux or grant access. Before agent input, review the [local guard and restrictions](../post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md). Each managed session needs its own private socket. Unsupported terminals remain operator-driven. Check `tmux -V` on the machine that will host the session. Use an authorized private account and a dedicated, non-sensitive terminal. Keep login and password entry private.

Start a fresh chat. Where skill shortcuts are supported, use `/tbo-tmux-team-shell` for guided setup. Otherwise ask for Team Shell by name. Add an objective to skip the wizard, for example:

> Use Team Shell. I am connected to the lab. Observe only and explain the last command.

**Every launch still asks about unfinished sessions.** Mention any session missing from the list, even if detached or started before tracking began. A new task does not cancel an old one.

| Choice per session | What happens |
| --- | --- |
| Continue | Keep an active task open with its designated closer. Choose the pane to drive separately. |
| I will close it | You log out. Hermes checks that this session ended. |
| Hermes will close it | Review the target, jobs, potential data loss and recovery options. Explicitly approve graceful logout in chat. |

Before starting, agree on a private, persistent [inventory](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md#required-inventory-and-closeout). It records identifiers and responsibility, not terminal output. If ownership or access is uncertain, resolve it before driving. A stopped agent cannot close a session for you. A lost connection is not proof of logout.

## Choose where tmux runs

**First session:** Ask for Team Shell, confirm there are no older sessions after checking the agreed locations, and approve a private register. Choose Webapp, Manual Enter and a task alias such as `logs`. Select yourself as closer. Confirm Start. After Hermes reserves the alias, follow its verified connection step in a clean terminal. Check the inventory now shows the attached session. Confirm the host, user and pane in chat and say “You can type the warning count in logs; I will press Enter.” A reservation alone is not a handoff.

| Entry | How to join |
| --- | --- |
| Webapp | Open Terminal beside chat. Verify that it shares the approved host and account with the agent. |
| External terminal → agent pod | Ask for the exact verified attach command for the current cluster, pod, container and user. Pod replacement can lose the session. |
| Target host | Start a dedicated session there. Both parties need authorized access to its socket. If unavailable, run commands yourself and share sanitized results in chat. |

Use the [setup guide](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md) for command templates. Confirm the host, account and pane before handing over. Do not share a socket publicly or change its permissions to make this work.

## Control the session

### Pair mode: take turns at the same prompt

1. Send `#mode-hermes pair` in chat. Choose the dedicated session and a short public alias, for example `alex`. The operator starts. A session-local bar stays visible: `TEAM SHELL | PAIR | DRIVER: ALEX | 100 ms | 2 sessions`. The count includes all registered entries, not just attached clients.
2. At an empty prompt, ask “Count the warnings in demo.log; I will press Enter.” Send `#give-hermes` in chat. Wait for acknowledgment and `DRIVER: HERMES`. Hermes may type one agreed command. Over SSH you always submit it yourself.
3. When the bar returns to `ALEX` and Hermes confirms the handoff, check the line and press Enter. To take over earlier send `#take-hermes`. Wait for acknowledgment. The partial line stays in place. Check it before editing; do not press Enter blindly.
4. You can now run your own checks. Give control back explicitly for another command. To leave Pair, ask for another mode at an idle boundary. The session returns to its inherited status line.

`#stop-hermes` has priority over both commands. Neither `#give-hermes` nor `#take-hermes` releases a stop. A shell marker cannot grant input authority. If the bar is missing, stale or disagrees with chat, do not type. Reconcile with `#status-hermes`. The bar reports the last recorded handoff, not a physical keyboard lock. A command may still be running.

### Chat controls

| In chat | Effect |
| --- | --- |
| `#help-hermes`, `#status-hermes`, `#setup-hermes` | Show the [quick manual](../post-setup/skills/optional/tbo-tmux-team-shell/references/manual.md), inventory and current settings, or setup wizard respectively. |
| `#mode-hermes` | Choose `debug` (pause at findings), `teaching` (explain each step), `pair` (alternate), `observe` (no input) or `manual` (you submit). |
| `#take-hermes` | Pair: request the keyboard for yourself. Wait for confirmation. |
| `#give-hermes` | Pair: hand one agreed command to Hermes in chat. Not permission to make changes. |
| `#speed-hermes 30`, `#speed-hermes reset` | Set milliseconds per character or restore 100 ms. Automatic Enter waits at least two seconds after typing. |
| `#explain-hermes` | Pause for an explanation. |
| `#stop-hermes` | Hands off on detection. Wait for acknowledgment before typing. This does not interrupt a running command. |
| `#continue-hermes` | Request handback. After Stop explicitly return control in chat and recheck the pane. |

Prefer chat. At an idle interactive Bash prompt with comments enabled, a standalone marker can also be entered as a comment. Never type over another writer or into an application. Hermes checks markers on reads, not continuously. The helper serializes cooperating writers but does not control other clients, listen to chat or interpret shell comments. A marker can block further input even after handback: the guard rejects `-hermes` anywhere on the screen or in its bounded history. Prefer chat controls. Auto submission requires a separate checked step. Use Manual Enter if you need to intervene before submission. After lost context explicitly confirm the mode and hand back control.

**Finished?** Detaching with Ctrl+B then D leaves the shell running. Check every session of the completed task, exit nested logins first and verify closure. Ask for a final list of other tasks, their open sessions and who will close them. After a crash, reconcile the register with live tmux metadata at the next launch.
