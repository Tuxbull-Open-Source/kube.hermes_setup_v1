# Team Shell: work with Hermes in one terminal

**v0.7.1** · [A4 quick reference in English](TEAM_SHELL_EN.pdf) · [A4 auf Deutsch](TEAM_SHELL_DE.pdf)

You and Hermes share one terminal beside the chat. You open it and log in to the target. Then you choose who types:

| Mode | Who types | Use it to |
| --- | --- | --- |
| **Debug** (default) | Hermes | find a fault. Hermes investigates, explains what it finds and proposes a repair. |
| **Teaching** | Hermes | learn. Hermes works towards your goal and explains every command before and after it runs. |
| **Observe** | You | do it yourself. Hermes reads along, points out errors, answers questions and writes documentation. It never types. |

> **Stop at any time:** send `#stop-hermes` in chat and wait for the acknowledgment before you type.
> **Emergency brake:** click into the terminal, press `Ctrl+B`, then `D`. The guard sends nothing without your attached terminal.

**On this page:** [Set up once](#set-up-once) · [Start a session](#start-a-session) · [Debug](#debug) · [Teaching](#teaching) · [Observe](#observe) · [What needs your yes](#what-needs-your-yes) · [Chat controls](#chat-controls) · [Finish](#finish) · [Troubleshooting](#troubleshooting) · [Limits](#limits) · [Upgrade or roll back](#upgrade-or-roll-back)

## Set up once

1. **Install the skill.** Install the complete [Team Shell package](../post-setup/skills/optional/tbo-tmux-team-shell/SKILL.md) using the [catalog instructions](../post-setup/skills/README.md#install-a-catalog-skill). The Hermes host needs tmux.
2. **Set the [input lock](../post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md#input-lock).** Two Hermes deny rules stop a model from typing around the guard. The skill package cannot set them itself. If they are missing, Hermes reminds you at the start of a session but continues to work.
3. **Test the lock.** The reminder only checks the configuration text. Ask Hermes in chat to run this harmless line once with its terminal tool and once as a `print` with its code tool. Both must be reported as blocked by your deny rule:

   ```sh
   echo "team-shell/probe.sock send-keys"
   ```

**On the target** you need an ordinary account with Bash and a prompt that ends in `$`. Hermes refuses a root prompt in every mode. Where a task needs more rights, use `sudo`.

## Start a session

Every mode starts the same way.

**1. Say what you want.** Open a new chat and name mode, host and task in one message:

```text
/tbo-tmux-team-shell Debug: nginx does not start on web1, find the cause
```

Without shortcuts, ask for **Team Shell** in chat. Hermes asks only for what is missing.

**2. Run the command Hermes sends.** Paste it into the **webapp terminal** beside the chat, before any login. Wait for the green bar with the session name.

**3. Log in, in the same window:**

```sh
ssh USER@web1
```

Make the login yourself. Hermes neither reads nor types until you hand over. Never put passwords in the chat. Skip this step only if the Hermes host itself is the target.

**4. Type `clear`, then write `ready` in chat.** The prompt must be empty and nothing sensitive visible.

- In **Debug** and **Teaching** you hand over the keyboard. Hermes first runs `hostname && id -un && uname -s` and compares the result with the agreed target.
- In **Observe** you keep the keyboard. Hermes may read from this point on. It suggests the same line for you to run.

Said ready too early? Log in in the same window, type `clear` and write `ready` again. You do not need a new session.

The shared session always runs beside the chat, never on the target. A login you started in another window cannot be handed over.

## Debug

Hermes types visible checks, explains what it finds and continues until the cause is clear or you have to decide something. You do not need to write “next”.

**Example:** “Debug: is `/var` on web1 short of space? Read only.”

1. Hermes runs `df -h /var` and `df -i /var`: the first shows space, the second inodes. A file system can have free space and still be out of inodes.
2. It explains both results. If neither is near its limit, it says that this does not explain the fault.
3. If a repair is needed, Hermes shows cause, effect and way back, then asks for the exact line with **Yes** and **No**.
4. After the repair it repeats what failed before. A running service alone does not count as fixed.

## Teaching

Hermes types as in Debug, but explains the purpose and the parts of each command first and the actual output afterwards. Ask questions in chat at any time.

**Example:** “Teaching: show me on web1 which packages were installed recently.” On an RPM system:

1. Hermes explains `rpm -qa --last | head`: list all packages, newest first, and show the first ten lines.
2. It runs the command and explains the names and times you see.
3. You ask: “Does that prove the update caused the fault?” Hermes answers in chat: the time alone does not prove a cause.

At the end you get a summary of what you looked at.

## Observe

You type and press Enter. Hermes reads along and answers in chat. The guard refuses any input from Hermes in this mode.

**Example:** “Observe: Dovecot does not start on mail1. I type, you read along.”

1. You run `systemctl status dovecot` and write nothing in chat.
2. When the command has finished, Hermes reads the new output. If it shows an error, Hermes names it and suggests the next command. If everything looks normal, it stays silent.
3. You run what you consider right. You never need to paste output.
4. Ask whenever you like: “Do you see where the error is?”
5. At the end: “Write a short documentation.” You get goal, important commands, findings and result in chat. Hermes saves a file only if you approve it.

Good to know:

- **Hermes sees finished commands, not what you are typing.** If you are unsure about a line, ask before you press Enter.
- **Full-screen programs** such as `vim` are not followed. Hermes continues when you are back at the prompt.
- **Output you clear at once** can be lost before Hermes has read it.
- **Keep the window size.** After a resize reading pauses. Leave an empty prompt and write `ready`.
- **Another private login?** Send `#stop-hermes` first and hand over again afterwards.
- **Every finished command starts a model request.** Consider this with paid models.

To let Hermes type, name Debug or Teaching, leave an empty prompt and write `ready`.

## What needs your yes

In Debug and Teaching the [guard](../post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md) decides which lines run without a question:

| Line | What happens |
| --- | --- |
| Known reads such as `systemctl status`, `journalctl`, `df`, `grep`, also with `sudo` | Hermes runs them. |
| Changes, restarts, `sudo` as another user or into a shell | Hermes asks. |
| Tools the guard does not know, even if they only read, for example `doveconf -n` | Hermes asks. |
| Content of known secret files such as `/etc/shadow`, private keys or `.env` | Hermes asks. |

You see the exact line and choose **Yes** or **No**, or answer in your own words. Each yes counts once and for this line only. Hermes may then open its own approval window, which expires after about five minutes.

If `sudo` asks for a password, type it in the terminal, never in chat.

**Pace.** Hermes types 30 ms per character and waits at least 2 seconds before Enter, so that you can stop it. Change both with `#speed-hermes` and `#wait-hermes`.

## Chat controls

Send these in chat. Typed in the shared terminal, any of them acts as Stop.

| Send in chat | Result |
| --- | --- |
| `#stop-hermes` · `#stop-hermes all` | Stop this session or all of them. Unfinished input stays, a running command continues. |
| `#continue-hermes` | Hand over again after Stop. Hermes checks prompt and target anew. |
| `#mode-hermes` · `#mode-hermes observe` | Choose or change the mode. During a session a change to or from Observe needs an empty prompt and `ready`. `reset` selects Debug. |
| `#speed-hermes 100` · `#speed-hermes reset` | Milliseconds per character, 1–1000, or back to 30. |
| `#wait-hermes 3` · `#wait-hermes reset` | Seconds before Enter, 1–30, or back to 2. |
| `#status-hermes` | Show sessions, mode, pace and who has the keyboard. |
| `#explain-hermes` | Pause and explain. |
| `#setup-hermes` · `#help-hermes` | Open the setup or the [quick manual](../post-setup/skills/optional/tbo-tmux-team-shell/references/manual.md). |

## Finish

1. Check that no job is still running.
2. Type `exit` to leave the target, then `exit` again to close the shared session.
3. Tell Hermes that you are done. It checks that the session is closed and reports what is still open.

`Ctrl+B`, then `D` only detaches: the session and your login stay open. To keep a session on purpose, say “Keep this session open”. Hermes lists it again at the next start.

Records of ended sessions are cleared automatically when you start the next one, also after a restart of the gateway pod.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| `tmux: No such file` or an error about the socket | You ran the command on the target. Run it in the webapp terminal, before the login. |
| Hermes reports a root prompt | Log in as an ordinary user, type `clear` and write `ready`. |
| Hermes sees only the local shell | Log in to the target in the same window, type `clear` and write `ready`. |
| Hermes names a terminal that is still open | Type `exit` there. If the window is gone, run the `attach` command Hermes shows. |
| Observe pauses after a resize | Leave an empty prompt and write `ready`. |
| Observe stays silent although you see an error | Write “look” in chat. Hermes then reads the terminal. |
| A line is too long for the window | Hermes uses a shorter one. A wider window before `ready` helps. |
| Typing was interrupted | Check with `#status-hermes` whether something ran and who has the keyboard. Clear the unfinished line yourself, then use `#continue-hermes`. Hermes never repeats or clears it on its own. |
| The gateway pod was replaced | The local terminal is gone. Check on the target whether your login or a job is still active, then start a new session. |

## Limits

- **The guard is a safety rail, not a sandbox.** It catches slips. It cannot isolate Hermes from its own account or verify who wrote a yes in chat.
- **Stop is not immediate.** Hermes checks between two actions. Use the emergency brake if it matters.
- **With `sudo` Hermes can read any file.** The list of secret files is not complete. Obvious values such as `password=…` are masked in what Hermes reads, but a secret in an ordinary configuration file can be visible.
- **Output reaches the model.** Do not display anything in the shared terminal that the model must not see.
- **One typist at a time.** Do not type while Hermes has the keyboard.
- **Only direct SSH** from the shared window to the target. No nested hops and no tmux on the target.
- **One gateway pod.** Automatic cleanup relies on a single running pod, as the installer deploys it.

## Upgrade or roll back

Close all Team Shell sessions first and check with `#status-hermes`. Do not replace the skill during a session and do not delete its register.

- **Upgrade:** version 0.7.1 reads older registers. Manual Enter no longer exists; use Observe to press Enter yourself.
- **Roll back:** older versions cannot read a session that was used in Observe with 0.7.1. Versions before 0.6.3 cannot read entries used by newer ones. Clear ended sessions before you switch.
