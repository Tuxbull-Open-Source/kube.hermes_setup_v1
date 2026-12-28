# Interactive chat wizard

Use the interactive question tool (`clarify` when available) with localized labels, the recommended option first and free text for custom values. Otherwise ask one short chat question at a time. Never ask for secrets. Cancel, skip and timeout are not approval and do not reset a paused session.

## Questions

Follow the four Start steps in SKILL.md. Ask everything still open in **one form** and skip what is already answered, including choices given together in prose. Without a form tool put the open points in one short message.

1. **Mode** — “What are we doing?” **Debug** (recommended, autonomous visible reads), **Teaching** (same, with explanations), **Observe** (advice only), **Manual Enter** (Hermes types; you submit). The same selector serves bare `#mode-hermes`.
2. **Meeting point** — “Where do we meet?” **Webapp terminal** (recommended) or another terminal. For Observe agree on passive evidence instead.
3. **Goal and target** — “What is to be done, and on which host?” For a reported fault use [fault intake](debug_linux.md#fault-intake). One follow-up question if it is unclear. Setup alone starts no diagnostics.

Never ask for a route, account or SSH command, and never add a speed, wait or handout question. Only bare `#speed-hermes` (30, 100, 200 or custom 1–1000 ms) and bare `#wait-hermes` (2, 1, 5 or custom 1–30 seconds) open their selectors.

## The join message

There is no separate Start confirmation: answering the form agrees to private tracking of this one session, including Stop and removal after closeout. The next message contains the join command and what happens on “ready”:

```text
Debug · web1 · find the cause of the 503, reads only · 30 ms, Enter after 2 s
<join command in its own block>
Run it, wait for the green bar, log in inside it, type clear, then write: ready
```

Observe: advice only, no setup. Manual Enter: you submit. The operator closes unless agreed otherwise. Nothing here grants privileged access, writes or logout. Recording stays off.

## Direct entry

Skip the wizard for concrete tasks. “Already connected, just watch” means Observe. “Debug Postfix, I will press Enter” means Manual Enter. `webapp`, `pod`, `target=HOST`, `speed=30`, `wait=2` and mode names are preferences, not shell arguments. Never interpolate unchecked values.
