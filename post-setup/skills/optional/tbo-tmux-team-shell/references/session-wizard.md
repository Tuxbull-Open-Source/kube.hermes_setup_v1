# Interactive chat wizard

Use the interactive question tool (`clarify` when available) with localized labels, the recommended option first and free text for custom values. Otherwise ask one short chat question at a time. Never ask for secrets. Cancel, skip and timeout are not approval and do not reset a paused session.

## Questions

Run the [session check](session-setup.md#required-inventory-and-closeout) first. Then ask one question at a time in this order and skip everything already answered, including choices given together in prose.

1. **Mode** — “How should we work?” **Debug** (recommended, autonomous visible reads), **Teaching** (same, with explanations), **Observe** (advice only), **Manual Enter** (Hermes types; you submit). The same selector serves bare `#mode-hermes`.
2. **Target and meeting point** — the exact target only if missing. Then “Where shall we meet?” **Webapp** (recommended) or **user@host**. For Observe agree on passive evidence instead. Do not ask for a route, account or SSH command. For a remote target state the [supported route](session-setup.md#remote-execution) once.
3. **Goal** — for a reported fault use [fault intake](debug_linux.md#fault-intake). Otherwise ask only if unclear. Setup alone starts no diagnostics.

Never precede mode with a speed, route or handout question. Keep an explicit speed; otherwise use 30 ms. Only bare `#speed-hermes` opens its selector (30, 100, 200 or custom 1–1000).

## One Start card

At most five short rows including choices. Lead with the task and who connects. No second summary or plumbing checklist.

```text
Debug · Check mail queue counts only
Webapp · mail1 · You log in privately
You close · Hermes may update private session tracking
After handoff: verify identity, then read counts
Start | Edit | Help | Cancel
```

Adapt it to the case. Observe: advice only, no setup. Manual Enter: you submit. New session: name the setup, e.g. “Allow private tracking + Stop for lab1; remove after verified close.” The operator closes unless agreed otherwise. Recording stays off.

Start grants only the listed setup and scope, never keyboard control, privileged access, writes or logout. Edit changes just the requested field. Then give one join step and wait.

## Direct entry

Skip the wizard for concrete tasks. “Already connected, just watch” means Observe. “Debug Postfix, I will press Enter” means Manual Enter. `webapp`, `pod`, `target=HOST`, `speed=30` and mode names are preferences, not shell arguments. Never interpolate unchecked values.
