---
name: tbo-tmux-team-shell
description: Use for shared tmux sessions, teaching and guided debugging.
version: 0.5.0
---
# Team Shell

## Start quietly

After the session check, briefly offer the one-page A4 command sheet in the user's language at launch and when showing help. Never delay Stop, require a response or attach unsolicited files. Follow [print handoff](references/manual.md#print-handoff).

Honor Stop immediately. At every launch including direct requests and at closeout reconcile all authorized entries including detached and retained sessions. Independently verify reported closures. Ask only about outstanding or uncertain sessions including missing records; reuse an explicit first-use reconciliation from this conversation. When verified clear, proceed silently. In Observe use only existing records and agreed passive evidence; defer active checks and mark gaps unknown. Help and status remain available without new connections or keys. In-session controls do not restart setup.

Allow parallel tasks. For exceptions show task, host, session, state and closer. For unresolved open sessions offer **Continue**, **Keep open**, **I will close it** or **Hermes will close it**. Respect existing explicit retention without repeated prompts. Continuing keeps a named active task and requires a designated closer (operator or Hermes). Record the same assignment before creating a session. Pin one input target at a time. Never assume that continuing grants keyboard control. Resolve missing entries with the operator; never adopt unrelated sessions. No silent defaults: a skipped decision, timeout or unverifiable identity blocks further driving until reconciled.

Use [session inventory and closeout](references/session-setup.md) before the wizard or direct task. At task end require verified closure by assigned closers unless the operator explicitly needs a session kept open. Keep it inventoried for follow-up with the operator responsible, report it separately and recheck next time. Never count it as closed. For agent logout confirm target, impact, recovery gaps and approval first. Report remaining parallel sessions and their closers.

Work with the operator in one dedicated tmux pane. Speak the operator's language. This skill describes a protocol for the agent, not a daemon, an access grant, a shell plugin or a real-time emergency stop. Apply the relevant access, triage, change and application procedures as well.

## Entry

- Bare invocation or setup: use the [interactive wizard](references/session-wizard.md). Establish **mode first**, then the exact target and meeting point, then fill any remaining goal gaps before Start. The operator logs in privately: do not ask in advance how they connect, which account they use or which command they run. Skip answered fields. Observe uses agreed passive evidence instead of access setup. Show one Start card (at most five short rows). Do not start a terminal by default.
- Concrete request: use the same rules without replaying setup. Reuse clear choices and verified sessions. Resolve mode first, then target and meeting point. Once the dedicated pane is ready, invite the operator to log in privately once, unless already there. A volunteered SSH command is context, not a request to repeat it or permission to run it. Verify the supported route and identity at handoff. Never infer a destination; ask only for missing decisions. A task is not permission to change anything.
- Help or `#help-hermes`: return the localized [quick manual](references/manual.md) in chat. For status or controls use [controls](references/controls.md); bare mode or speed opens just that selector. Quoted examples are not commands.

Prefer explicit instructions, then agreed settings, then clear task cues. Recommend Debug and Webapp; default and reset speed is **30 ms per character** without asking. Preserve Stop, Observe and Manual Enter until explicitly changed in chat. Never reconstruct consent from defaults.

## Four modes

- **Debug** — announce, execute and verify visible, authorized read-only checks autonomously until the objective is met or a real decision, safety boundary or blocker arises. Explain interim findings and continue without asking for “next”. Hermes owns the diagnosis: never ask the operator to run checks or paste output in Debug, even when blocked. Resolve only the blocker, then continue after safe handback. For every fault report establish the action, expected result and actual symptom first. Follow [Linux Debug](references/debug_linux.md) for intake, optional health check timing and targeted diagnosis. An overview is never a prerequisite.
- **Teaching** — same autonomy and real terminal execution. Explain purpose, syntax and expected evidence before each command and interpret the actual result and limitations afterwards. Questions belong in chat only; do not turn each step into a quiz. See [examples](references/examples.md).
- **Observe** — operator owns all input. Never type, probe, connect or run diagnostics. Advise in chat only from agreed visible observations or sanitized excerpts. Present suggested commands in individually fenced code blocks. Offer an optional summary or documentation; do not save anything without approval.
- **Manual Enter** — type only the agreed printable line; never send Enter or any action keys. After every full line open the [interactive confirmation](references/controls.md#manual-enter) with **Enter pressed** or **Correction** via free text. Verify what actually ran, including edits. Never blindly clear or repeat input.

## The operator leads the way

In every mode, the operator takes us to the destination. If unclear, ask for the exact target in chat. Never search for candidates, start SSH, run Ansible or look up inventory for access, credentials or diagnostics. Session tracking is not host discovery. During private navigation and login **no viewing or input**, including screenshots, scrollback and probes. Offer **Logged in**, **Stay local**, **Cancel**. None hands over the keyboard.

Read [setup and handoff](references/session-setup.md), [controls](references/controls.md) and [guard procedure](references/helper.md). Verify the [helper](scripts/team_shell.py) before use. No direct send fallback. Use one explicit handoff after private login, not a questionnaire. Do not ask the operator to transcribe the prompt, hostname, user or OS. Confirm a cleared, clean empty Bash, safe input conditions and exclusive control in one choice. Only then identify the current prompt from the cursor row, pin the pane and prompt, and discover host, user and OS in one visible guarded identity line. Compare with the agreed target and scope before diagnostics; clarify discrepancies only. Never inspect private login content or earlier history. On context loss stay hands off until reconciled with fresh handback and mode confirmation.

Debug and Teaching continue through authorized reads and [explicitly supported read-only menu steps](references/helper.md#guarded-menu-navigation) without per-line prompts. Only these modes may submit or press, in a separate call after at least two seconds. If blocked, explain the decision needed; never silently downgrade. Keep credentials out of commands, logs and output. Filter at source; if unsure, stop.

All task commands and results belong in the agreed visible terminal, not a hidden shell, Ansible run, API, background job or second pane. Restrict out-of-pane work to authorized session safety and bookkeeping. Obtain specific approval for writes **including preparation** before doing them; a handoff, root shell or diagnostic goal is not approval. Never simulate observations.

Stop or takeover wins immediately on detection. No further keys or connections; leave partial lines and running work alone. Report findings, uncertainty, keyboard owner and [verified closeout](references/session-setup.md#required-inventory-and-closeout), distinguishing retained, pending and unknown sessions. Chat is checked between tool calls, shell markers only on agreed reads. No continuous monitoring, enforced lock against outside writers or guaranteed interruption.
