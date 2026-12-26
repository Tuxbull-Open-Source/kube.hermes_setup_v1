# Interactive chat wizard

Use the interactive question tool (`clarify` when available), with localized labels, recommended option first and free text for custom values. If unavailable, ask one short chat question at a time. Never ask for secrets. Do not type questions into a shell. Respect cancel, skip and timeout; none is approval. Do not reset a paused session on cancellation.

## Before either route

Run the mandatory session check first. Show task, session alias, last verified state and designated closer. Ask only about unresolved entries or missing records, not when verified clear. Respect confirmed Keep open decisions and recheck them silently. Offer **Continue**, **Keep open**, **I will close it** or **Hermes will close it** per unresolved session, in batches if needed. Continuing a task preserves its closer unless explicitly reassigned. Propose operator logout in the Start summary unless otherwise agreed. Start confirms tracking and the closer, not keyboard control. When several sessions remain open, ask which one to drive; never broadcast. A cancelled wizard does not remove existing entries.

## Start without an objective

Ask only two questions together, omitting answered ones:

1. Where shall we meet? **Webapp terminal** or **terminal on target** (user@host via free text; ask for it only if missing). Distinguish the meeting point from a host investigated through the Webapp. Reuse an agreed verified dedicated session. External pod entry only on explicit request.
2. What shall we do? **Guided Debugging** by default. Accept a free-text objective, another mode or setup only. No separate mode or destination menu. Without diagnostic scope prepare only the session.

Use 30 ms per character without asking on new sessions. Keep explicit session overrides. Change via chat or fresh standalone operator marker per [controls](controls.md). Only bare `#speed-hermes` opens the selector (30 default, 100, 200 or custom 1–1000). Bare `#mode-hermes` offers Debug, Teaching, Pair, Observe/Manual Enter; split the last option when selected. Observe sends nothing; Manual leaves submission to the operator. For Pair confirm public alias, session, driver bar and handoff controls. Verify guard provenance internally; never ask the user to certify a commit. If unavailable, stay in guided chat.

Combine required consent in one brief Start summary. Summarize entry, session/pane, destination, mode, pacing, submission policy, scope, operator ownership, recording off, private inventory and agreed closeout. Offer Start, Edit, Manual or Cancel. Manual returns help without losing choices. Edit only requested fields.

On Start, prepare only the agreed terminal and provide one verified connection step. Wait for attachment and explicit handoff. Start is not consent for remote changes. If an existing session is already attached, recheck it rather than creating a duplicate.

## Direct entry

For a concrete task skip the checklist. Example: “I am already connected, just watch” selects Observe with the current connection. “Debug Postfix, 30 ms, I will press Enter” selects Manual Enter at 30 ms. “history 100” requests bounded observation, not keyboard control. Parse `webapp`, `pod`, `target=HOST`, `speed=30` and mode names as user preferences, not shell arguments. Ask only when needed. Never interpolate unchecked values into commands. If a target is ambiguous, ask for that choice alone.
