# Entry, identity and handoff

The Start steps in SKILL.md cover the normal case. Any setup beyond them needs approval for its exact operations, effects and recovery. In Observe use only existing passive evidence and mark deferred checks unknown. Verify the actual runtime, OS, effective user, tmux version and authority. A socket is not a security sandbox: never expose it over the network or change its permissions to gain access.

## Webapp first

Have the operator open the terminal beside chat and confirm it runs on the agent's host under an authorized account. A visible terminal is not necessarily controllable; never read output that was already there. For a new session `reserve` it and give the operator the returned `join` command before any login ([details](helper.md#creating-a-session)). To reuse one: `tmux -N -S SOCKET attach-session -t =SESSION`. Use validated identifiers, avoid nesting and never create a duplicate.

## External terminal to the agent pod

Only on explicit request. Verify cluster context, namespace, pod, container, session owner, socket and exec permission. The operator joins, for example with `kubectl --context CONTEXT -n NAMESPACE exec -it POD -c CONTAINER -- tmux -N -S SOCKET attach-session -t =SESSION`. Never assume root. Replacing the pod ends the terminal and its scrollback.

## Remote execution

The meeting point does not prove the destination. The operator navigates in every mode.

**Say before login:** remote driving needs a direct `/usr/bin/ssh` from the dedicated pane into an ordinary Bash account whose prompt ends in `$`. Root prompts, nested hops and wrappers are not supported. Preserve host-key verification and access controls.

1. **Private login.** Settle pending input. The operator connects **inside the joined terminal** or stays local. Until handoff: no screen, screenshots, scrollback, polling, keys or probes. If they are already logged in elsewhere, say at once that waiting does not help: log out there, run the join command, log in again.
2. **One handoff.** Announce with the join command what “ready” means: display cleared, clean empty Bash prompt, no secrets visible, nobody else typing, keyboard to Hermes for the named mode. “Ready” after that announcement is the handoff; do not ask again. Without the announcement, or after Stop, ask one question first. “Logged in” alone or a conditional answer is not a handoff.
3. **Pin and compare.** Call `handoff NAME MODE` once. For a remote target `ssh` must be true. First run only `hostname && id -un && uname -s`. The result, not the prompt, establishes identity. Compare host, user and OS with the agreed target. Stop on a mismatch, unexpected privilege or uncertainty and ask only about that.
4. **Return control.** Verify no claim is pending, `release`, and let the operator log out privately. Resuming needs a new handoff and identity check.

After context loss stay hands off until the inventory is reconciled and the operator hands back with a confirmed mode.

## Required inventory and closeout

The register holds aliases, task, closer, mode, identity and state. It never holds commands, output or credentials. Propose `team-shell/` under the persistent profile home. A missing or corrupt register is not an empty one: ask about earlier sessions first. If none is available, stay in chat rather than create untracked sessions.

**At launch, resume, handoff and closeout** reconcile all entries, including detached and retained sessions and other tasks.

- Unknown is not closed. It blocks input until resolved. Check only approved routes; never scan hosts or read unrelated panes.
- For each unresolved session show task, host, session, state and closer. Offer **Continue**, **Keep open**, **I will close it** or **Hermes will close it**. Reuse decisions already made in this conversation.
- Continuing keeps the named task and closer; it does not grant keyboard control. Parallel tasks are fine on separate servers, one input target at a time.
- In Observe, during private login or while stopped, use existing records only and label them stale.

**At task end** the assigned closer checks jobs, unsaved work and nested logins, then exits each shell normally. If Hermes logs out, confirm target, impact and recovery gaps first. Never force termination, kill a server, erase history or send a blanket exit. Then:

1. Verify the session is gone and unrelated entries are intact, and clear it with `closed`. A failed query proves nothing; an unverified remote hop keeps the task open.
2. Report opened, closed, retained, pending and unknown sessions with the responsible person and next step.
3. Record an explicit **Keep open** decision (identity, task, operator responsibility) in a separate private index. Recheck it at each launch without asking again. A mismatched identity is unresolved.

If the chat ends unexpectedly, continue at the next invocation. There is no unattended cleanup; the next `reserve` clears only entries whose terminal has verifiably ended.

## Interrupted claims

Latch Stop first. Prove the old writer is dead; a timeout is no proof. The operator alone resolves a partial line; never clear, submit or replay it. If they are closing the session, skip recovery and follow closeout.

Otherwise ask once in plain language, e.g. “Eingabe unterbrochen. Nur die Eingabesperre für lab1 lösen? Stopp bleibt aktiv.” with **Sperre lösen** / **Gesperrt lassen**. Mention an unfinished line only if relevant and keep revisions and claims internal. Approval covers this claim only, not handback. Then follow [recovery and separate resume](helper.md#stop-recovery-and-finish).
