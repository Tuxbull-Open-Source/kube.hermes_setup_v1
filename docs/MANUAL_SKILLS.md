# Skill write approval (MS1)

The installer defaults **`skills_write_approval: true`**, including when a legacy
saved configuration omits the field. This deliberately differs from upstream
v1.0.2's default `skills.write_approval: false`. Existing explicit `false` is honored.

Use the normal configure → install → doctor lifecycle:

```sh
HERMES_SETUP_SKILLS_WRITE_APPROVAL=true ./configure.sh --non-interactive
./install.sh
./doctor.sh
```

- Interactive answer: `yes` or `no`; Enter retains the displayed boolean.
- JSON: `{"skills_write_approval": true}` or `false` (actual booleans, not strings).
- ENV: `HERMES_SETUP_SKILLS_WRITE_APPROVAL=true` or `false`, exact lowercase.
  Empty ENV is ignored; `yes`, `False`, `0`, whitespace and string JSON booleans fail.
- Precedence remains interactive > nonempty supported ENV > supplied partial JSON >
  saved configuration > default. Configure saves the legacy default explicitly once;
  repeat configure with no changes is byte/mtime stable.

## Contributing starter skills

Before pushing a contribution, follow the [offline checks and review checklist](SKILL_CONTRIBUTING.md).
The checker reads candidate source files, not installed profiles. It does not
run during installation or change the approval policy.

## Guided review skill (v0.4.1)

Both Systems Architect and Systems Administrator starter selections include
[`tbo-skill-reviewer`](../examples/skills/tbo-skill-reviewer/SKILL.md). The supplied
skill is delivered unchanged during fresh installation; Stock Hermes remains empty.
This addition is not part of the already published v0.4.0 tag.

Invoke it in the agent chat after installation:

```text
/tbo-skill-reviewer
```

It inspects the active profile's actual pending queue and diffs, presents one
entry or related batch at a time, and suggests apply, revise or discard. Each
approval or rejection still requires the operator's decision. It does not enable
background monitoring, review another profile, or change the approval policy.

Existing installations are not reseeded by an installer update. Adding the skill
to an existing agent requires a separately requested profile-local installation;
do not reset the starter receipt or overwrite customized skills to obtain it.

## Reviewing skills and memory (Unreleased)

On fresh Systems Architect and Systems Administrator installations, use
`/tbo-skill-reviewer` to check whether a proposed rule would have changed the
original decision. It flags duplicate guidance and accounts for unrelated edits
before recommending that a mixed batch be discarded.

To review proposed changes to persistent facts or preferences, invoke
[`tbo-memory-reviewer`](../examples/skills/tbo-memory-reviewer/SKILL.md):

```text
/tbo-memory-reviewer
```

The memory reviewer summarizes what would be added, overwritten or lost.
It does not write memory or enable memory approvals. It needs read-only access
to the active profile's pending proposals and current entries. If the installed
Hermes version cannot provide them, it reports the limitation instead of
assuming there is nothing to review. Neither reviewer approves changes for you.
Stock Hermes and previously seeded installations receive no new files.

## Git previews and shared checkouts

Both specialist starters include `tbo-workspace-git`. Ask it to compare the
commit in a preview with the current PR head. If they differ, the newer commit
has not been verified by that test. Updating a shared branch is a separate
operation: the [Git guide](../examples/skills/tbo-workspace-git/references/safe-previews.md)
explains when to stop instead of overwriting local work. No checkout, fetch or
test runs during skill installation. Existing installations are not reseeded.

## Linux operations (Systems Administrator only)

For an unexplained outage, use `tbo-linux-triage` to reconstruct the
[host timeline](../examples/skills/tbo-linux-triage/references/host-outage-restart.md)
without attempting a repair. An enabled watchdog alone cannot explain a reset.

For planned work, `tbo-linux-change-safety` checks recovery coverage per system
and compares actual service behavior after a reboot with the agreed baseline.
Choose additional checks for
[OIDC sign-in](../examples/skills/tbo-linux-change-safety/references/oidc-client-preflight.md),
[log delivery](../examples/skills/tbo-linux-change-safety/references/log-forwarder-rollout.md) or
[desktop triggers](../examples/skills/tbo-linux-change-safety/references/desktop-session-hooks.md).
These guides run no commands at installation and grant no operational access.
Existing installations are not reseeded.

## Package verification skill (v0.4.1)

Both specialist starters also select
[`tbo-linux-package-verification`](../examples/skills/tbo-linux-package-verification/SKILL.md).
It distinguishes official publication, target-local availability, dependency
resolution and trusted provenance, with APT and DNF/RPM inspection paths.

```text
/tbo-linux-package-verification
```

This is guidance, not an automatic package audit or an installation permission.
Seeding installs no tools and performs no package-manager operations. Metadata
refreshes, downloads, repository/key changes and installations require separately
authorized scope. Signature checks must not be silently bypassed. The skill is
first-install-only, absent from Stock, and not in the published v0.4.0 tag.

## Cross-component configuration skill (v0.4.1)

Only Systems Architect selects
[`tbo-cross-component-configuration`](../examples/skills/tbo-cross-component-configuration/SKILL.md).
Use it when settings in multiple components must jointly meet a requirement or
when their interaction causes a problem:

```text
/tbo-cross-component-configuration
```

The procedure maps observable intent to effective, version-specific settings and
required relationships, not merely equal values. It covers precedence, activation,
timeouts, upload limits, retries, retention, authentication, transition risks and
end-to-end verification. Its output is a design/change plan, not authorization to
modify services or external providers. No tools are installed by seeding.

Delivery is first-install-only and preserves later edits and intentional deletions.
Administrator, Stock and existing deployments receive no new skill from this
change. This addition is not part of the published v0.4.0 tag.

## Security standards verification skill (v0.4.1)

Both Systems Architect and Systems Administrator select
[`tbo-security-standards-verification`](../examples/skills/tbo-security-standards-verification/SKILL.md).

```text
/tbo-security-standards-verification
```

The skill separates binding obligations, adopted baselines and recommendations;
checks the exact reference edition/profile and applicability; and evaluates claim
accuracy separately from evidence of fulfillment. Missing evidence is not
silently treated as either a passed control or a demonstrated technical failure.

Scanner/SIEM mappings, including Wazuh findings, are assessed as claims. Technical
log/CVE validation remains a separate workflow; an alert is not proof of a
vulnerability, exploitation or a standards violation. This skill grants no access,
installs no tools, starts no scans and authorizes no remediation or certification.

Delivery is first-install-only, with operator edits and intentional deletions
preserved. Stock and existing deployments are unchanged; the published v0.4.0
tag does not include this addition.

## Backup and recovery verification skill (v0.4.1)

Only Systems Administrator selects
[`tbo-backup-recovery-verification`](../examples/skills/tbo-backup-recovery-verification/SKILL.md).

```text
/tbo-backup-recovery-verification
```

This product-independent procedure evaluates recovery scope, dependencies,
consistency, concrete recovery points, appropriate restore checks and functional
results. It distinguishes configured, present, readable/checked, restored and
functionally confirmed evidence without treating job success as proof of recovery.

It reuses the established authorization and change-safety workflow rather than
adding another approval gate. Necessary in-scope steps proceed without repeated
confirmation; only materially expanded scope, risk or side effects require a new
decision. A metadata-only mandate or missing recovery objective does not block
useful authorized checks. Technical recovery evidence remains separate from
root-cause analysis and compliance judgments.

The skill is now part of the Administrator starter selection, not a separate
optional installer switch. Seeding installs no backup tools, creates no schedules
and runs no backups or restores. Architect and Stock are unchanged. Delivery is
first-install-only, preserves operator edits/deletions and does not update existing
deployments. This addition is not part of the published v0.4.0 tag.

## Ansible and temporary labs

The [Ansible skill](../examples/skills/tbo-ansible/SKILL.md) belongs to the
optional Ansible bootstrap, not the specialist profiles. Use the supplied
localhost example only after reviewing its inputs. For a customized inventory,
verify the actual host set and delegated tasks before a rollout. Disabling a
managed policy is not permission to delete previously provisioned assets.

Both specialist profiles include the
[Hetzner lab guide](../examples/skills/tbo-hetzner-ansible-lab/SKILL.md).
Start offline. A successful role test and a completed teardown are separate
results: an allocated primary IP may still incur charges after server deletion.
Neither skill grants remote access or permission to create or delete resources.
Existing customized skills are not overwritten by these template changes.

## Canonical Ansible role development (v0.4.2)

Both specialist starters retain `tbo-ansible-role-template`, now a guidance-only
skill. The role template lives exclusively at
[Tuxbull-Open-Source/ansible.template](https://github.com/Tuxbull-Open-Source/ansible.template),
not inside the skill bundle. No template download or role creation runs at seeding.

The agent inspects a recorded upstream revision, maps target-system/application
requirements to the template, develops and tests under
`<workspace>/ansible/roles/<RoleName>`, then transfers reviewed source and tests to
the agreed final repository. Protected dispatcher files stay aligned with upstream;
local edits belong in application tasks, variables, handlers and supporting files.
RoleName must match actual consumer calls. Existing work and destination Git
metadata are preserved; publication remains separate from local development.

This correction is not in v0.4.1. Existing agents are not reseeded, and previously
installed example files are not automatically deleted. Tests verify guidance-only
packaging and preservation, not a live implementation of a derived role.

## Managed ownership and enforcement

The installer writes `skills.write_approval` to its immutable managed policy, not
the user's home configuration. Normal install recognizes the reviewed old policy,
shows the difference and uses concurrency-guarded reconciliation. No special CLI
flag, direct live file edit, skill replacement or credential read is required.
Authentication, user skills, installed extras, provider state and the home PVC are retained.
Any simultaneously pending addon revision must pass read-only dependency preflight
before the single rollout; a mismatch stops before resource writes.

The native command **`hermes config set skills.write_approval true`** is valid and
was executed in an isolated v1.0.2 image fixture. It changes the writable home
configuration. Here the managed policy has higher precedence, so use configure /
install to change the effective setting; editing the home key (or a runtime slash
toggle) cannot override an installer-owned value. No full configuration dump is
needed to verify the boolean.

The native `skill_manage` tool really enforces this key: with managed true and home
false, a create was **staged under `pending/skills`**, returned `staged: true`, and
created no live skill. With explicit managed false, the same native operation
created the fixture skill. Existing skills were not modified. Review through
`/skills pending`, `/skills diff`, `/skills approve`, `/skills reject`.

**Important limitation:** this is not filesystem access control. Upstream v1.0.2
applies the gate to `skill_manage`, not arbitrary terminal or generic file-tool
writes. Its gate import/config failure path can fail open. Do not describe this
as preventing every possible way an agent can edit a skill. Installer seed creation
is explicit initialization, not an agent skill_manage operation, and remains
create-only independently of this runtime setting.

Sources: [official configuration reference](https://hermes-agent.nousresearch.com/docs/user-guide/configuration#write-approval-for-skill-writes),
[v1.0.2 skill_manager_tool.py](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/tools/skill_manager_tool.py),
[v1.0.2 write_approval.py](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/approval/write_approval.py).

## Validation and live status

`python3 -B tests/skills_approval_smoke.py` uses the extracted pinned image and
proot in `.qa/` with an empty disposable home. It executes the native CLI, managed
precedence and actual skill_manage staging/create paths; credential opens are
blocked during the gate probe. Unit/configuration and isolated API tests cover
booleans, precedence, defaulting, policy changes and no-write repeats separately.

See [maintenance validation](CMD_MAINTENANCE.md#validation-and-remaining-acceptance)
for current single-PVC recovery evidence. Earlier deployments: see
[guide](../archive/bevore_v0.3.0_deployment.md).
