# Optional skill installation guides

This directory contains instructions for installing useful skills into Hermes Agent
after the application has been deployed. The guides can be reviewed and then supplied
to the intended Hermes agent as installation prompts.

These are optional, manual post-setup steps. The installer does not execute these
files or install their referenced skill collections automatically.

## Local catalog

- [`tbo-ansible-galaxy-publishing`](optional/tbo-ansible-galaxy-publishing/SKILL.md) — Review publication of a standalone role, not a collection. Include [publisher identity and import exceptions](optional/tbo-ansible-galaxy-publishing/references/publisher-identity-and-import-exceptions.md).
- [`tbo-installer-testing`](optional/tbo-installer-testing/SKILL.md) — Select checks from the [scenario matrix](optional/tbo-installer-testing/references/scenario-matrix.md). Compare [delivery](optional/tbo-installer-testing/references/worked-example.md) and [recovery](optional/tbo-installer-testing/references/recovery-example.md) examples. Install the complete directory with all three references.
- [`tbo-tmux-team-shell`](optional/tbo-tmux-team-shell/SKILL.md) — Install the complete directory: [session wizard](optional/tbo-tmux-team-shell/references/session-wizard.md), [session setup](optional/tbo-tmux-team-shell/references/session-setup.md), [controls](optional/tbo-tmux-team-shell/references/controls.md), [manual](optional/tbo-tmux-team-shell/references/manual.md), [examples](optional/tbo-tmux-team-shell/references/examples.md), [guard procedure](optional/tbo-tmux-team-shell/references/helper.md) and [Python helper](optional/tbo-tmux-team-shell/scripts/team_shell.py). See the [walkthrough](../../docs/MANUAL_TEAM_SHELL.md).
- [`tbo-git-publication-safety`](optional/tbo-git-publication-safety/SKILL.md) — Review [publication checks](optional/tbo-git-publication-safety/references/publication-checks.md), [service evidence and retries](optional/tbo-git-publication-safety/references/reconciliation.md), [asset verification](optional/tbo-git-publication-safety/references/asset-verification.md) and [offline examples](optional/tbo-git-publication-safety/references/practice-cases.md). Install all four references with the skill.
- [`tbo-security-report-verification`](optional/tbo-security-report-verification/SKILL.md) — Check [coverage and counts](optional/tbo-security-report-verification/references/coverage-and-counts.md), [claims and delivery](optional/tbo-security-report-verification/references/claims-and-delivery.md) and [worked examples](optional/tbo-security-report-verification/references/worked-examples.md). Include all three references. No data collection or delivery is scheduled.
- [`tbo-documentation-workflow`](optional/tbo-documentation-workflow/SKILL.md) — Check [sources and versions](optional/tbo-documentation-workflow/references/sources-and-versions.md), [procedures and media](optional/tbo-documentation-workflow/references/procedures-and-media.md) and [reader comprehension](optional/tbo-documentation-workflow/references/reader-review.md). See the [worked examples](optional/tbo-documentation-workflow/references/worked-examples.md). Include all four references.
- [`tbo-skill-upstream-reviewer`](optional/tbo-skill-upstream-reviewer/SKILL.md) — Start read-only. See [comparison](optional/tbo-skill-upstream-reviewer/references/comparison.md), [privacy](optional/tbo-skill-upstream-reviewer/references/privacy.md), [review and approval](optional/tbo-skill-upstream-reviewer/references/review-and-approval.md) and [worked examples](optional/tbo-skill-upstream-reviewer/references/worked-examples.md). Include all four references. No automatic synchronization or publication.

## Install a catalog skill

These skills are not selected by default. The [TBO Skill Manager](../../docs/CMD_MAINTENANCE.md#tbo-skill-manager)
can add a catalog skill at first install or by confirmed apply to a running default profile.
To add one manually:

1. Review the chosen directory at a trusted commit. From the repository root run
   `python3 -I -B tests/check_skill_contributions.py post-setup/skills/optional`
   using a trusted checker. The default check alone excludes this catalog. See the [contribution checklist](../../docs/SKILL_CONTRIBUTING.md) and [skill QA](../../steering/SKILLS_QA.md).
2. Verify the intended active profile and its actual skill store. Check for an
   existing skill with the same name in any category. Stop on conflicts or
   uncertain ownership. Do not change another profile or disable review settings.
3. After approval, use the profile's supported skill installation or review
   process to add only the selected directory and its contents. For a profile
   that explicitly permits manual file installation, copy that directory as
   real files into a new `<skill-store>/<skill-name>/` without overwriting files.
   Do not copy the catalog itself. Direct file copies bypass native write review.
4. Verify the installed files against the reviewed source and confirm that the
   skill is listed by name in a fresh session. Loading it is not permission to
   publish. To remove it, confirm ownership and preserve edits before requesting
   removal of that specific skill.

## Available guides

| Guide | Purpose |
| --- | --- |
| [Matt Pocock skills](matt-pocock-setup.md) | Install the skills from `mattpocock/skills` using the skills CLI, with real-file copies and collision handling that preserves existing skills. |

## Before using a guide

- Review the referenced repository and instructions before allowing installation.
- Verify the destination agent's actual `HERMES_HOME`, active profile and skill store.
  Paths stated in a guide are environment assumptions, not universal defaults.
- Check the required tools and network access in that agent's environment.
- Preserve existing skills and category contents. Do not overwrite conflicting files
  or introduce symlinks when the guide requires real-file copies.
- After installation, verify the installed skills and review any skipped items.

External skill collections may change independently of this
installer. Inclusion here is not a security review or a guarantee of compatibility.
