# Team Shell: who types and who presses Enter?

**v0.4.0** · [A4 quick reference in English](TEAM_SHELL_EN.pdf) · [A4 auf Deutsch](TEAM_SHELL_DE.pdf)

Share one dedicated tmux pane with Hermes. Choose **Debug** for an investigation, **Teaching** to learn each step, **Observe** to keep the keyboard, or **Manual Enter** to review every line before you run it.

**Need to take over?** Send `#stop-hermes` in chat and wait for acknowledgment before typing. Hermes checks for Stop between actions, not in real time. Stop leaves partial input in place and does not interrupt a running command.

## Start a session

Install the complete [Team Shell package](../post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md) using the [catalog instructions](../post-setup/skills/README.md#install-a-catalog-skill). You need tmux and authorized access. Use a private socket, a clean shell with history disabled and a non-sensitive account. Handle logins privately. Never paste credentials into chat.

In a fresh chat, ask for **Team Shell** or use `/tbo-tmux-team-shell` where supported. Add a concrete request to skip questions you've already answered.

1. **Check existing sessions first.** Hermes checks the inventory, including detached and retained sessions. Only unresolved entries need your input. Identify missing sessions, continue a named task, request retention or arrange logout. A missing register is not proof that nothing is running.
2. **Choose a mode**, then **describe the goal**. Give a stopping point, such as “Find which filesystem holds `/var`; don't change anything.”
3. **Choose Webapp or `user@host`.** Use Terminal beside chat in the Webapp (default), or identify the authorized account and host. External attachment to the agent pod is available on request.
4. **Approve setup once.** Confirm the task, destination, mode, tracking and who will log out (normally you). After approval and reservation, follow the [session setup instructions](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md) to join. Check the attached pane, account and prompt before allowing input. Only one writer may use the selected pane at a time.

**First launch:** “Is there any unfinished Team Shell work?” may come before the mode question if the register is missing. Once the inventory is verified clear, that question disappears.

**Observe exception:** for chat-only advice, skip reservation, connection and handoff. Share a sanitized excerpt or agree on an existing passive view. Hermes does not open a shell or probe a host. Active inventory checks wait until you leave Observe.

**All diagnostics stay visible.** Hermes never runs hidden checks elsewhere to investigate your task. Setup does not authorize changes. Any write needs separate approval **before Hermes types it**, even if you will press Enter.

### When can Hermes press Enter?

In Debug and Teaching, automatic Enter requires a [verified local Bash prompt](../post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md). For remote work, start [visible SSH checks](../post-setup/skills/optional/tbo-tmux-team-shell/references/session-setup.md#remote-execution) there, one noninteractive command per connection. The full command with safety options and prompt must fit on one line with room to spare. Widen the pane before typing if needed; don't drop safety options. Automatic Enter is **not** available inside an interactive SSH login. If the prompt cannot be verified, Hermes pauses. You can return to local Bash, choose Manual Enter explicitly where safe, or use Observe. Hermes never switches modes silently.

Typing defaults to **30 ms per character**. After the last character, Hermes waits **at least 2 seconds** and rechecks the line and context before automatic Enter. Choose Manual Enter if you need a guaranteed review step.

The GIFs illustrate the chat and terminal side by side using local lab output. They are not recordings of a live operator or a production system. Each exercise below gives you a second case to try.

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
| `#help-hermes` · `#status-hermes` | Show the [quick manual](../post-setup/skills/optional/tbo-tmux-team-shell/references/manual.md) or check sessions, ownership, mode and speed. Neither grants control. |
| `#setup-hermes` · `#mode-hermes` | Open setup or just the mode selector. `#mode-hermes reset` selects Debug. |
| `#speed-hermes 100` · `#speed-hermes reset` | Set milliseconds per character (1–1000) or restore 30 ms. Speed does not change the Enter policy. |
| `#explain-hermes` | Pause for an explanation. |
| `#stop-hermes` | Stop further input on detection. Wait for acknowledgment. |
| `#continue-hermes` | After Stop, explicitly hand back control in chat and request resume. Hermes rechecks the target, mode and prompt. Reconnecting alone does not resume input. |

## Finish and verify logout

Check for running jobs and nested logins. The agreed closer exits nested logins first, then the dedicated task shell. Hermes verifies closure against the tmux server and reports remaining sessions and owners. In Observe, any checks requiring active access stay pending. `Ctrl+B` then `D` only detaches. A lost connection leaves closure unverified.

To keep a session, explicitly say “Keep this session open.” It stays tracked under your responsibility and is rechecked at the next launch. If you want Hermes to log out instead, review the target, impact and recovery options and approve that action separately.
