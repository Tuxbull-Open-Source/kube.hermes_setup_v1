# Team Shell — quick manual

Every launch asks about unfinished sessions. Continue active work in parallel or assign closure to yourself or Hermes. Every active session needs a task and a designated closer.

On any help request, show the following compact reference in the user's language. Include all three entry routes and the controls. Add only verified, environment-specific commands; clearly mark placeholders when no session exists. Do not create a session to show help.

**Start:** `/tbo-tmux-team-shell` opens the wizard where skill shortcuts are supported. Add your objective to start directly, or ask for Team Shell in ordinary chat.

| Entry | How to join |
| --- | --- |
| Webapp (default) | Open Terminal beside chat. At a fresh prompt create a dedicated session with `tmux -L NAME -f /dev/null new-session -s SESSION` or attach to the agreed existing one. `-f /dev/null` only skips tmux configuration on a new server. It does not isolate shell startup files, history or inherited environment. Use a sanitized environment and a clean shell with history disabled before sharing. |
| Pod | From the management host use the verified `kubectl exec` command for the agent pod and session owner. |
| Target | On the authorized host start a dedicated tmux session and tell the agent which host, socket and session to use. |

**Chat or a free shell prompt** — use chat while either person is typing, a command is running, or an application is open. Markers are not native tmux commands. At a verified interactive Bash prompt with comments enabled, enter a marker alone as a comment and press Enter. Tell the agent in chat to check if it is idle. No always-on listener.

```text
#help-hermes             Show this manual
#status-hermes           List registered sessions, ownership, state, mode and speed
#setup-hermes            Open the wizard
#mode-hermes             Choose mode interactively
#mode-hermes teaching    Explain each step
#mode-hermes debug       Pause at findings (default)
#mode-hermes pair        Alternate keyboard ownership
#mode-hermes observe     Observe only, no input
#mode-hermes manual      Agent types, operator submits
#mode-hermes reset       Return to debug mode
#speed-hermes            Choose typing speed interactively
#speed-hermes 30         Set delay in milliseconds per character
#speed-hermes reset      Restore 100 ms
#stop-hermes             Hands off as soon as detected
#continue-hermes         Request handback; confirm in chat after a stop
#explain-hermes          Pause and explain
#observe-hermes          Alias for observe
#manual-hermes           Alias for manual
```

**Closeout:** Agree on private session tracking before starting. Detach is not logout. Exit every dedicated task shell safely and verify the inventory shows none left for this task. A disconnected host remains unverified.

**Default tmux keys:** Ctrl+B then D detaches; Ctrl+B then [ enters scrollback; Q leaves copy mode with default bindings. Do not press Q in a running application unless you intend its own Quit action.

**Safety:** Automatic Enter waits at least two seconds regardless of speed. In Manual Enter the agent must leave submission to you. Stop wins; no timing guarantee. A root prompt is not change approval.
