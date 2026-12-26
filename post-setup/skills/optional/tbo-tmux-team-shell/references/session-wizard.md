# Interactive chat wizard

Use the interactive question tool (`clarify` when available), with localized labels, recommended option first and free text for custom values. If unavailable, ask one short chat question at a time. Never ask for secrets. Do not type questions into a shell. Respect cancel, skip and timeout; none is approval. Do not reset a paused session on cancellation.

## Before either route

Run the mandatory session check first. Show task, session alias, last verified state and designated closer. Ask whether any other sessions are unfinished. Confirm **Continue**, **I will close it** or **Hermes will close it** per session, in batches if needed. Continuing a task preserves its closer unless explicitly reassigned. For a new session ask who will close it before Start. When several sessions remain open, ask which one to drive; never broadcast. A cancelled wizard does not remove existing entries.

## Start without an objective

1. Ask for the entry: Webapp terminal (preferred), external terminal attached to the agent pod, operator-hosted on a target, or reuse a specific session. Reuse is not a fourth transport. Ask for an identifier only if needed; do not enumerate unrelated private sessions.
2. Ask for mode. Offer Guided Debugging, Teaching, Pair Working and a fourth choice for Observe or Manual Enter. If the interface only allows four options, follow that last choice with a two-option selector. Explain the difference: Observe sends no input; Manual Enter types but never submits. For Pair, confirm a public alias, the selected session and the local status bar. Explain `#take-hermes` and `#give-hermes`. Use this same selector for bare `#mode-hermes`.
3. Ask for typing delay unless observing: 100 ms default, 30 ms fast, 200 ms slow, or a custom integer from 1 to 1000. Use the same selector for bare `#speed-hermes`. Mode never silently changes speed. If reconfiguring, offer to retain the current value.
4. Determine the working destination: controller shell, managed inventory host, existing authorized connection or operator will connect. Confirm any ambiguous alias in chat. A terminal location and the host reached through it are different facts.
5. Ask for an optional objective or accept setup only. Collect independent questions together when possible. Summarize entry, session/pane, destination, mode, pacing, submission policy, scope, operator ownership, recording off, private inventory and mandatory logout. Offer Start, Edit, Manual or Cancel. Manual returns help without losing choices. Edit only requested fields.
6. On Start, prepare only the agreed terminal and provide one verified connection step. Wait for attachment and explicit handoff. Start is not consent for remote changes. If an existing session is already attached, recheck it rather than creating a duplicate.

## Direct entry

For a concrete task skip the checklist. Example: “I am already connected, just watch” selects Observe with the current connection. “Debug Postfix, 30 ms, I will press Enter” selects Manual Enter at 30 ms. “history 100” requests bounded observation, not keyboard control. Parse `webapp`, `pod`, `target=HOST`, `speed=30` and mode names as user preferences, not shell arguments. Ask only when needed. Never interpolate unchecked values into commands. If a target is ambiguous, ask for that choice alone.
