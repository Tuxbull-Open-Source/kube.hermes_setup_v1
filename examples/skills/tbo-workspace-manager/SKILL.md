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

No persistent files? No folder needed.

1. **Place.** Resolve the workspace from this session or the operator's path. Read its instructions. Reuse an existing topic by content; ask if ambiguous. For a new topic create one direct child, e.g. `<workspace>/report-review/`. Use `tbo-workspace-git` for repositories and `tbo-ansible` for Ansible workloads when enabled. Never duplicate their directories.
2. **Track.** Keep inputs, drafts, results and evidence together. Reject paths resolving outside the topic, including symlinks. Record what you create and why.
3. **Clean up.** Verify exact paths and contents. Remove only reproducible scratch created for this task. Age, extension and Git status do not prove ownership. Verify retained files and report their paths, purpose and any uncertain items.
4. **Keep active by default.** Archive ordinary topics only with approval for both paths. Use a vacant destination under `<workspace>/_archive/`; verify contents and source absence. Never schedule cleanup. Leave Git and cloud teardown to their owners.

## Verification

After removing your temporary render, confirm the report and pre-existing notes remain unchanged. Hand off the report and flag the notes.

[Source credit and license](references/NOTICE.md).
