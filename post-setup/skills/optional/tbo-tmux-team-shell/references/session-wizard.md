# Interactive chat wizard

Use the interactive question tool (`clarify` when available), with localized labels, recommended option first and free text for custom values. If unavailable, ask one short chat question at a time. Never ask for secrets. Do not type questions into a shell. Respect cancel, skip and timeout; none is approval. Do not reset a paused session on cancellation.

## Before either route

Run the mandatory session check first. Stay silent when clear. For exceptions show task, host, session alias, last verified state and designated closer. Ask only about unresolved entries or missing records, not when verified clear. Respect confirmed Keep open decisions and recheck them silently. Offer **Continue**, **Keep open**, **I will close it** or **Hermes will close it** per unresolved session, in batches if needed. Continuing a task preserves its closer unless explicitly reassigned. Propose operator logout in the Start summary unless otherwise agreed. Start confirms tracking and the closer, not keyboard control. When several sessions remain open, ask which one to drive; never broadcast. A cancelled wizard does not remove existing entries.

## Interactive setup

Ask one question at a time in this order. Skip every answered field, including choices supplied together in prose. Do not precede mode with a speed, route or handout question. Offer the sheet unobtrusively with the first response.

1. **Mode** — “How should we work?” Offer exactly **Debug** (recommended, autonomous visible reads), **Teaching** (same, with explanations), **Observe** (advice only) and **Manual Enter** (Hermes types; you submit). Use this same selector for bare `#mode-hermes`.
2. **Target and meeting point** — Clarify the exact target only if missing. Skip known facts. For Observe agree on passive evidence instead of access. For terminal-only setup or confirmed local work skip remote login.
   - **Meeting point** — “Where shall we meet?” Offer **Webapp** (recommended) or **user@host** (free text; request the exact authorized identity only if missing). Distinguish the shared terminal from the destination being investigated. External pod attachment is an explicit access variant, not another wizard choice.

   - **Private login** — Do not ask for a route, account, SSH command or ability to log in before setup. State the direct SSH requirement for remote driving; pause if an incompatible route is already known. Once the pane is ready, offer the private login step once with Logged in / Stay local / Cancel. Skip it if already logged in. Ask for troubleshooting details only if login fails or the operator requests help. Require fresh handoff and verify route, authorized identity and shell before driving; pause on uncertainty.
3. **Goal** — For a reported fault, including direct entry, use [fault intake](debug_linux.md#fault-intake) before Start. Ask only for missing observations. Otherwise ask what to establish only if unclear. Accept setup only; no diagnostics on setup alone.

Example: with Debug, Webapp and a named remote host, ask only about missing symptoms or go straight to Start. Once the pane is ready: “Please log in privately on the target via direct SSH. I will not view or type during login.” Do not ask how they connect. Apply this order to direct requests too.

The operator always navigates privately, even when the meeting point names a host. Ask for the exact destination if ambiguous; never look for candidates. For remote work use [operator-led login](session-setup.md#remote-execution). No access automation. In Observe use only agreed passive evidence or sanitized excerpts.

Keep explicit speed overrides; otherwise use 30 ms per character. Only bare `#speed-hermes` opens its selector (30, 100, 200 or custom 1–1000). Verify guard provenance internally.

## One Start summary

Only after the applicable access and scope questions are settled, use one localized Start card/menu, at most five short rows **including choices**. Lead with the task and who connects. Describe essential setup consent, risks and closure in plain language; keep routine technical checks silent. No second summary, plumbing checklist, command dump or repeated setup. Example for an existing registered session:

```text
Debug · Check mail queue counts only
Webapp · mail1 · You log in privately
You close · Hermes may update private session tracking
After handoff: verify identity, then read counts
Start | Edit | Help | Cancel
```

Adapt the action, scope, closer and minimum permission to the actual case. In Observe: advice only, no setup or input. In Manual Enter: you submit. For new sessions name only necessary setup, e.g. “Allow private tracking + Stop for lab1; remove after verified close.” If exact location, effects or recovery need clarification, resolve that specific approval before writing. Recording stays off. Start grants only listed setup and scope, never keyboard control, privileged access, task writes or logout. Obtain separate specific change approval. Edit just the requested field; Help preserves choices. Reuse an existing verified attachment or give one approved join step. Then wait for the operator.

## Direct entry

Skip the checklist for concrete tasks. “Already connected, just watch” means Observe. “Debug Postfix, I will press Enter” means Manual Enter. “history 100” requests only agreed post-handoff evidence, never private history. Interpret `webapp`, `pod`, `target=HOST`, `speed=30` and mode names as preferences, not shell arguments. Ask only for missing decisions and obtain any required setup approval once, not again for each read. Never interpolate unchecked values.
