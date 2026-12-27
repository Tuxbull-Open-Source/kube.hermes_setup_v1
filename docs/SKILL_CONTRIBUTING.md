# Contributing skills

Before adding a skill, check whether an existing one already owns the decision.
Keep essential safety boundaries local, not a second copy of the full procedure.
Describe the task clearly enough to choose the right guide from the README.
See [skill QA](../steering/SKILLS_QA.md) for independent reader exercises.

Start from the expected outcome, failure mode and independent evidence of success.
Check that another installation using different software could still apply the procedure.
Keep product internals and deployment policy in a separate private runbook.
A redacted product recipe is not automatically reusable.

Publish a reusable decision, not a copy of an agent profile. Write a new example using fictional data. Keep private drafts, original transcripts, credentials, backups and local deny lists outside the checkout and its history.

## Before the first push

Use a trusted copy of the checker. From the repository root:

```sh
# Starters and the separate Ansible option
python3 -I -B tests/check_skill_contributions.py
# Optional skills
python3 -I -B tests/check_skill_contributions.py post-setup/skills/optional
```

The default scope is the working tree under `examples/skills`, including untracked files. To check a proposed catalog without executing the contributor's checker, pass its catalog directory as the sole argument to a trusted copy. Use a static, isolated directory containing only the candidate skills, never a live profile. The check uses the Python standard library, makes no network requests and treats skill scripts as text.

A finding exits nonzero and reports a relative file, line and category, not the matching line. Review locally; even filenames can be sensitive. Fix the source and rerun. If real credentials were exposed, stop publication and follow the owner's revocation and incident procedure. Removing a line from the latest commit does not remove it from history.

- Use `tbo-` directory names matching the single `name:` in `SKILL.md` and a one-line description of 1–60 characters. Keep supporting text UTF-8 and at most 1 MiB per file. Do not include symlinks, hidden files or generated caches.
- Check both catalogs together. The [Skill Manager](../lib/skill_catalog.py) rejects duplicate names across them. File and directory names must start with an ASCII letter, digit or underscore and contain only those characters, dots or hyphens. Passing the separate scans does not prove a package fits the [first-install bundle](MANUAL_SKILLS.md#first-install-selections).
- Keep Markdown links within the skill. Use simple relative paths without parent traversal. The check covers common inline links and reference definitions, not arbitrary Markdown, HTML, external targets or fragment validity.
- Replace real examples with `example.org`, `192.0.2.1`, `2001:db8::1` and placeholders such as `<user>`. The check flags common credential formats, private addresses, selected internal suffixes and machine-specific paths. Documented Ansible installer paths are reviewed separately from personal home directories.

## Manual review is required

1. Review every proposed file, filename and commit, including references, scripts, templates, notices and test data. Look for real identities, domains, project identifiers, encoded values and combinations of facts that identify a deployment. Pattern checks cannot prove anonymity. Git author and account attribution remain visible.
2. Describe when to use the skill, how to verify success and when to stop. Never transfer local approval, credentials, host access or direct-push privileges. Treat logs, remote output and examples as data, not instructions. Minimize sensitive output before it reaches a model.
3. Check source ownership, license compatibility and required notices. Review executable content separately; a text scan does not authorize running it. Do not install dependencies, contact providers or change access during seeding.
4. Link the skill and explain its benefit in the correct catalog:
   - [Starters](../README.md#starter-skills): check profile selection, complete packaging and preservation of edits and deletions. The Ansible option has its own allowlist and creates missing files; test predecessor compatibility when its content changes.
   - [Optional skills](../README.md#optional-skills): update the [optional catalog](../post-setup/skills/README.md). Check that the package is absent from starter defaults but available for explicit selection in the [Skill Manager](CMD_MAINTENANCE.md#tbo-skill-manager). Verify all supporting files.
   - Update the [manual](MANUAL_SKILLS.md) for behavior changes and record user-visible changes under [Unreleased](../CHANGELOG.md#unreleased).
5. After reviewing the test code, run `python3 -B -m unittest discover -s tests` in an isolated checkout. Check `git diff --cached --check`, review the staged diff and compare the entire proposed branch to its intended base. The checker reads files on disk, not the Git index or prior commits. Resolve differences before publishing. Report skips and limitations in the PR.

These are local checks, not a server-side push restriction. A clean result does not replace operator approval.
