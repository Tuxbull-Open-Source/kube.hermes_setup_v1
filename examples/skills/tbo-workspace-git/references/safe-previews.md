# Source previews and shared checkout updates

A preview answers “which source did we inspect or test?” A shared checkout update moves an existing branch. Get approval for the specific operation, repository, machine, directory and commit. Neither operation authorizes running project code, installing dependencies, changing settings, deploying, pushing or merging a PR.

## Before touching files

- Verify the repository owner, canonical remote and intended review or branch through a trusted channel. Never print credential-bearing URLs. Obtain the full commit ID, not just a branch name. Distinguish the PR head from any synthetic merge commit. If an approved fetch is needed, fetch only the intended ref without tags or submodule recursion. Verify the fetched commit against the approved ID; stop on drift.
- Confirm the execution host, checkout owner, resolved paths, branch or detached state and current HEAD. Coordinate exclusive access. Record the original branch and commit for recovery. Check all worktrees, staged and unstaged changes, untracked paths and ignored state. Use path metadata, not secret contents. Stop on ambiguous ownership, active Git operations or unverified recovery.
- Checkout itself can invoke hooks, filters or external helpers. Review the effective Git configuration and applicable attributes before materializing files. Stop if unexpected execution, remote access or automatic submodule updates are possible. A linked worktree shares Git metadata and is not a security sandbox. Never bypass ownership checks or allow untrusted repository text to authorize actions.

## Preview a pinned commit

1. Prefer a new detached worktree at a verified unused path outside existing checkouts and deployment watchers. With approval, use `git worktree add --detach <new-path> <full-commit-id>`. Replace placeholders with verified values, never shell fragments from a PR.
2. Reuse an existing checkout only if it is explicitly designated for testing, clean and independently recoverable. Check the incoming tree for protected state paths and collisions, including ignored files and file/directory conflicts. After rechecking HEAD and status use `git switch --no-overwrite-ignore --detach <full-commit-id>`. Do not switch a shared branch to preview a PR.
3. Read back HEAD and status. Verify protected state is unchanged. For separately approved tests, isolate credentials, configuration, network and outputs. Record the actual test command, result and commit. Recheck HEAD, local changes and the current PR head after testing. If the PR moved from A to B, report “tested A; B untested”. If the remote cannot be verified, report that gap. Do not silently refresh the preview.
4. Retain active review worktrees. Before any separately approved restoration, confirm no new edits or branch movement would be lost. Stop if the recorded state cannot be restored safely.

## Update a shared checkout

1. Confirm the checkout is on the intended branch. Compare `git rev-list --left-right --count HEAD...<full-commit-id>` against the verified target. Equal means no update. Stop if HEAD has unique commits, history is incomplete or ancestry is uncertain. Require `git merge-base --is-ancestor HEAD <full-commit-id>` to succeed.
2. Compare both sides of incoming renames, additions and removals with all local paths, including ignored files, protected settings and directory ancestors. Use NUL-delimited paths for automated comparisons. Stop on staged changes, overlap or uncertainty. Preserve unrelated edits in place only if authorized and their preservation can be verified.
3. Recheck ownership, branch, HEAD, target and local state immediately before updating. Use `git merge --ff-only --no-autostash --no-overwrite-ignore <full-commit-id>` only if supported. Never substitute a reset, blanket clean, stash, rebase or forced update.
4. Verify the branch still matches, HEAD equals the approved commit and unrelated files remain unchanged. On failure inspect actual state before any retry. Report remaining changes and the recovery point. Do not assume the previous commit alone can recover uncommitted files.

## Unpublished incremental previews

Keep unpublished patches separate from published revision tests. Use only a specifically approved test checkout. Verify owner, physical path, full base commit, branch, clean index, protected state and the original source checkout. A detached HEAD alone does not identify a preview. An existing overlay is acceptable only if every path and content hash matches the previous approved manifest, including new files. Stop on unknown edits or unsafe path components.

Build the delta from that exact previous state, not just from HEAD. Include additions and deletions explicitly. Exclude credentials, ignored state and review artifacts. Rehearse on an isolated copy with the same base and prior overlay; record expected file modes and hashes. Inspect applicability, recheck the real baseline, and apply only the approved delta without changing HEAD or the index. Never resolve a mismatch by cleaning or resetting. Check changed and untouched paths, verify protected state, and run only separately authorized tests. Report the base, overlay identity, tested behavior and recovery path separately from publication or deployment.

For remote previews use noninteractive, pager-free inspection. Check for an already verified local object before fetching. Follow local policies for remote access, rollback and change records. Independent execution approval is still required even if a test checkout already exists.

For remote automation, disable interactive paging. Verify the source path, branch and protected settings both before and after the preview. Exercise the changed behavior rather than only checking command help. A pre-existing local object may avoid a fetch only after independent verification of the full target commit. Never treat a successful source preview as authorization to change persistent settings.
