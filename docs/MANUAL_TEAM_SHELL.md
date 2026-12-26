# Team Shell: debug together without losing track of sessions

**This Markdown manual is the reference.** For the wall, print the one-page A4 excerpt: [Deutsch](TEAM_SHELL_DE.pdf) · [English](TEAM_SHELL_EN.pdf). The sheets cover common controls, not the complete safety and recovery procedure. Check the skill version in the footer. When controls change, update this manual first, then refresh both sheets together.

Use one tmux pane to watch Hermes type, take over the keyboard or ask it to observe. Several tasks can stay open. Only one person or agent types in the selected pane at a time.

## A PDF download returns 404 after deployment

![Alex reproduces an HTTP 404. Hermes prepares a directory listing. Alex spots the case mismatch, restores the requested path and compares the downloaded PDF.](images/team-shell.gif)

1. **Reproduce the customer request.** In this local web server, `$url` points to `/Guide.pdf`. The server responds with 404, so check the path before restarting it.
2. **Hand over one check.** In Pair mode, Alex sends `#give-hermes` in chat and asks Hermes to list the published files. The status shows `DRIVER: HERMES` for that turn.
3. **Keep Enter manual.** When the keyboard returns to Alex, the command is visible but has not run. Alex checks `ls -1 public/` and presses Enter.
4. **Compare exact names.** The server has `guide.pdf`, not `Guide.pdf`. Alex adds an alias in this disposable web root. For a real deployment, correct the release or routing configuration through its normal change process.
5. **Verify the original link.** Alex downloads the file again. `cmp` reports success: the response matches the intended PDF byte for byte.

## Can we recover a document from last night's backup?

![A truncated gzip archive fails. The pair checks a previous archive against its manifest, lists its contents and extracts the document to a separate directory.](images/team-shell-backup.gif)

1. **Reject the broken archive.** `gzip -t` reports an unexpected end of file. Stop before writing anything to the destination.
2. **Don't trust size alone.** The archives look nearly the same size, but the newer stream is incomplete.
3. **Check the fallback.** With a separate handoff for each check, Hermes prepares the commands and Alex submits them. `sha256sum -c` verifies the previous archive against a saved manifest. Use an independently trusted reference.
4. **Check the contents.** The older archive passes the gzip test. `tar -tzf` shows the required manual.
5. **Extract away from production.** Alex uses an empty directory and a trusted lab archive. The terminal checks for a nonempty file. The rehearsal also compared the extracted bytes with the original. This does not prove a service restore.

Both walkthroughs use captured tmux output and the actual Pair guard in isolated sessions. A test driver played both roles; the chat captions explain the decisions. Each step lasts ten seconds. The web server listened only on loopback. The backup exercise deliberately truncated a disposable copy. No production data was used. After each exercise the driver exited the dedicated shell and verified an empty register. In your own session, check jobs and nested logins first, then verify closure with `#status-hermes`.

## Set up once

Install the complete [optional package](../post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md) following the [catalog instructions](../post-setup/skills/README.md#install-a-catalog-skill). It does not install tmux or grant access. Before agent input, review the [local guard and restrictions](../post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md). Each managed session needs its own private socket. Unsupported terminals remain operator-driven. Check `tmux -V` on the machine that will host the session. Use an authorized private account and a dedicated, non-sensitive terminal. Keep login and password entry private.

Start a fresh chat. Where skill shortcuts are supported, use `/tbo-tmux-team-shell` for guided setup. Otherwise ask for Team Shell by name. Add an objective to skip the wizard, for example:

> Use Team Shell. I am connected to the lab. Observe only and explain the last command.

## Start with two questions

1. **Where shall we meet?** Use the Webapp terminal or name an authorized target as `user@host`. External pod attachment is available on request, not a third setup prompt.
2. **What shall we do?** Guided Debugging is the default. Describe the problem or choose a different mode. Already supplied answers are not requested again.

New sessions use **30 ms per character** without a speed prompt. A short Start summary covers tracking, scope and who closes the shell. Start does not hand over the keyboard or authorize a repair. Hermes checks the helper internally rather than asking you to certify a commit. Ask for the A4 sheet in chat if you want to print the controls.

**Every launch checks the inventory.** When all entries are accounted for, there is no extra question. A missing register is not an empty register. Mention any session missing from the list, even if detached or started before tracking began. A new task does not cancel an old one.

| Choice per session | What happens |
| --- | --- |
| Continue | Keep an active task open with its designated closer. Choose the pane to drive separately. |
| Keep open | Explicitly retain the session under your responsibility. It stays on the follow-up list and is rechecked without another prompt. |
| I will close it | You log out. Hermes checks that this session ended. |
| Hermes will close it | Review the target, jobs, potential data loss and recovery options. Explicitly approve graceful logout in chat. |

Before starting, agree on a private, persistent [inventory](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md#required-inventory-and-closeout). It records identifiers and responsibility, not terminal output. If ownership or access is uncertain, resolve it before driving. A stopped agent cannot close a session for you. A lost connection is not proof of logout.

## Choose where tmux runs

**First session:** Ask for Team Shell, confirm there are no older sessions after checking the agreed locations, and approve a private register. Choose Webapp, Manual Enter and a task alias such as `web`. Select yourself as closer. Confirm Start. After Hermes reserves the alias, follow its verified connection step in a clean terminal. Check the inventory now shows the attached session. Confirm the host, user and pane in chat and say “You can list the web root in web; I will press Enter.” A reservation alone is not a handoff.

| Entry | How to join |
| --- | --- |
| Webapp | Open Terminal beside chat. Verify that it shares the approved host and account with the agent. |
| External terminal → agent pod (on request) | Ask for the exact verified attach command for the current cluster, pod, container and user. Pod replacement can lose the session. |
| Target host | Start a dedicated session there. Both parties need authorized access to its socket. If unavailable, run commands yourself and share sanitized results in chat. |

Use the [setup guide](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md) for command templates. Confirm the host, account and pane before handing over. Do not share a socket publicly or change its permissions to make this work.

## Control the session

### Pair mode: take turns at the same prompt

1. Send `#mode-hermes pair` in chat. Choose the dedicated session and a short public alias, for example `alex`. The operator starts. A session-local bar stays visible: `TEAM SHELL | PAIR | DRIVER: ALEX | 30 ms | 2 sessions`. The count includes all registered entries, not just attached clients.
2. At an empty prompt, ask “List the files in the web root; I will press Enter.” Send `#give-hermes` in chat. Wait for acknowledgment and `DRIVER: HERMES`. Hermes may type one agreed command. Over SSH you always submit it yourself.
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
| `#speed-hermes 100`, `#speed-hermes reset` | Slow down to 100 ms per character or reset to 30 ms. Automatic Enter waits at least two seconds after typing. |
| `#explain-hermes` | Pause for an explanation. |
| `#stop-hermes` | Hands off on detection. Wait for acknowledgment before typing. This does not interrupt a running command. |
| `#continue-hermes` | Request handback. After Stop explicitly return control in chat and recheck the pane. |

Prefer chat. At an idle interactive Bash prompt with comments enabled, a standalone marker can also be entered as a comment. Never type over another writer or into an application. Hermes checks markers on reads, not continuously. The helper serializes cooperating writers but does not control other clients, listen to chat or interpret shell comments. A marker can block further input even after handback: the guard rejects `-hermes` anywhere on the screen or in its bounded history. Prefer chat controls. Auto submission requires a separate checked step. Use Manual Enter if you need to intervene before submission. After lost context explicitly confirm the mode and hand back control.

**Finished?** Detaching with Ctrl+B then D leaves the shell running. Check every session of the completed task. For sessions not explicitly retained, exit nested logins first and verify closure. A retained session is never reported as closed. If private tracking is unavailable, the decision remains pending. Ask for a final list of other tasks, their open sessions and who will close them. After a crash, reconcile the register with live tmux metadata at the next launch.
