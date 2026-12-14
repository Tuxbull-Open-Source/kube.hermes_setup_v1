---
name: tbo-workspace-manager
description: Place task files and hand off retained artifacts.
version: 0.1.0
author: Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [workspace, artifacts]
---

# Workspace handoff

Use for persistent task files. A question answered without creating files needs no folder.

1. Resolve the active workspace from the current session or explicit operator path, not a remembered installation. Read its instructions, inspect children, and identify the existing topic by its contents. Reuse it for follow-up. If two topics match, ask; for a genuinely new topic create one stable direct child such as `<workspace>/report-review/`.
2. A repository or Ansible workload already has a topic: honor `tbo-workspace-git` or, when enabled, `tbo-ansible`. Do not create a second generic directory. Keep inputs, drafts, output and evidence in the chosen topic. Check resolved paths; a symlink outside it is not a safe write destination.
3. Note which paths you create and why. At closeout distinguish deliverables and evidence from reproducible, task-owned scratch. Remove only the latter, by exact path after confirming identity and contents. Age, filename suffix, or an untracked status does not establish ownership. Leave ambiguous items in place and identify them in the handoff.
4. Return the retained paths and their purpose. Keep active by default. To archive, get approval for the specific source and destination; never overwrite. Select an unused destination beneath `<workspace>/_archive/` for an ordinary topic; verify contents and source absence. No periodic cleanup. Repository/worktree and cloud resource decisions belong to their respective owners; deleting a local folder is not cloud teardown.

## Verification

Sample: you created `report.md` and `render.tmp`; `notes.tmp` existed before you started. Read the report, remove only `render.tmp`, and verify both `report.md` and `notes.tmp` remain unchanged. Hand off the report, flag the unknown notes, and leave the directory active unless archival is approved.

[Source credit and license](references/NOTICE.md).
