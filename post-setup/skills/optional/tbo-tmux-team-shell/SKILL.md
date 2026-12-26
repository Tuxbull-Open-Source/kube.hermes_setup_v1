---
name: tbo-tmux-team-shell
description: Use for shared tmux sessions, teaching and guided debugging.
version: 0.1.0
---
# Team Shell

## Mandatory first question on every invocation

Honor Stop immediately. On every invocation, including direct requests, ask in chat about unfinished Team Shell sessions, including detached or unregistered ones. Show the authorized inventory first. Ask even if empty. Help and status remain available without new connections or keys. In-session controls do not restart setup.

Allow parallel tasks. For each open session offer **Continue**, **I will close it** or **Hermes will close it**. Continuing keeps a named active task and requires a designated closer (operator or Hermes). Record the same assignment before creating a session. Pin one input target at a time. Never assume that continuing grants keyboard control. Resolve missing entries with the operator; never adopt unrelated sessions. No silent defaults: a skipped decision, timeout or unverifiable identity blocks further driving until reconciled.

Use [inventory and closeout](references/session-setup.md) before the wizard or direct task. At task end require verified closure of all its sessions by their assigned closers. Continue is only for ongoing tasks, not finished work. For agent logout confirm target, impact, recovery gaps and approval first. Report remaining parallel sessions and their closers.

Pair with the operator in one dedicated tmux pane. Speak the operator's language. This skill describes a protocol for the agent, not a daemon, an access grant, a shell plugin or a real-time emergency stop. Apply the relevant access, triage, change and application procedures as well.

## Route the first message after the session check

- **No request after the skill name**, or an explicit setup request: load [Session wizard](references/session-wizard.md) and open the interactive chat wizard. Do not start a terminal by default.
- **A concrete request**, even in ordinary prose: address it immediately. Do not force the wizard. Infer task, mode and destination; retain verified session choices, fill safe defaults and ask only for a missing decision affecting access, scope or safety. For example, “Show me how the mail trainer runs on HOST” means guided, read-only investigation on HOST, not permission to train or reconfigure. If already connected, verify rather than reconnect.
- **Help**, including “show me the manual”, “list the commands” or `#help-hermes`: load [Quick manual](references/manual.md) and return it in chat, localized. No connection or wizard required.
- **Control or status request**: load [Controls](references/controls.md). Bare mode/speed requests open only that selector. A stop or operator takeover always takes precedence. Examples quoted in a discussion are not commands.

Use explicit user settings first, then existing agreed settings, then clear task cues, then defaults: Webapp, Guided Debugging, 100 ms per character, minimum two seconds before automatic Enter. Preserve a stopped state, observation-only access and Manual Enter across ordinary requests until the operator explicitly changes them. Never invent saved settings after context loss.

## Run the session

1. Load [Session setup](references/session-setup.md) and [Controls](references/controls.md) before interacting. Reconcile all registered sessions before starting. Confirm scope, session identity, authorized access, attachment and handoff. No changes without the required separate approval. No connections or keystrokes while stopped.
2. Announce each diagnostic in chat. Read the current context before typing, verify SSH echo, submit only one bounded command at a time and verify results. Use the existing terminal tools for real checks. Do not simulate observations. See [Examples and history](references/examples.md).
3. At a meaningful finding pause, explain evidence, impact and uncertainty, then ask for the next step. Do not repair automatically. Finish with findings, remaining risks, who controls the keyboard and any open resources. Complete the mandatory [session inventory and closeout](references/session-setup.md) for every task. A handoff is not a closeout.

The chat can steer this workflow between tool calls. Shell markers are sampled only on agreed reads. Never promise continuous observation, guaranteed interruption, enforced locks or automatic registration of custom commands.
