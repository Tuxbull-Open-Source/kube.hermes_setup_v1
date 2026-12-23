# Locate an SSH passphrase prompt

A healthy agent on the destination cannot authenticate the connection that starts the destination shell. Establish which client, jump host or startup command prompted before changing agent persistence. Never request a passphrase or private key.

1. Identify the initiating shell, shortcut, destination and jump hosts. Identical home paths and a missing banner are inconclusive. Keep a working session open. If a separate connection attempt is authorized, have the operator pause it at the prompt.
2. Compare the destination's authentication events and process tree with the prior state. A pending connection without a new login shell suggests an upstream prompt. A new shell starting a key manager suggests destination startup. A privileged daemon process alone cannot distinguish the two. Cancel only the test attempt.
3. Check agent selection in the affected user's interactive shell, not the automation account. Review the effective client options for identity files, agent override and jumps. Inspect configuration before evaluating it: client rules may run external commands. Do not source startup files or launch a key manager as a diagnostic.
4. Check the selected socket and `ssh-add -l` privately. Distinguish an unreachable agent, an empty agent and a verified match to the expected public fingerprint. Report only match status. A running PID or an unrelated loaded identity does not establish usability.
5. Compare socket selection across sessions before attributing the issue to expiry or logout cleanup. Distinguish prompt location from the cause of the regression. After an approved fix, verify the original client operation from a fresh session; keep the fallback until confirmed.

Where the invocation and client configuration have been reviewed, compare effective identity files, agent override and jump hosts with the failing shortcut. A quick startup check can find a nonempty agent without verifying the expected identity. A privileged server process alone is not proof of an unauthenticated connection. Report whether the expected public identity matches, never the key or fingerprint.
