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

1. Establish direction and scope. A reference mirror is not an installation source by default. For an “all skills” check, enumerate installed packages recursively from their `SKILL.md` files, including category directories. Match declared names to directories and reject ambiguous duplicates. Compare both sets of names: iterating only the mirror hides installed-only packages. Report exclusions and missing packages before claiming parity. Pending drafts are not installed drift.
2. Compare complete relative paths and bytes, including supporting files. Check local edits first; stop on conflicts or unexplained deletions. Exclude credentials, private profile data, caches and unrelated packages. Never copy from a rendered excerpt: long lines and final newlines can be lost. Check the actual copies with `diff -qr <source> <destination>` before staging.
3. Review the exact staged paths and diff before any authorized push. Verify the destination with `git ls-remote origin refs/heads/<branch>`. At that verified commit enumerate paths with `git ls-tree -r -z --name-only <sha> -- <prefix>` and compare `git show <sha>:<path>` as bytes with the installed files. Do not strip whitespace. Check retained local changes separately.
4. Answer sync questions directly with a compact table: repository and revision, matched/expected packages, exceptions. Distinguish the repository receiving a skill from the service described by it; do not report unrelated services or turn a sync check into a review of pending proposals.

## Verification for approved archival

Record HEAD, status and expected paths. Check linked worktrees and alternate object stores; stop for a migration plan if moving would break dependencies. Move a standalone repository including `.git` to a free `<workspace>/git_archive/<repository-name>` path. Verify source absence, working tree validity, unchanged HEAD and preserved contents.

[Source credit and license](references/NOTICE.md).
