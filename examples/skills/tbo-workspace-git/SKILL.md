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

Follow project instructions and consult the approved local runbook before using an established test checkout or publishing to a shared repository. Place general repositories under `<workspace>/git/<repository-name>` using their established names. Route Ansible-native projects by purpose, not filename, to `tbo-ansible` when enabled. Respect explicit checkout choices. Before cloning, check active and archived locations for the same repository. Never overwrite or expose credentials.

## Inspect before deciding what to keep

Confirm the intended base. From the selected checkout run:

```sh
git status --short --branch
git branch -vv
git worktree list --porcelain
git log --branches --not --remotes --oneline
```

Check status in every worktree, including detached ones. Compare each HEAD and local branch with verified remote refs and review status through authorized read-only access. Tracking refs can be stale. Clean does not mean published; unknown does not mean merged.

Remove only verified task-created scratch. Retain dirty or unknown files, unverified commits, open reviews and dependent worktrees. Report paths, reasons and release conditions. Never blanket-clean, reset or force removal. Get approval before removing any branch or worktree. Local work never authorizes a push.

## Previews and shared checkouts

Follow [the preview and update guide](references/safe-previews.md). Preview in isolation; report the tested commit separately from the PR head. Inspection does not authorize execution. Shared updates require a verified fast-forward preserving local work, including ignored files.

## Mirroring selected skills

Establish which side is authoritative before copying. A reference mirror is not an installation source by default. Compare the approved paths recursively, including supporting files, against committed and local work. Exclude pending drafts, private profile data and unrelated skills. Stop on conflicts or unexplained deletions. Review the exact public diff before any approved push and verify the resulting revision and retained local changes separately.

## Verification for approved archival

Record HEAD, status and expected paths. Check linked worktrees and alternate object stores; stop for a migration plan if moving would break dependencies. Move a standalone repository including `.git` to a free `<workspace>/git_archive/<repository-name>` path. Verify source absence, working tree validity, unchanged HEAD and preserved contents.

[Source credit and license](references/NOTICE.md).
