# Team Shell — quick manual

A clear inventory stays silent. Choose mode, then goal, then meeting point (Webapp or `user@host`). Skip known answers and approve one summary. Debug is recommended; the default delay is 30 ms per character. Continue, explicitly keep open or assign closure to yourself or Hermes. Every active session needs a task and a designated closer.

On any help request, show the following compact reference in the user's language. Include all three entry routes and the controls. Add only verified, environment-specific commands; clearly mark placeholders when no session exists. Do not create a session to show help.

**Start:** `/tbo-tmux-team-shell` opens the wizard where skill shortcuts are supported. Add your objective to start directly, or ask for Team Shell in ordinary chat.

| Entry | How to join |
| --- | --- |
| Webapp (default) | Open Terminal beside chat. At a fresh prompt create a dedicated session with the [reserved socket procedure](helper.md) or attach to the agreed existing one. `-f /dev/null` only skips tmux configuration on a new server. It does not isolate shell startup files, history or inherited environment. Use a sanitized environment and a clean shell with history disabled before sharing. |
| Pod (explicit request only) | From the management host use the verified `kubectl exec` command for the agent pod and session owner. |
| Target | After approval and reservation on the authorized host start a dedicated tmux session and tell the agent which host, socket and session to use. |

**Chat or a free shell prompt** — use chat while either person is typing, a command is running, or an application is open. Markers are not native tmux commands. At a verified interactive Bash prompt with comments enabled, enter a marker alone as a comment and press Enter. Tell the agent in chat to check if it is idle. No always-on listener. Shell markers can block further guarded typing while in scrollback. Prefer chat. Recovery does not release Stop; explicit handback and separate resume are required.

```text
#help-hermes             Show this manual
#status-hermes           List registered sessions, ownership, state, mode and speed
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
#stop-hermes             Hands off as soon as detected
#continue-hermes         Request handback; confirm in chat after a stop
#explain-hermes          Pause and explain
#observe-hermes          Alias for observe
#manual-hermes           Alias for manual
```

**Remote work:** Before starting, agree on visible one-shot SSH from verified local Bash or an independently approved guard at the target. No automatic Enter inside interactive SSH. No silent mode changes. See [routes](session-setup.md#remote-execution).

**Manual Enter:** After every complete line choose **Enter pressed** only after you submit, or **Correction** and describe the edit in free text. Hermes checks what actually ran and never presses action keys. In Observe, you do everything at the terminal; advice comes in chat, one fenced command at a time. Summary or documentation is optional.

**Closeout:** Agree on private session tracking before starting. Detach is not logout. Verify closure of every dedicated task shell against the actual tmux server. Explicitly retained sessions remain tracked for follow-up. A disconnected host remains unverified.

**Default tmux keys:** Ctrl+B then D detaches; Ctrl+B then [ enters scrollback; Q leaves copy mode with default bindings. Do not press Q in a running application unless you intend its own Quit action.

**Safety:** Automatic Enter waits at least two seconds regardless of speed. In Manual Enter the agent must leave submission to you. Stop wins; no timing guarantee. Writes, including preparation, require specific approval. A root prompt is not change approval.

## Print handoff

The authoritative reference is `docs/MANUAL_TEAM_SHELL.md`. Offer the A4 excerpt in German (`docs/TEAM_SHELL_DE.pdf`) or English (`docs/TEAM_SHELL_EN.pdf`). For example: “A one-page A4 command sheet is available on request.” Offer once per launch or help request, never instead of the requested manual. Do not send after a decline unless asked again.

The PDFs are documentation assets, not installed skill files. On acceptance, verify the document and matching skill version in a trusted local installer checkout or the corresponding verified release of `Tuxbull-Open-Source/kube.hermes_setup_v1`. Attach the matching local PDF or share a verified version-specific link. If unavailable, say so and provide the text reference instead. Never guess a URL, fetch from the shared terminal, disclose session details or send a print job.
