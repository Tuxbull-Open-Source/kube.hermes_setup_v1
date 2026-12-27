# Using and reviewing skills

## Tutorial: edit a skill and protect your changes

Use **Hermes chat** to change what an installed skill tells the agent to do.
Use the **installer terminal** to compare that skill with the checkout before
replacing files. The Skill Manager is not a Markdown editor.

The two clips use the [offline rehearsal](../steering/TUI_TESTING.md). It starts
with a realistic local edit already in place. To follow along, run
`python3 -IB tests/skill_fixture.py` from a trusted checkout in a private test
terminal with Python 3.10 or newer. The `offline-demo` inventory cannot save or
apply changes, even though it uses the real **LIVE** planning screen.

### 1. Add a Git handover template and verify that the skill uses it

![Review the added handover rule and its template in the Skill Manager](images/skill-edit-files.gif)

[Static file comparison](images/skill-edit-files.png) · The clip shows the review after editing.

**Steps**

1. Decide what a useful handover should contain. Here a colleague needs the
   exact commit tested, checks run and remaining changes. To practise only the
   review, skip to step 4. To create the edit yourself, use a test profile with
   the skill installed, unlocked and [write approval](#skill-write-approval)
   enabled. Without approval, edits may take effect immediately.
2. In **Hermes chat**, ask:

   > Read `tbo-workspace-git`. Add this rule at the end of `SKILL.md`:
   > `For preview handovers, use [this template](references/handover.md).`
   > Create `references/handover.md` with the heading “Preview handover” and
   > three blank fields: Tested commit, Checks run, Remaining changes.
   > Stop if that file already exists. Preserve all existing safety rules.
   > Stage both edits for review. Do not run Git commands or publish anything.

3. Use `/skills pending`, then `/skills diff <id>` with the actual proposal ID.
   Expect one added rule and one new file. Choose **one**: `/skills approve <id>`
   or `/skills reject <id>`. Approval changes the installed copy, not the repository.
4. In the **offline rehearsal**, press **/**, type `workspace-git`, press **Enter**
   and then **D**. For a real comparison, run `./maintenance.sh skill manage` on
   the operator host for the matching default profile instead. Check the target.
5. Select `SKILL.md` and press **Enter**. In **Reference → Installed**, the
   added line links to the template. Press **Esc**, **Down**, then **Enter**
   to inspect `references/handover.md`. Verify all three fields. Press **Esc**
   and **Q** to leave without saving.
6. If you approved the actual change, open a fresh chat in that profile and ask:
   “Use the Git handover template. Show the empty fields without running commands
   or inventing results.” Check that the answer includes all three fields.

### 2. Protect the local handover rule before updating the skill

![Compare Reset and Update previews for the same Git handover without applying either plan](images/skill-edit-plan.gif)

[Static Reset preview](images/skill-edit-plan.png) · Neither option merges local edits.

**Steps**

1. Restart the offline rehearsal. Find `workspace-git` with **/** and **Enter**.
   Press **Space** to open its actions. In the main list **R** clears selections
   and **U** stages eligible updates across filters, so open the menu first.
2. Press **R** for Reset, then **S** to preview. Look for `Delete: references/handover.md`
   and `Overwrite: SKILL.md`. Reset would remove both the template and its link.
3. Press **Q** to discard. Restart the rehearsal, find the same skill and press
   **Space → U → S**. Update shows `Preserve local: references/handover.md`
   but still overwrites `SKILL.md`. The template survives without its instruction.
4. Press **Q** again. If you need both changes, **do not apply either plan**.
   Keep a reviewed copy of the complete skill and verify recovery coverage first.
   For reusable edits see [Contributing skills](#contributing-skills).

On a real gateway, **Y** saves the local plan. `./maintenance.sh skill apply`
separately confirms live changes. There is no automatic backup or rollback.

## First-install selections

**Never started the install:** `./maintenance.sh skill manage --initial` edits the
local selection offline. If selected files changed but the names still exist,
review the selection and save it again with **S**, then **Y**.

If the manager stops before opening with `Unknown or add-on-owned skill`, check
the `.skills.json` companion beside your configuration. A v0.6.x selection can
still name `tbo-markdown-pdf`, `tbo-skill-reviewer` or `tbo-memory-reviewer`.
For a new install only, keep the original companion under a different, unused
private filename in the same directory. Leave the configuration itself in place.
Reopen the manager, reselect any custom choices from the old list and verify the
saved selection. Do not edit the digest. To return to the original selection,
use the original checkout and matching companion together.

**Installation already started:** Resume with the original checkout, configuration
and selection. Do not move the companion or reset a receipt. For a running gateway
use [live comparison](CMD_MAINTENANCE.md#tbo-skill-manager) instead.

**Selection too large for first-install delivery:** The encoded bundle must be
under 120,000 characters. Both specialist defaults fit, but selecting all 19
available skills exceeds the limit for either specialist in v0.7.0. Leave an
optional skill such as `tbo-installer-testing` for later and save again. After
installation, review a separate live plan to add it. The Ansible option is separate.

## Publishing Markdown reports

Both specialist defaults use [`tbo-document-publishing`](../examples/skills/tbo-document-publishing/SKILL.md)
for editorial review and Markdown preparation. See the [illustrated revision checks](../examples/skills/tbo-document-publishing/references/illustrated-revisions.md)
for stable numbering and visual acceptance. The native `pdf` skill owns PDF operations.
The installer does not install Python dependencies or enable missing native skills.
For integration tests set `PDF_CREATE` to the trusted native `pdf_create.py` path.

Existing profiles are not changed. Before fresh installation reselect saved choices
that still name `tbo-markdown-pdf`. Resume interrupted installs with their original
checkout. For a manual migration preserve local edits, verify native PDF availability
and the new workflow, then retire the previous skill with explicit permission.

## Delivery and updates

| Source | When files appear | What happens after an edit or deletion |
| --- | --- | --- |
| [Specialist starters](../README.md#starter-skills) | Once on first install. Stock selects no specialist skills. | Completed installs preserve edits and deletions. Only a pending starter transaction requires the original selection and bundle to resume. |
| [Ansible option](MANUAL_ANSIBLE.md#runtime-contract) | Independently of the starter, when enabled. | Bootstrap preserves edits but can recreate missing managed templates, including the Ansible skill. Disabling it does not uninstall files. |
| [Optional catalog](../post-setup/skills/README.md#install-a-catalog-skill) | Explicit selection at first install, confirmed live apply, or manual installation. | No automatic updates or repairs. Check ownership and preserve local edits before replacing or removing files. |

Use the [TBO Skill Manager](CMD_MAINTENANCE.md#tbo-skill-manager) for the default profile.
For a named profile use the manual instructions instead. Never
reset the starter receipt to obtain a newer copy. For release history see the
[changelog](../CHANGELOG.md).

## Skill write approval

The installer defaults **`skills_write_approval: true`**, including when a legacy
saved configuration omits the field. This deliberately differs from upstream
v1.0.2's default `skills.write_approval: false`. Existing explicit `false` is honored.

For a **fresh** installation use interactive setup or provide the
[required configuration and mode-specific answers](CMD_CONFIGURE.md#configure-inputs-and-desired-state).
The following **update** assumes a complete saved configuration. Review the
selected target and proposed changes before approving installation:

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

## Contributing skills

Before pushing a contribution, follow the [offline checks and review checklist](SKILL_CONTRIBUTING.md).
The checker reads candidate source files, not installed profiles. It does not
run during installation or change the approval policy.

## Review pending changes

Both specialist starters offer [`/tbo-jourfix`](../examples/skills/tbo-jourfix/SKILL.md).
By default it reviews pending skill, USER and MEMORY operations together. For a
narrower request it identifies dependencies outside the agreed scope and reports
partial coverage. Before the first recommendation it checks the full inventory
within scope and the dependencies between requests.
Use local tool logs to locate sessions, never as a substitute for reading them.
Require full histories and previews for each decision. Isolate gaps and their
dependents; continue independent cases only. Unbounded gaps stop the review.
A skill guides the agent; it does not
enforce a server-side gate or guarantee history retention.

Use the [routing guide](../examples/skills/tbo-jourfix/references/routing.md)
to separate reusable outcomes from site instructions. Preserve private procedures
in an approved local runbook and verify them before retiring old references.
Compare whole trees including draft conflicts. A merge does not update a live profile.

Normally, choose one decision at a time. For an agreed group, Jourfix can provide
one ordered list of separate commands after checking their combined effect.
You run the native approval or rejection commands. There is no bulk approval.
For example, if you agree to accept one request and defer another, only the
first gets a command. A new request is outside that decision. If the destination
changed before handoff, review the affected request again. If a command times
out, check its recorded outcome and the destination before considering any retry.
The skill checks results on continuation. It does not change policy, monitor
in the background, inspect other profiles or edit SOUL.

**Migration:** This replaces `tbo-skill-reviewer` and `tbo-memory-reviewer`
for fresh specialist defaults only. See [first-install selections](#first-install-selections)
if a saved selection names either retired reviewer.
Existing profiles are not migrated. Compare local customizations, install the
new skill and all references separately if desired, verify discovery and a
read-only review, then retire old copies only with explicit approval. Keep the
previous copies available for rollback.

## Git previews and shared checkouts

Both specialist starters include `tbo-workspace-git`. Ask it to compare the
commit in a preview with the current PR head. If they differ, the newer commit
has not been verified by that test. Updating a shared branch is a separate
operation: the [Git guide](../examples/skills/tbo-workspace-git/references/safe-previews.md)
explains when to stop instead of overwriting local work. No checkout, fetch or
test runs during skill installation.

## Linux operations (Systems Administrator only)

For slow logins, blocked tasks or a suspected virtual disk stall, compare
[latency and storage evidence](../examples/skills/tbo-linux-triage/references/latency-and-storage.md)
before assigning a cause.
For an unexplained outage, use `tbo-linux-triage` to reconstruct the
[host timeline](../examples/skills/tbo-linux-triage/references/host-outage-restart.md)
without attempting a repair. An enabled watchdog alone cannot explain a reset.
For repeated [SSH prompts](../examples/skills/tbo-linux-triage/references/ssh-authentication.md),
locate the prompting host. For [missing mail](../examples/skills/tbo-linux-triage/references/mail-delivery.md),
separate gateway acceptance from mailbox storage.
For unexpected sign-ins, use [SSO session evidence](../examples/skills/tbo-linux-triage/references/sso-sessions.md)
to distinguish application sessions, authorization grants and fresh authentication.

For planned work, `tbo-linux-change-safety` checks recovery coverage per system
and compares actual service behavior after a reboot with the agreed baseline.
Choose additional checks for
[resolver overrides](../examples/skills/tbo-linux-change-safety/references/resolver-overrides.md),
[OIDC sign-in](../examples/skills/tbo-linux-change-safety/references/oidc-client-preflight.md),
[log delivery](../examples/skills/tbo-linux-change-safety/references/log-forwarder-rollout.md) or
[desktop triggers](../examples/skills/tbo-linux-change-safety/references/desktop-session-hooks.md).
These guides run no commands at installation and grant no operational access.

## Package verification skill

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
authorized scope. Signature checks must not be silently bypassed.

## Cross-component configuration skill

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

## Security standards verification skill

Both Systems Architect and Systems Administrator select
[`tbo-security-standards-verification`](../examples/skills/tbo-security-standards-verification/SKILL.md).

```text
/tbo-security-standards-verification
```

The skill separates binding obligations, adopted baselines and recommendations;
checks the exact reference edition/profile and applicability; and evaluates claim
accuracy separately from evidence of fulfillment. Missing evidence is not
silently treated as either a passed control or a demonstrated technical failure.

Scanner/SIEM mappings are assessed as claims. Technical
log/CVE validation remains a separate workflow; an alert is not proof of a
vulnerability, exploitation or a standards violation. This skill grants no access,
installs no tools, starts no scans and authorizes no remediation or certification.

## Backup and recovery verification skill

Only Systems Administrator selects
[`tbo-backup-recovery-verification`](../examples/skills/tbo-backup-recovery-verification/SKILL.md).

```text
/tbo-backup-recovery-verification
```

Check [asset coverage, retention and integrity](../examples/skills/tbo-backup-recovery-verification/references/recovery-coverage.md)
before planning a restore. Reconcile exclusions and protect historical points.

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

Seeding installs no backup tools, creates no schedules and runs no backups or restores.

## Ansible and temporary labs

The [Ansible skill](../examples/skills/tbo-ansible/SKILL.md) belongs to the
optional Ansible bootstrap, not the specialist profiles. Use the supplied
localhost example only after reviewing its inputs. For a customized inventory,
verify the actual host set and delegated tasks before a rollout. Disabling a
managed policy is not permission to delete previously provisioned assets.

Both specialist profiles include the
[temporary cloud lab guide](../examples/skills/tbo-hetzner-ansible-lab/SKILL.md).
The existing skill identifier is retained for compatibility; the checks are provider-neutral.
Start offline. A successful role test and a completed teardown are separate
results: an allocated primary IP may still incur charges after server deletion.
Neither skill grants remote access or permission to create or delete resources.
Existing customized skills are not overwritten by these template changes.

## Canonical Ansible role development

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

Previously installed example files are not automatically deleted. Tests verify guidance-only
packaging and preservation, not a live implementation of a derived role.

## Publishing a standalone role

Install the complete optional [Galaxy guide](../post-setup/skills/optional/tbo-ansible-galaxy-publishing/SKILL.md), including its
[identity checks](../post-setup/skills/optional/tbo-ansible-galaxy-publishing/references/publisher-identity-and-import-exceptions.md). It is not a starter skill.
Verify who can publish to the namespace and where the role comes from.
An import can succeed even when consumers cannot install the intended version.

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
