# Team Shell: who types and who presses Enter?

**v0.5.0** · [A4 quick reference in English](TEAM_SHELL_EN.pdf) · [A4 auf Deutsch](TEAM_SHELL_DE.pdf)

Share one dedicated tmux pane with Hermes. Choose **Debug** for an investigation, **Teaching** to learn each step, **Observe** to keep the keyboard, or **Manual Enter** to review every line before you run it.

**Need to take over?** Send `#stop-hermes` in chat and wait for acknowledgment before typing. Hermes checks for Stop between actions, not in real time. Stop leaves partial input in place and does not interrupt a running command.

## Start a session

Install the complete [Team Shell package](../post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md) using the [catalog instructions](../post-setup/skills/README.md#install-a-catalog-skill). You need tmux and authorized access. Use a private socket, a clean shell with history disabled and a non-sensitive account. Handle logins privately. Never paste credentials into chat.

In a fresh chat, ask for **Team Shell** or use `/tbo-tmux-team-shell` where supported. Add a concrete request to skip questions you've already answered.

1. **Mode.** Pick **Debug** (recommended), **Teaching**, **Observe** or **Manual Enter** from the compact interactive selector. Hermes checks existing records first, including detached and retained sessions. Only missing or unresolved entries interrupt setup. A missing register does not mean all sessions are closed.
2. **Goal.** Describe the question and where to stop: “Find which filesystem holds `/var`; don't change anything.”
3. **Meeting point.** Choose **Webapp** (Terminal beside chat) or `user@host`. External attachment to the agent pod is available on request. The meeting point is not proof of the destination or permission to connect.
4. **Review one short summary.** Check mode, goal, meeting point and who will log out (normally you). Choose **Start** to approve setup, not changes. After reservation, follow the [session setup instructions](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md) to join the dedicated pane. Only one person or agent may type at a time.

**Observe exception:** for chat-only advice, skip reservation, connection and handoff. Share a sanitized excerpt or agree on an existing passive view. Hermes does not open a shell or probe a host. Active inventory checks wait until you leave Observe.

### Connect privately, then hand over

Before upgrading or rolling back, close dedicated sessions with the current guard and verify the inventory. Do not replace the helper under an active writer or delete the register. A previous version cannot read an active 0.5.0 SSH pin.

You make the connection and handle host-key decisions, authentication and any account change yourself. During this private step Hermes neither reads the pane nor types, logs in, runs diagnostics or uses Ansible. Never share credentials, login transcripts or screenshots of authentication. Return to a clean screen without sensitive output. Use the chat menu:

| Choice | What it means |
| --- | --- |
| **Logged in** | Your private login is complete. Confirm the remote identity before handing over. |
| **Stay local** | Remain in the local Bash shell. Confirm its identity instead. |
| **Cancel** | End setup without handing over. Account for any open session; cancellation is not logout. |

Confirm the **authorized hostname or FQDN, OS and effective user** independently, not from a prompt guessed by Hermes. Confirm you are watching the intended pane at a **known, clean Bash prompt with an empty input line** and explicitly hand over the keyboard. For example: “I confirm `lab.example.org`, Debian, effective user `learner`. I'm watching the dedicated pane. Clean Bash, empty line. You have the keyboard for Teaching.”

### When can Hermes press Enter?

In **Debug** and **Teaching**, the [guard](../post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md) pins the attended pane, client and foreground process after handoff. Hermes runs authorized reads automatically in local Bash or through [your existing interactive SSH session](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md#remote-execution) with a verified `/usr/bin/ssh` client. The local client cannot prove remote identity. The first visible reads cross-check hostname, OS and effective user against your confirmation before task diagnostics. A mismatch stops the session.

Typing defaults to **30 ms per character**. After typing, Hermes waits **at least 2 seconds**, then rechecks the exact line, prompt, attachment and pinned context before submitting in a separate step. A changed context, unexpected prompt, loss of attendance or failed check means **no more keys**, not a switch to Manual Enter. Resolve the discrepancy together and explicitly hand back control before resuming.

All task commands and results stay in the agreed visible pane. No hidden diagnostics. Any write, including preparation, needs separate approval **before Hermes types it**, even if you will press Enter.

The GIFs illustrate the chat and terminal side by side using local lab output. They are not recordings of a live operator or a production system. Each mode includes a practice exercise. The [Persona Manager lab](#teaching-lab-inspect-a-snapshot-in-persona-manager) shows how Teaching works in a full-screen menu.

## 1. Debug: follow the evidence

![Hermes checks the failing URL and finds that /Guide.pdf returns 404 but /guide.pdf returns 200.](images/team-shell.gif)

**In the GIF:** the filename differs by one capital letter. Hermes tests the explanation without changing the web root. **Try it yourself: check filesystem space.**

1. Choose `#mode-hermes debug` (the default). Ask: “Is `/var` short of space or inodes? Read only.”
2. Watch Hermes announce and run visible checks such as `df -h /var` and `df -i /var`. Hermes continues through relevant reads without asking you to approve each one.
3. Compare `Use%` (space) with `IUse%` (inodes). Free space alone doesn't rule out a shortage of inodes. If neither is near capacity, the checks haven't explained a write failure.
4. Hermes stops when the question is answered or a decision is needed. Review the evidence before widening the search. No files are removed.

## 2. Teaching: read an RPM installation history

![Hermes demonstrates dpkg -S and dpkg -L while explaining the two queries in chat.](images/team-shell-teaching.gif)

**In the GIF:** on Debian, `dpkg -S` looks up the owner of a path; `dpkg -L` lists a package’s files. **Try it yourself: explore installation times on an RPM system.**

1. Choose `#mode-hermes teaching` on an RPM-based lab system. Ask in chat: “How can I see recently installed packages?”
2. Before typing, Hermes explains `rpm -qa --last | head`: query all installed packages, sort by installation time with the newest first, then show the first ten lines.
3. Watch the command run in the pane. Afterwards Hermes explains the package identifiers and timestamps in the actual output, or why the query failed.
4. Ask in chat: “Does that prove the update caused the fault?” Hermes answers in chat: timing alone doesn't establish cause. Questions and answers never go into the shell. Every further command gets its own explanation before and after it runs.

## Teaching lab: inspect a snapshot in Persona Manager

![Hermes opens Actions for a lab snapshot, checks V Details against Inspect, reads the summary and returns to the list.](images/team-shell-persona.gif)

**Follow the selection:** Down moves from `alpha` to `beta`; Up returns to `alpha`. Space opens Actions. After Enter, the summary for `alpha` shows **0 skills, 0 components and 3 missing files**. Those counts describe this synthetic snapshot, not the live system. Escape returns to the list; `q` returns to Bash.

**Which label should I look for?** The GIF shows the responsive preview, not a change to the manager shipped in this checkout. Both layouts lead to the same read-only summary.

| Screen | Classic | Responsive preview |
| --- | --- | --- |
| List | `Persona Manager` | `TBO PERSONA MANAGER` with a selected filename |
| Actions after Space | `> [V] Inspect` | `> V Details` on the left, `Inspect:` on the right, `Enter Select` below |
| After Enter | `Persona \| Read-only export evidence` | The same caption below `TBO PERSONA MANAGER / INSPECT` |

`V` is part of the label. Hermes presses **Enter** on the verified selection, not the letter V. Narrow windows may show the classic submenu. If the selection or hints are clipped, stop and arrange a wider pane before a fresh handoff.

**Goal:** “Show me how many skills the lab snapshot reports and whether it lists missing components. Don't open private content or change anything.” Use a trusted installer checkout and an existing, non-sensitive test snapshot. [Persona Manager](CMD_MAINTENANCE.md#persona-manager) handles unencrypted files. Even names and notes can be sensitive. If you cannot share the entire list and summary safely, don't start this exercise.

1. After handoff and identity checks, Hermes explains and runs `./maintenance.sh persona manage` from the installer directory. Check for **Persona Manager** in the alternate screen, a valid lab row marked `>` and the `Enter Inspect` and `Space Actions` hints. If the list is empty, the selection is invalid or you see a text prompt instead, stop. Don't create a snapshot for the exercise.
2. If necessary, Hermes moves **Up** or **Down** to the agreed snapshot. Check the store, namespace and filename. **Space** opens the actions for that row. Match the highlighted entry to the table above. Never select by counting keystrokes.
3. **Enter** on **Inspect** or verified **V Details** opens **Persona | Read-only export evidence**. Read `Skills` and `Components: … | Missing: …` together. These describe the export, not the current agent. A valid checksum doesn't prove trust. Don't open memory, files or other private views.
4. **Escape** where the footer says `Esc back` returns from the inspection to the list. In Actions, **Enter** on a verified **Back** also returns to the list. Only at the **Persona Manager** root does Hermes send **q** to quit. Verify the original empty Bash prompt before any further shell input.

Only Debug and Teaching may navigate this known alternate screen. Hermes checks the screen and selection, waits at least **2 seconds** and checks again before **each single key**, then verifies the result. Enter is only for Inspect (including a valid list row labeled `Enter Inspect`) or Back. No Tab, shortcut guesses, queued keys, export, import, copy or delete. A changed or unknown view, secret, confirmation or unexpected return to the shell means stop, not even a blind Escape. In Observe and Manual Enter, you handle all navigation.

## 3. Observe: run your own checks

![The operator counts fruit names with sort and uniq while Hermes advises in chat.](images/team-shell-observe.gif)

**In the GIF:** only the operator types. Sorting first brings equal names together for `uniq`. **Try it yourself: identify a mount point.**

1. Choose `#mode-hermes observe`. Ask: “Help me compare my current directory with the mount that contains it.” You keep the keyboard. Hermes never types, sends keys or runs probes.
2. Ask for suggestions in chat. Hermes suggests one command at a time in its own fenced block. Review and run only what you choose. Start with:

   ```sh
   pwd
   ```

   Once you know the directory, ask how to find its filesystem:

   ```sh
   df -h .
   ```

3. Ask Hermes to compare the path with the `Mounted on` column using only visible output or sanitized results you share. If the evidence is missing, Hermes asks rather than checking independently.
4. Optionally ask for documentation in chat, such as a short runbook with the commands and what you learned.

## 4. Manual Enter: review a command before running it

![The operator presses Enter separately for each archive check and reads a note without restoring files.](images/team-shell-backup.gif)

**In the GIF:** each prepared line gets its own feedback menu. **Try it yourself: check an archive’s size.**

1. Choose `#mode-hermes manual`. Ask: “Show the size of `backup.tar.gz` in this lab directory.” Hermes types `ls -lh -- backup.tar.gz` and stops. It sends no Enter, confirmation, editing or other action keys.
2. After **every fully typed command**, Hermes always offers this menu in chat:
   - **Enter pressed** — check the complete line, press Enter in the terminal yourself, then choose this option in chat. The chat reply does not run the command.
   - **Correction** — leave the command unsubmitted and describe the correction in free text, for example “The file is `backup.tar`, not `backup.tar.gz`.”
3. If you edited the filename and **already ran the command**, choose **Enter pressed**. Hermes checks the edited line and result, not the original proposal. Do not clear or repeat it. For an unsubmitted correction, edit the line yourself or clear it and request a replacement at an empty prompt. The same menu appears again. If typing stopped midway, resolve the partial line first; don't submit it blindly.
4. Hermes verifies which command actually ran and checks its output before continuing. A chat selection or a fresh prompt alone is not proof. A file listing shows size, not whether the archive can be restored.

## Chat controls

| Send in chat | Result |
| --- | --- |
| `#help-hermes` · `#status-hermes` | Show the [quick manual](../post-setup/skills/optional/tbo-tmux-team-shell/references/manual.md) or check sessions, ownership, mode and speed. Neither grants control. |
| `#setup-hermes` · `#mode-hermes` | Open setup or just the mode selector. `#mode-hermes reset` selects Debug. |
| `#speed-hermes 100` · `#speed-hermes reset` | Set milliseconds per character (1–1000) or restore 30 ms. Speed does not change the Enter policy. |
| `#explain-hermes` | Pause for an explanation. |
| `#stop-hermes` | Stop further input on detection. Wait for acknowledgment. |
| `#continue-hermes` | After Stop, explicitly hand back control in chat and request resume. Stop invalidates the SSH handoff. Hermes pins the clean prompt again and verifies the target. Reconnecting alone does not resume input. |

## Recover an interrupted handoff

If setup or typing was interrupted, an outstanding keyboard claim is not permission to resume. Use `#status-hermes` and reconcile the named task, session, pane and last attempted input with Hermes. Confirm who has the keyboard, whether anything ran and whether a partial line or job remains. Never submit, replay or clear uncertain input blindly. Hermes guides you through resolving the claim; it is **never released automatically**. If ownership or execution is unclear, leave it pending. To resume, confirm the mode and identity again, re-establish attendance and explicitly hand back the clean prompt.

## Finish and verify logout

Check for running jobs and nested logins. The agreed closer exits nested logins first, then the dedicated task shell. Hermes verifies closure against the tmux server and reports remaining sessions and owners. In Observe, any checks requiring active access stay pending. `Ctrl+B` then `D` only detaches. A lost connection leaves closure unverified.

To keep a session, explicitly say “Keep this session open.” It stays tracked under your responsibility and is rechecked at the next launch. If you want Hermes to log out instead, review the target, impact and recovery options and approve that action separately.