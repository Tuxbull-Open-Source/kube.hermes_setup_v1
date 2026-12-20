---
name: tbo-workspace-git
description: Protect Git worktrees, preview commits and update safely.
version: 0.1.0
author: Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [git, worktrees]
---

# Repository placement and closeout

Use for a repository or linked worktree. Determine its primary purpose from project guidance, not the filename being edited. General repositories live at `<workspace>/git/<repository-name>`; retain established names, including dots or underscores. Ansible-native workload placement belongs to `tbo-ansible` when enabled. Do not silently relocate an explicitly selected checkout.

Before cloning, inspect active and archived locations for the same identity; do not overwrite or print credential-bearing remotes. Read repository instructions and determine the intended base. From the selected checkout run these read-only inspections:

```sh
git status --short --branch
git branch -vv
git worktree list --porcelain
git log --branches --not --remotes --oneline
```

Inspect status separately inside **every** linked worktree, including detached ones. Compare each HEAD and retained local branches to the verified publication/review refs; local tracking refs can be stale. Check open review status through the authorized read-only channel. Offline or unknown is not merged. Never infer publication from a clean worktree, or permission to push from a request for local work.

At handoff distinguish (a) exact task-created disposable outputs, (b) dirty or unknown files, (c) commits not proven preserved elsewhere, (d) open reviews and dependent worktrees. Retain b–d. A throwaway untracked fixture of known origin can go; do not use blanket clean/reset or force-remove a worktree. Ask before removing registered worktrees or branches, even if clean. Name each retained path, reason and release condition.

## Previews and shared checkouts

Follow [Source previews and shared checkout updates](references/safe-previews.md) before checking out a review commit or updating a shared branch. Prefer an isolated checkout for a preview. Record the exact tested commit separately from the latest PR head. A request to inspect source does not authorize running it. For shared updates require a verified fast-forward and preserve local work, including ignored files.

## Verification

For approved archival of a standalone repository, record HEAD, status and expected paths; inspect linked worktrees and alternate object-store dependencies first. Stop for a separate migration plan if moving would break them. Move the entire repository including `.git` to a free `<workspace>/git_archive/<repository-name>` destination (choose a unique suffix on collision). Verify source absence, working tree validity, same HEAD, and preserved contents there. No archival on PR creation or merely because the task ended.

[Source credit and license](references/NOTICE.md).
