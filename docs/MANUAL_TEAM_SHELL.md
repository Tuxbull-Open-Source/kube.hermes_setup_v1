# Team Shell: who types and who presses Enter?

**v0.6.6** · [A4 quick reference in English](TEAM_SHELL_EN.pdf) · [A4 auf Deutsch](TEAM_SHELL_DE.pdf)

Share one dedicated tmux pane with Hermes. Choose **Debug** for an investigation, **Teaching** to learn each step, **Observe** to keep the keyboard, or **Manual Enter** to review every line before you run it.

**Need to take over?** Send `#stop-hermes` in chat and wait for acknowledgment before typing. Hermes checks for Stop between actions, not in real time. Stop leaves partial input in place and does not interrupt a running command. **Emergency brake:** click into the terminal, then press `Ctrl+B`, then `D` to detach. Without focus the app may handle `Ctrl+B` itself. The guard sends nothing without your attached terminal.

## Start a session

Install the complete [Team Shell package](../post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md) using the [catalog instructions](../post-setup/skills/README.md#install-a-catalog-skill). You need tmux and authorized access. Use a private socket, a clean shell with history disabled and a non-sensitive account. Handle logins privately. Never paste credentials into chat.

**After installing, set the [input lock](../post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md#input-lock) once.** These two Hermes settings stop a model from typing around the guard. The skill package cannot set them itself; Hermes tells you at the start of a session if they are missing. That check reads the configuration only. To test the effect, ask Hermes in chat to run this harmless line once with its terminal tool and once as a `print` with its code tool. Both must be reported as blocked by your deny rule:

```sh
echo "team-shell/probe.sock send-keys"
```

In a fresh chat, ask for **Team Shell** or use `/tbo-tmux-team-shell` where supported. Add a concrete request to skip questions you've already answered.

1. **What are we doing?** Pick **Debug** (recommended), **Teaching**, **Observe** or **Manual Enter**.
2. **What is to be done?** Name the host, the question and where to stop: “Find which filesystem holds `/var` on lab1; don't change anything.” Hermes asks back if this is unclear.
3. **Run the command Hermes sends, log in, say ready.** Paste the command into the webapp terminal, before any login, and wait for the green bar with the session name. **Log in only inside this terminal:** the shared session always runs beside the chat, never on the target, and a login started elsewhere cannot be handed over. For a remote target run `ssh USER@HOST` right there. If you say ready too early, just log in in the same window and say ready again. Type `clear`, then write **ready** in chat. That hands Hermes the keyboard for the chosen mode.

Hermes asks the first two together and skips what you have already said. Answering them agrees to private tracking of this session, not to changes. Hermes cleans up by itself: records without a running tmux process are cleared, also after a pod restart. Only a terminal that is still open and not handed over interrupts the start, and Hermes names it. You normally close the session. Only one person or agent may type at a time.

**Observe exception:** for chat-only advice, skip reservation, connection and handoff. Share a sanitized excerpt or agree on an existing passive view. Hermes does not open a shell or probe a host. Active inventory checks wait until you leave Observe.

### Connect privately, then hand over

Before upgrading or rolling back, close dedicated sessions with the current guard and verify the inventory. Do not replace the helper under an active writer or delete the register. Version 0.6.6 reads older registers. Versions before 0.6.3 cannot read entries that it has used.

Remote driving needs a direct SSH connection to an ordinary Bash account whose prompt ends in `$`. Root prompts are refused.

You make the connection and handle host-key decisions, authentication and any account change yourself. During this private step Hermes neither reads the pane nor types, logs in, runs diagnostics or uses Ansible. Never share credentials, login transcripts or screenshots of authentication.

Before you write **ready**, check that you are watching the intended pane, that no sensitive output is visible and that the Bash prompt is empty. You do not need to report host, user or system: Hermes checks them with one visible command and compares them with the target you named. “Logged in” alone or a conditional answer is not a handoff. After Stop, hand back explicitly.

### When can Hermes press Enter?

In **Debug** and **Teaching**, the [guard](../post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md) pins the attended pane, client and foreground process after handoff. Hermes runs authorized reads automatically in local Bash or through [your existing interactive SSH session](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md#remote-execution) with a verified `/usr/bin/ssh` client. The local client cannot prove remote identity. The first visible command compares hostname, user and OS with the agreed target before task diagnostics. A mismatch stops the session.

Typing defaults to **30 ms per character**. After typing, Hermes waits **at least 2 seconds** before Enter. Change both for the session with `#speed-hermes` and `#wait-hermes`. The guard enforces them; the model's own response time comes on top. Before Enter it rechecks the exact line, prompt, attachment and pinned context before submitting in a separate step. A changed context, unexpected prompt, loss of attendance or failed check means **no more keys**, not a switch to Manual Enter. Resolve the discrepancy together and explicitly hand back control before resuming.

All task commands and results stay in the agreed visible pane. No hidden diagnostics. Any write, including preparation, needs separate approval **before Hermes types it**, even if you will press Enter.

**Reads run without a question.** In Debug and Teaching the guard submits diagnostics it recognizes without asking, also with `sudo`, for example `sudo journalctl`. If `sudo` asks for a password, type it in the terminal, never in chat.

**Everything else needs your yes.** For anything else, such as a restart, an unfamiliar tool or a known secret file like `/etc/shadow`, Hermes shows you the exact line and asks first, with **Yes** and **No** to click or free text. Each yes counts for one line, once. Hermes may then open its own approval window, which expires after about five minutes. Recognition catches slips; it is not a sandbox. With `sudo` Hermes can read any file, and the list of secret files is not complete.

The GIFs illustrate the chat and terminal side by side using local lab output. They are not recordings of a live operator or a production system. Each mode includes a practice exercise.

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
| `#help-hermes` · `#status-hermes` | Show the [quick manual](../post-setup/skills/optional/tbo-tmux-team-shell/references/manual.md) or check sessions, ownership, mode, speed and wait. Neither grants control. |
| `#setup-hermes` · `#mode-hermes` | Open setup or just the mode selector. `#mode-hermes reset` selects Debug. |
| `#speed-hermes 100` · `#speed-hermes reset` | Set milliseconds per character (1–1000) or restore 30 ms. Speed does not change the Enter policy. |
| `#wait-hermes 3` · `#wait-hermes reset` | Set the seconds between the last character and automatic Enter (1–30) or restore 2. The setting lasts for the session, also after Stop. |
| `#explain-hermes` | Pause for an explanation. |
| `#stop-hermes` · `#stop-hermes all` | Stop further input in this session or in every tracked session. Wait for acknowledgment. |
| `#continue-hermes` | After Stop, explicitly hand back control in chat and request resume. Stop invalidates the SSH handoff. Hermes pins the clean prompt again and verifies the target. Reconnecting alone does not resume input. |

Send controls in chat. Any marker typed in the shared shell blocks further input until you explicitly hand back.

## Recover an interrupted handoff

If setup or typing was interrupted, an outstanding keyboard claim is not permission to resume. Use `#status-hermes` and reconcile the named task, session, pane and last attempted input with Hermes. Confirm who has the keyboard, whether anything ran and whether a partial line or job remains. Never submit, replay or clear uncertain input blindly. Hermes guides you through resolving the claim; it is **never released automatically**. If ownership or execution is unclear, leave it pending. To resume, confirm the mode and identity again, re-establish attendance and explicitly hand back the clean prompt.

### After a gateway restart

A replaced pod ends its local terminals but leaves the session records. The next reservation takes over the register and clears them, without a question. This relies on only one gateway pod running at a time, as the installer deploys it. Check remote logins separately.

## Finish and verify logout

Check for running jobs and nested logins. The agreed closer exits nested logins first, then the dedicated task shell. Hermes verifies closure against the tmux server and reports remaining sessions and owners. In Observe, any checks requiring active access stay pending. `Ctrl+B` then `D` only detaches. A lost connection leaves closure unverified.

To keep a session, explicitly say “Keep this session open.” It stays tracked under your responsibility and is rechecked at the next launch. If you want Hermes to log out instead, review the target, impact and recovery options and approve that action separately.