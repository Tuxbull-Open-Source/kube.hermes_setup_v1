# Interactive chat wizard

Use the interactive question tool (`clarify` when available), with localized labels, recommended option first and free text for custom values. If unavailable, ask one short chat question at a time. Never ask for secrets. Do not type questions into a shell. Respect cancel, skip and timeout; none is approval. Do not reset a paused session on cancellation.

## Before either route

Run the mandatory session check first. Stay silent when clear. For exceptions show task, host, session alias, last verified state and designated closer. Ask only about unresolved entries or missing records, not when verified clear. Respect confirmed Keep open decisions and recheck them silently. Offer **Continue**, **Keep open**, **I will close it** or **Hermes will close it** per unresolved session, in batches if needed. Continuing a task preserves its closer unless explicitly reassigned. Propose operator logout in the Start summary unless otherwise agreed. Start confirms tracking and the closer, not keyboard control. When several sessions remain open, ask which one to drive; never broadcast. A cancelled wizard does not remove existing entries.

## Interactive setup

Ask one question at a time in this order. Skip every answered field, including choices supplied together in prose. Do not precede mode with a speed, route or handout question. Offer the sheet unobtrusively with the first response.

1. **Mode** — “How should we work?” Offer exactly **Debug** (recommended, autonomous visible reads), **Teaching** (same, with explanations), **Observe** (advice only) and **Manual Enter** (Hermes types; you submit). Use this same selector for bare `#mode-hermes`.
2. **Goal** — “What should we establish or learn?” Accept free text, including setup only. Clarify only consequential scope gaps; no diagnostics on setup alone.
3. **Meeting point** — “Where shall we meet?” Offer **Webapp** (recommended) or **user@host** (free text; request the exact authorized identity only if missing). Distinguish the shared terminal from the destination being investigated. External pod attachment is an explicit access variant, not another wizard choice.

For remote Debug or Teaching, explain [execution routes](session-setup.md#remote-execution) before Start. Offer visible one-shot SSH from verified local Bash or an independently approved target-local setup where feasible. Flag any interactive SSH limitation now. Resolve only necessary choices; do not silently change mode or destination. In Observe use an existing agreed view or ask the operator for sanitized evidence; no setup probes.

Keep explicit session speed overrides. Otherwise use 30 ms per character without asking. Only bare `#speed-hermes` opens its selector (30, 100, 200 or custom 1–1000). Verify guard provenance internally, not by asking the operator to certify code.

## One Start summary

Combine the choices into a single approval: mode, goal and limits, meeting point, destination and route, session/pane or proposed alias, ownership, speed and Enter policy, recording off, private tracking, closer and closeout. Identify any specific proposed preparation writes, their location, effects and recovery; omit them if not needed. Offer **Start**, **Edit**, **Help** or **Cancel**. Edit only requested fields; help preserves selections. Do not ask for serial confirmations of unchanged choices.

Start authorizes only the described scope and explicitly itemized setup, not other writes, privileged access or a keyboard handoff. Require separate specific approval for any additional preparation, change or agent logout. Recheck an existing attachment instead of duplicating it. Otherwise provide one verified join step when authorized. Wait for attachment and explicit handoff before typing. In Observe the operator keeps control.

## Direct entry

Skip the checklist for concrete tasks. “Already connected, just watch” means Observe. “Debug Postfix, I will press Enter” means Manual Enter. “history 100” requests bounded observation only. Interpret `webapp`, `pod`, `target=HOST`, `speed=30` and mode names as preferences, not shell arguments. Ask only for missing decisions and obtain any required setup approval once, not again for each read. Never interpolate unchecked values.
