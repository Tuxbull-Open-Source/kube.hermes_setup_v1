# Team Shell — quick manual

On any help request show this compact reference in the user's language, including all entry routes and controls. Mark placeholders when no session exists. Do not create a session to show help.

**Start:** `/tbo-tmux-team-shell` opens the wizard where skill shortcuts are supported. Add your objective to start directly, or ask for Team Shell in chat. Choose the mode, then the target and meeting point. Every session has a task and someone who closes it.

| Entry | How to join |
| --- | --- |
| Webapp (default) | Open Terminal beside chat and create or attach the [agreed dedicated session](helper.md#creating-a-session). |
| Pod (on request) | From the management host use the verified `kubectl exec` command for the agent pod. |
| Target | First run the join command Hermes sends. Then log in privately by direct SSH inside that terminal (green bar with the session name), as an ordinary user with a `$` prompt. Hermes never connects for you. |

**Type these in chat.** In the shared shell any marker acts as Stop until you explicitly hand back.

```text
#help-hermes             Show this manual
#status-hermes           List registered sessions, ownership, state, mode, speed and wait
#setup-hermes            Open the wizard
#mode-hermes             Choose mode interactively
#mode-hermes teaching    Explain before and after each visible read; continue
#mode-hermes debug       Continue visible reads to the goal or decision (default)
#mode-hermes observe     Chat advice only; no input or probes
#mode-hermes manual      You submit or request correction after each line
#mode-hermes reset       Return to debug mode
#speed-hermes            Choose typing speed interactively
#speed-hermes 30         Set delay (1–1000 ms per character)
#speed-hermes reset      Restore 30 ms
#wait-hermes             Choose the time before Enter interactively
#wait-hermes 3           Set seconds before automatic Enter (1–30)
#wait-hermes reset       Restore 2 seconds
#stop-hermes             Hands off as soon as detected
#stop-hermes all         The same for every tracked session
#continue-hermes         Request handback; confirm in chat after a stop
#explain-hermes          Pause and explain
#observe-hermes          Alias for observe
#manual-hermes           Alias for manual
```

**Emergency brake:** click into the terminal, then press `Ctrl+B`, then `D` to detach. Outside the terminal the app may use `Ctrl+B` itself, for example for the sidebar. The guard sends nothing without your attached terminal. Typing any character into the line also stops it, but leaves that character there. Detaching is not logging out.

**Remote work:** Hermes neither looks nor types during login. Type `clear`, leave an empty Bash prompt and write **ready** in chat. That hands over the keyboard. Hermes then verifies host, user and OS with one visible command.

**Debug and Teaching:** Hermes submits recognized read-only commands itself and asks first for anything else, showing the exact line.

**Manual Enter:** after every line choose **Enter pressed** once you have submitted it, or **Correction** and describe the change.

**Interrupted input:** you handle unfinished lines. Releasing an old claim leaves Stop on; hand back explicitly to resume.

**Closeout:** each dedicated shell is verified as closed on its tmux server. Sessions you keep stay tracked. A disconnected host remains unverified.

**Scrollback:** `Ctrl+B`, then `[`; leave with `Q`. In a running application `Q` may quit it.

**Safety:** Automatic Enter waits at least two seconds unless you set another time with `#wait-hermes`. Stop wins, without a timing guarantee. Writes need specific approval; a root prompt is not approval.

## Print handoff

The authoritative reference is `docs/MANUAL_TEAM_SHELL.md`, with a one-page A4 excerpt in German (`docs/TEAM_SHELL_DE.pdf`) and English (`docs/TEAM_SHELL_EN.pdf`). Offer it once per launch or help request, e.g. “A one-page A4 command sheet is available on request.” Respect a decline.

The PDFs are not installed with the skill. On acceptance verify the document and matching version in a trusted local installer checkout or a verified release of `Tuxbull-Open-Source/kube.hermes_setup_v1`, then attach it or share a version-specific link. If unavailable, say so and provide this text. Never guess a URL or print.
