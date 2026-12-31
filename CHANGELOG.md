# Changelog

## Unreleased

## v0.9.4 — Team Shell: Observe reads along

[Team Shell 0.7.1](docs/MANUAL_TEAM_SHELL.md) replaces 0.6.6. (#69)

- **Observe works in the shared session.** You open it, log in and say ready as in every mode. Then you type while Hermes reads along after every finished command, names errors, answers questions and writes documentation on request. The guard refuses any input from Hermes. Before, Observe was chat advice without a session.
- **Manual Enter is removed.** Debug, Teaching and Observe remain. To press Enter yourself, use Observe. `#mode-hermes manual` and `#manual-hermes` no longer exist.
- **More direct start.** Name mode, host and task in the first message, and Hermes sends the join command without asking again.
- **New manual.** Rewritten along the real sequence, with an example for each mode, troubleshooting and limits. The animated illustrations are gone. The printable [German](docs/TEAM_SHELL_DE.pdf) and [English](docs/TEAM_SHELL_EN.pdf) sheets are updated.

**Upgrading:** close all Team Shell sessions first. Older registers stay readable. Older versions cannot read a session used in Observe with 0.7.1. If you have not set the [input lock](post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md#input-lock) yet, do it once.

## v0.9.3 — Hermes 1.1.2 support

- **Hermes 1.1.2 support.** The Skill Manager offers Install, Update, Reset, Remove and lock changes again on Hermes 1.1.2. Before, it listed the skills read-only with “Curator lock status unavailable”. Persona capture and import recognize 1.1.2 as well. 1.0.8 and 1.1.1 stay supported; mixed or unknown builds are still refused. This does not upgrade the running gateway. (#68)

## v0.9.2 — Team Shell: clearer start, autonomous reads

[Team Shell 0.6.6](docs/MANUAL_TEAM_SHELL.md) replaces 0.6.2:

- **Clearer start.** The shared session always runs in the webapp terminal; the question about the meeting point is gone. The join message lists the login as its own step with `ssh USER@HOST`. If you say “ready” too early, log in in the same window instead of starting over. (#67)
- **Cleans up by itself.** Records without a running tmux process no longer block anything and are cleared with the next reservation, also after a pod restart. A terminal that is still open is named before you log in. (#67)
- **Debug and Teaching read without asking, also with `sudo`,** for example `sudo journalctl`. `nginx -t` runs without a question as well. Changes, other users and shells still need a yes. (#67)
- **Approvals to click.** Hermes shows the exact line with Yes and No. The guard accepts each yes only for the line it has just refused, and once. Before, a model could mark later lines as approved without asking. (#66, #67)
- **Better protected content.** Known secret files such as `/etc/shadow`, private keys or `.env` need a yes, with or without `sudo`. The list is not complete. Output from before a new handoff, such as your login command, can no longer be read. (#67)
- **Straighter repairs.** Hermes stops searching once the cause is clear and repeats the failed operation after a repair. (#66)
- The manual and the printable [German](docs/TEAM_SHELL_DE.pdf) and [English](docs/TEAM_SHELL_EN.pdf) sheets are updated.

**After installing or upgrading, set the [input lock](post-setup/skills/optional/tbo-tmux-team-shell/references/helper.md#input-lock) once.** The guard reports if it is missing. Close all sessions before upgrading; versions before 0.6.3 cannot read entries used by newer ones.

## v0.9.1 — Simpler Team Shell

- [Team Shell 0.6.2](docs/MANUAL_TEAM_SHELL.md): set the time before automatic Enter with `#wait-hermes` (1–30 seconds, default 2), like the typing speed with `#speed-hermes`. The guard keeps both for the session, also after Stop.

- Team Shell 0.6.1: start in four steps, with one “ready” as handoff. Fewer and shorter guard calls, so that smaller models can follow them: `reserve` returns the operator's join command, `handoff` replaces four steps, `type` needs only the line, `submit` only the claim, and `read` waits for the prompt. Refusals explain the correct call. After two refusals Hermes stops instead of typing around the guard. After each handoff the guard accepts only the host, user and system check first. Close all sessions before upgrading. (#64)

- Team Shell: update the printable [German](docs/TEAM_SHELL_DE.pdf) and [English](docs/TEAM_SHELL_EN.pdf) sheets. They now cover the emergency brake, `#stop-hermes all`, approval of individual lines and the supported SSH prompt, the shorter start and both pace settings. `docs/team_shell_sheets.py` renders them. (#63, #64)

## v0.9.0 — Persona imports, Team Shell and Hermes 1.1.1 compatibility

- [Persona Manager](docs/CMD_MAINTENANCE.md#persona-manager): browse snapshots in the Skill Manager layout, sort with **O** and keep the selected file across navigation and resizing. Import review shows version and activation differences, flags missing components and requires a private diff before replacing a skill. Snapshots remain unencrypted. (#56)

- Native adapters recognize the verified Hermes 1.1.1 build alongside 1.0.8 for Persona capture and import, skill locks and Stock operations. Mixed or unknown native module sets are rejected. This does not upgrade the running gateway. (#55)

- [Team Shell 0.6.0](docs/MANUAL_TEAM_SHELL.md), an optional skill for sharing a Linux terminal with Hermes. (#49–#52, #57)
  - Choose **Debug**, **Teaching**, **Observe** or **Manual Enter**. Log in privately, then hand over the keyboard. Observe is advice only.
  - The guard enforces the agreed mode and submits only diagnostics it recognizes. Anything else needs your approval of the exact line. Lines that Bash history expansion would rewrite are refused. Recognition catches slips; it is not a sandbox.
  - Hermes reads output only from the last guarded command onwards. Obvious secret values are masked.
  - Long output, a dead reservation or a replaced gateway pod no longer block the session register permanently. Refusals carry a reason code.
  - Over SSH only ordinary Bash prompts ending in `$` are supported.
  - It is not selected by default.

- [Galaxy role publishing](post-setup/skills/optional/tbo-ansible-galaxy-publishing/SKILL.md): verify namespace authority and download source separately from import success. (#59)

- [Jourfix](examples/skills/tbo-jourfix/SKILL.md): separate chat decisions from native approvals and check deferred or uncertain outcomes. (#58)

- Guides: refreshed Skill Manager and setup illustrations, consolidated installation, maintenance and verification guides, separate Team Shell and Persona Manager tutorials, printable Team Shell sheets in German and English, and a [Context7 MCP setup prompt](post-setup/mcp/context7.md). (#48, #53, #54, #60, #61)

**Before changing Team Shell versions:** close all sessions, including detached or retained ones, and verify that the inventory is empty. Older guards cannot read entries used by newer ones.

## v0.8.0 — Installer navigation and Python compatibility

- The four installer launchers prefer a compatible `python3`, then look for
  versioned interpreters from 3.14 down to 3.10. Set `HERMES_SETUP_PYTHON`
  to override discovery. An invalid override stops before dispatch. Doctor
  reports the interpreter used. No system Python changes are required. (#45)
- The Skill Manager separates actions from status, shows Update and Reset
  effects per file and puts destructive changes first in plan previews.
  Press `?` after a bulk update to see skipped packages. Folding a lock group
  does not remove it from the plan. Saving a plan still does not apply it. (#46)
- **Keyboard changes:** Esc goes back or cancels an input. In the interactive
  configuration review, select Save configuration and press `S`. In persona
  actions use `C` for copy or `X` for delete. Enter alone does not confirm them.
- Contributors can test the real terminal UI offline with synthetic inventory
  and tmux. tmux is not required for normal installer use. (#44)

## v0.7.2 — Skill Manager and portable personas

- Browse default-profile skills by source, status, usage or lock state. Inspect
  file differences before saving a plan. `skill manage --demo` is removed;
  `--initial` edits a real first-install selection.
- Update keeps local-only files; Reset removes them. Both overwrite local
  edits to reference files. Stock Update and Reset require a verified Hermes
  v1.0.8 adapter and a separate single-package plan. Curator locks do not
  prevent filesystem writes or image updates.
- Export, inspect, compare and selectively import a persona. Migration and
  Clone transfer portable content, not the technical installation. Snapshots
  are unencrypted. Import saves a private pre-import copy, offers an isolated
  reconstruction check and requires downtime for confirmed writes.
- Block registered Hub changes and hidden package files during import review,
  before stopping the gateway. Other eligible selections can still proceed.
- Upgrade the installer checkout only. Recreate older live plans before Apply.
  Check access and a current Velero recovery point before changing live data.
  See the [operator guide](docs/CMD_MAINTENANCE.md) and [qualification limits](steering/MS7_QA.md#recorded-evidence).

## v0.7.1 — Doctor compatibility for Ansible bootstrap revisions

- Doctor now warns instead of failing when a gateway still mounts an exact
  reviewed Ansible bootstrap revision, including v0.6.1. Unknown or modified
  policies and unexpected mounts still block runtime probes.

## v0.7.0 — Large home backups and specialist starter skills

**Backups and recovery:** The inventory limit rises from 100,000 to 1,000,000
entries. Before stopping a running gateway, offline backup checks the home
inventory and estimates staging space with a temporary read-only helper.
Capture errors now distinguish local failures from submitted Velero requests.
The exact v0.6.1 Ansible bootstrap policy is accepted again; modified content
is still rejected.

Check node capacity and quotas for the 4 GiB helper memory limit. Use v0.7.0
or later to restore archives above 100,000 entries. See the
[maintenance manual](docs/CMD_MAINTENANCE.md#diagnosing-backup-failures).

**Fresh installations:** Systems Architect and Systems Administrator now share
reporting guidance: lead with results, identify the affected component and link
verified upstream fixes. Stock Hermes still starts without specialist skills.

- `tbo-jourfix` replaces `tbo-skill-reviewer` and `tbo-memory-reviewer`. Review
  both queues together or limit the scope explicitly. Check full session histories,
  reconcile delegated evidence by message ID and verify the proposed sequence
  before handing over separate approval commands. Keep new requests separate.
- `tbo-document-publishing` replaces `tbo-markdown-pdf`. Prepare Markdown and
  review illustrated revisions, then use the native `pdf` skill for rendering.
- Administrator guides cover Linux latency, storage, SSH, mail, SSO and resolver
  issues. Separate diagnosis from changes and verify recovery coverage independently.
- Improve DNF transaction checks, reversible Ansible tests, role lifecycle decisions,
  Git previews and skill mirroring. Keep site-specific procedures in local runbooks.

**Existing installations:** No automatic migration, removal or change to approval
settings. Preserve local customizations before replacing any skills. See
[first-install selections](docs/MANUAL_SKILLS.md#first-install-selections) for
retired names, interrupted installations and the specialist bundle size limit.

## v0.6.1 — Login recovery

- Restore compatible installer backups taken with session-token access enabled using only the
  primary login. Validate the archived configuration first, then verify the token-free policy,
  stopped gateway and saved settings before resuming. No old token is restored or new token issued.
  The existing destructive restore confirmation and other recovery limitations still apply.
- **Native login change:** restore keeps the username, issues a new random password and signing key,
  and displays the password once on a private terminal. No extra prompt or CLI flag. OIDC login
  stays with the identity provider. Protect older archives: they may still contain historical keys.

## v0.6.0 — TBO Skill Manager

**Lab use only.** Choose a starter in `./configure.sh`, refine it with
`./maintenance.sh skill manage`, then run `./install.sh`. Optional catalog skills
are opt-in. The Ansible bootstrap remains separate. New installations require
session-token access to be off, including when reusing saved settings.

- Try `./maintenance.sh skill manage --demo` without credentials or a cluster.
- Compare default-profile files, review local changes and save a local plan.
  `./maintenance.sh skill apply` confirms the target and actions before writing.
  No automatic refresh, backup, rollback or gateway restart.
- Verify Velero coverage before replacing or removing directories. An interrupted
  batch may be partial. Inspect the result before clearing the plan. See the
  [operator instructions](docs/CMD_MAINTENANCE.md#tbo-skill-manager).
- The [v0.5.1 recovery limitations](#v051--skills-and-recovery-checks) still apply.
  This release does not include the separate recovery-integrity changes.
- Added the repository MIT license; third-party notices still apply.

## v0.5.1 — Skills and recovery checks

**Lab use only.** A successful backup is not proof of recoverability. With some
older SSH bootstrap policies, backup capture can accept a configuration that
restore preflight rejects. Upgrade checks do not enforce every backup check.
Keep a known recoverable copy and verify recovery on an isolated target before
relying on a backup. Automated restore still rejects token-enabled backups.

### Skills and documentation

- Document the experimental Claude subscription setup after deployment (#23).
  The installer does not change the selected model.
- Clarify skill delivery, separate the two contribution checks and document
  cross-skill review scenarios. Limit the Ansible manual's example to the
  reviewed local inventory and localhost.
- Shorten optional guides and separate local draft approval from Git staging
  (#21). Simplify workspace handoff and pending skill and memory reviews for
  new specialist installations (#22).
- Separate Ansible execution, Linux change approval and recovery verification
  (#24). Recognize the exact pre-consolidation Ansible bootstrap policy during
  configuration checks and restore preflight. Existing skill edits are retained.

- Add an optional upstream skill reviewer for comparing installed guidance,
  protecting private information and preparing a contribution for approval.

- Add an optional technical documentation workflow for authors, editors and
  independent readers. No changes to automatic installation.

- Add an optional security report verification skill with coverage checks,
  evidence limits and worked examples. No automatic installation or collection.

- Add an optional Git publication guide covering outgoing history, review and
  merge verification, CI evidence, safe retries and risk-based release asset checks.

- Add an optional installer testing skill with a risk-based scenario matrix,
  delivery and recovery examples, retry decisions and a handoff template. No changes to automatic installation.

- Add an optional standalone Ansible Galaxy role publishing guide and check
  the manual skill catalog in the offline test suite. Starter profiles are unchanged.

- Add offline privacy, portability and local link checks for starter skill
  contributions, plus a manual review checklist. No change to skill delivery.

- Document pinned Git previews and fast-forward updates that protect local work
  for the Systems Architect and Systems Administrator starters.

- Clarify Ansible inventory and rollout checks, Hetzner lab verification and
  cleanup. Restore the README skill links and group them by profile and option.
  Keep the previous Ansible bootstrap compatible with configuration verification
  and restore using its exact content digest.

- Add outage, reboot, sign-in, log delivery and desktop session checks to the Systems Administrator starter.

- Add read-only memory review and improve review of duplicate rules and mixed
  skill proposals for fresh Systems Architect and Systems Administrator installs.

- Add a screenshot of the color-coded `configure.sh` menu to the README quickstart.

### Backup and restore

- Verify managed ConfigMap contents and file projections during backup capture
  and restore preflight. Nonstandard file selections or mounts require review
  before a backup can be accepted for recovery.

## v0.5.0 — Private session tokens and setup guidance

- Show field lifecycle labels and colors in the setup menu and suggest the next commands after saving.
  Interactive checks distinguish absent, owned and uncertain targets. Noninteractive configuration stays offline.
- Add opt-in session tokens alongside native or OIDC login for trusted LAN/VPN use only.
  Missing and false keep the original policy. See [older installations and recovery limits](docs/CMD_MAINTENANCE.md#private-session-tokens).
- Display the active credential only through `maintenance.sh session-token show` with private-terminal
  confirmation. Enabling or rotating no longer prints the token automatically. `show` is read-only;
  `rotate` and `disable` restart the gateway. The primary login remains configured.
- Check the exact expected authentication providers in readiness and doctor. A mounted immutable Secret
  supplies the credential; normal upgrades preserve the active reference.
- **Before enabling:** install the base first and keep a verified token-off backup. Token Secrets are
  excluded from installer backups, and automated restore rejects token-enabled archives. A deleted
  namespace requires a fresh install or recovery, not an upgrade plan.

## v0.4.3 — Grouped installer release commands — 2026-12-16

- Group installer source commands under `maintenance.sh release`: use `release check`
  and `release switch [--release TAG]`. The old flat commands still work as aliases.
- Release checks and switches still affect only the installer source, not the
  deployed Hermes application.

## v0.4.2 — Canonical Ansible role guidance — 2026-12-15

- Replace the bundled example role in `tbo-ansible-role-template` with guidance
  for the canonical `Tuxbull-Open-Source/ansible.template` repository. Ship no
  role template code and perform no automatic template download during seeding.
- Map system/application requirements into platform task selection, variables,
  handlers and acceptance tests; develop under `<workspace>/ansible/roles/<RoleName>`,
  remove template demo tasks/variables/handlers before new-role implementation,
  preserve the protected upstream dispatcher and transfer reviewed work to the
  final repository only within publication authorization.
- Keep both specialist selections and first-install-only delivery unchanged.
  Existing installed skills and old example files are not automatically removed.
  Replace the obsolete local demo-dispatch test with guidance-only bundle and
  delivery/preservation checks; no new live derived-role QA is claimed.
- Validation: 372 tests executed with one optional PDF-toolchain skip; Ruff,
  shell syntax, documentation link targets and whitespace checks passed.
  Runtime implementation, image selections and dependency pins are unchanged.

## v0.4.1 — Specialist starter skills — 2026-12-15

- List seeded skills with brief descriptions directly in the README feature table,
  grouped by shared, Architect-only, Administrator-only and Ansible-option scope.
- Validation: 371 tests executed with one optional PDF-toolchain skip; Ruff,
  shell syntax and whitespace checks passed.

- Add `tbo-backup-recovery-verification` to the Administrator starter only: a
  product-independent recovery evidence workflow that reuses existing authorization,
  continues useful in-scope checks and avoids repeated per-step approval requests.
  No backup tooling, schedules or operational jobs are installed or started.

- Seed `tbo-security-standards-verification` in both specialist starters. Verify
  reference version, authority, applicability and evidence independently; treat
  scanner/SIEM compliance mappings as claims rather than confirmed violations.
  No automatic scans, remediation, access grants or certification claims.

- Add `tbo-cross-component-configuration` to the Architect starter only: map
  observable intent to version-specific effective settings, required relationships,
  safe transitions and end-to-end verification across components. Examples cover
  timeouts, uploads, retries, retention and authentication. Analysis does not
  authorize service changes; Administrator and Stock selections are unchanged.

- Seed `tbo-linux-package-verification` in both specialist starters: APT and
  DNF/RPM publication, local availability, transaction-preview and provenance
  checks. No automatic installs, metadata refreshes, repository/key changes or
  signature bypasses; existing installations remain untouched.

- Add the operator-supplied `tbo-skill-reviewer` unchanged to both Systems Architect
  and Systems Administrator starter selections. It guides pending skill reviews
  one decision at a time without automatically approving or rejecting changes.
- Delivery remains first-install-only; existing installations are not reseeded.
  Stock Hermes and the skill-write approval policy remain unchanged.
- Runtime implementation, image selections and dependency pins remain unchanged
  from v0.4.0. No deployment or live-profile modification is part of publication.
- Qualification covers catalog composition, fresh disposable-home delivery,
  preservation of edits/deletions and exclusion from unselected roles. These tests
  do not constitute live package, SIEM, compliance or recovery acceptance.

## v0.4.0 — MS4 reached — 2026-12-14

- Promote the reviewed RC3 implementation with operator-confirmed complete RC2
  installation and excellent running-application feedback. The operator approved
  the RC3 feature overview and authorized this MS4 release.
- Deliver Stock Hermes, Systems Architect and Systems Administrator choices through
  the interactive configuration menu, with explicit selections taking precedence.
- Seed selected starter identity, skills and workspace guidance only during first
  installation. Preserve operator memory, later edits and intentional deletions;
  existing installations are not automatically reseeded.
- Include optional pinned Ansible development tooling and create-only SSH identity,
  native/OIDC authentication, persistent home storage and configuration-aware doctor.
- Include application plan/upgrade, online/offline backup with retention and notes,
  clean restore, and stable/RC installer release discovery and clean-checkout switching.
- Consolidate command manuals, feature guides, steering/QA records, archived migration
  history and the README desktop screenshot and feature overview.
- Runtime code, image selections and dependency pins are unchanged from RC3. This
  promotion changes release documentation only; it does not deploy an application.
- Final checks: 366 tests executed successfully with one optional PDF-toolchain skip;
  Ruff for Python 3.10, shell syntax and whitespace checks passed.
- Qualification: operator-confirmed installation/operation, local starter lifecycle
  tests and ephemeral Pod delivery evidence. The final automated result and remaining
  live all-starter/customization upgrade/restore coverage are recorded in
  [MS4 QA](steering/MS4_QA.md). Unperformed scenarios are not marked passed.
- Lab use only; stable release labeling does not constitute production certification.
  Online capture remains best-effort and native password rotation remains restricted
  to the tested runtime. Previous candidate tags are retained.


## v0.4.0-rc.3 — Feature overview and release management

- Add a README feature overview covering interactive/unattended configuration,
  one-time starter profile and skill delivery, optional Ansible/SSH tooling,
  runtime-provided local Chromium, authentication and persistent storage.
- Describe doctor, status/restart, application plan/upgrade, backup retention/notes,
  clean restore and credential maintenance explicitly. Distinguish application
  upgrades from installer source-release switching.
- Include post-RC2 release management: show published stable and RC releases and
  switch clean installer checkouts with `switch-release` / `--release TAG`, without
  deploying or changing the running application.
- Record the operator's complete RC2 installation and positive running-application
  feedback; do not infer all-starter upgrade/restore acceptance from that feedback.
- Validation: 366 tests executed successfully with one skipped optional PDF-toolchain
  test; Ruff, shell syntax and whitespace checks passed.
- Lab prerelease only. Existing candidate tags and the stable release are retained;
  the remaining MS4 live acceptance gates remain documented under `steering/`.


## v0.4.0-rc.2 — Operator documentation

- Start from the illustrated README and follow the command manuals for [configure](docs/CMD_CONFIGURE.md), [install](docs/CMD_INSTALL.md), [doctor](docs/CMD_DOCTOR.md) and [maintenance](docs/CMD_MAINTENANCE.md).
- Feature guides and third-party notices are under `docs/`, milestone and QA records under `steering/`, and historical deployment guidance under `archive/`. Update bookmarks to the old paths.
- Compared with RC1, only documentation, the README screenshot, help text and test references changed. No runtime image, installation behavior or backup format change. No redeployment is needed for this update.
- Lab prerelease only: the [live acceptance gates](steering/MS4_QA.md) for stable promotion remain open.

## v0.4.0-rc.1 — MS4 prerelease

- Configure from a section menu with editable fields, mode-specific SSO settings, and a final review. Saving settings does not deploy the application.
- Choose Stock, Systems Architect, or Systems Administrator on first install. Specialist profiles suggest tools; the saved choices determine what is installed. Updates do not reapply starter files.
- Give a new backup a retention period (`--ttl 365d`) or a short note (`--note "pre-upgrade"`). Press Enter at the optional note prompt to leave the overview cell empty. Existing recovery points are unchanged.
- Confirm backup creation with `--confirm-namespace NAME`. Delete several exact backup names in one command; `--force` skips the typing prompt, not the ownership and eligibility checks. Batch deletion is not atomic.
- Qualification: see [MS4 QA](steering/MS4_QA.md) for what was tested and which live install, upgrade, and restore checks remain open.

## v0.3.6 — MS3 PoC acceptance — 2026-12-14

- Record operator confirmation of backup and restore and member sign-in after MFA. MS3 is accepted within the tested v0.3.5 PoC scope.
- Add the [Authelia OIDC setup guide](docs/starting_point_helper_authelia_oicd.md) for directory groups, MFA and public PKCE clients.
- Documentation only: no runtime, image or configuration changes and no redeployment required. Native password rotation remains limited to v1.0.2; MS4 has not started.

## v0.3.5 — Maintenance recovery fixes and QA — 2026-12-13

- Grouped backup-create output with deduplicated readable progress, labeled results
  and accurate failure/cleanup wording; aligned backup-list columns preserve full names.
  Missing Velero counters are distinct from reported zero.
- Cold capture excludes and records stale Unix sockets only while retaining strict
  file/source checks. Verified failures before Backup creation safely restore original
  replicas after owned-helper cleanup; ambiguous/active operations remain fail-closed.
- Corrected online archive inventory for Velero-added controller Pods and exact data
  restore filtering. Old archives without sufficient identity evidence remain refused.
- Corrected pending Ansible/SSH feature classification for original policies and added
  bounded post-rollout HTTPS convergence before upgrade state persistence.
- Improved downgrade diagnostics and malformed-registry-response validation.
- 327 isolated tests, Ruff, shell syntax and whitespace checks pass. Live QA covers
  cold and online capture/clean restore, injected cold failure recovery, restart,
  disposable-backup deletion, policy changes, a real v1.0.2-to-v1.0.3 upgrade and
  all native password rotation methods on v1.0.2. See the maintenance QA report.
- Original OIDC operation restored; existing operator backup and checkout preserved.
  Temporary remote QA files/password removed. Browser/MFA and user-data acceptance
  remain operator checks. Native password rotation remains restricted to the tested
  v1.0.2 image; rotation on v1.0.3 is not enabled. Online capture remains best-effort.
- Detailed command-by-command evidence and limitations: [Maintenance QA](steering/MAINTENANCE_QA.md).

## v0.3.4 — Best-effort online backup and post-setup guides — 2026-12-13

- Online backup now uses non-interrupting best-effort capture by default, without
  an additional opt-in flag. A separated warning explains dirty/unverified consistency.
- Unsupported runtime objects and disappearing entries can be omitted; detected
  changes and omissions are recorded privately with public aggregate counts.
  Online hardlinks become independent captured files and are reported as changes.
- Restore accepts declared online provenance while preserving archive checksum,
  safe-extraction and captured-tree verification. Offline capture remains strict;
  read, storage and transport errors still fail rather than claim success.
- Backup confirmation explicitly names the action and quoted namespace, separated
  from the warning by a blank line.
- Added optional post-setup skill-installation instructions in `post-setup/skills/`,
  with a directory README and the Matt Pocock collection guide. These files are
  manual instructions only; the installer does not execute them.
- 284 isolated tests pass, including real filesystem online capture/restore cases.
  Live online capture/restore acceptance remains pending.


## v0.3.3 — Grouped maintenance help — 2026-12-13

- Separate subcommand groups in the main maintenance-help overview with blank lines,
  including nested backup commands. Related options remain together without gaps.
- Formatting only: command behavior, defaults and safety checks are unchanged.
- 268 isolated tests passed, including explicit help-group spacing checks; Ruff and
  whitespace checks passed. No deployment or operator-checkout changes performed.


## v0.3.2 — Maintenance help — 2026-12-13

- Top-level `maintenance.sh --help` now lists subcommand arguments and options
  directly, with brief descriptions derived from the registered parsers.
- Clarifies default `plan` (installer-tested baseline), `--latest-stable`,
  `--version VERSION` and `--output OUTPUT`, plus backup, restore and password
  rotation options and mutually exclusive selections.
- Planning behavior and the tested image baseline are unchanged. This is a help
  improvement, not an application upgrade or a fix for baseline downgrade refusal.
- 268 isolated tests passed; Ruff and whitespace checks passed. Help is tested
  without an existing configuration file. No deployment changes were performed.


## v0.3.1 — Cleanup — 2026-12-13

### Single-PVC cleanup

- Removed remaining storage compatibility fields, predecessor-policy fixtures and
  obsolete tests. Current configuration, rendering and backup/restore target only
  the home PVC; workspace is an ordinary directory on it.
- Simplified the read-only management guard: more than one PVC in the dedicated
  namespace is refused before writes, regardless of claim names or labels.
  Unknown configuration fields fail strict schema validation.
- Aligned operational messages, documentation, seeded Ansible README and the optional
  image-smoke layout. Historical storage claims remain visibly struck through in
  the designated history documents.
- Kept the four shell entrypoints thin. No automatic storage conversion, data
  deletion, cluster mutation or deployment restart is performed by updating source.

### Verification and acceptance

- 267 isolated tests passed; Ruff, shell syntax and whitespace checks passed.
- Operator testing of this cleanup release is pending. The optional real-image
  smoke was not rerun. Earlier cold backup/clean-restore evidence remains recorded;
  it is not a new live test of this cleanup.
- Successful online capture/restore and a cross-version application upgrade remain
  unverified. This cleanup does not turn those limits into completed acceptance.


## v0.3.0 — Single-PVC installer and maintenance — 2026-12-13

This replacement release consolidates the still-applicable installation, configuration,
diagnostics and optional-tooling changes from v0.1.x and v0.2.0 with maintenance.
Historical milestone acceptance remains in [Project status](steering/PROJECT_DESCRIPTION.md).

### Breaking release scope

- This release withdraws **all v0.1.x releases/tags and v0.2.0**.
- Only one home PVC at `/opt/data` is supported; workspace is an ordinary
  `/opt/data/workspace` directory. Legacy dual-PVC settings/layouts are refused,
  not silently converted or deleted. Updating source does not change a running instance.
- The migration requirement is withdrawn; no migration command is shipped. Operators
  must independently preserve existing data and arrange a manual fresh deployment.
  Do not remove legacy settings/mounts to bypass refusal. No automatic cleanup is provided.

### Installation and configuration

- Interactive and unattended configuration, protected local settings, reviewed
  installation changes and read-only diagnostics. Existing installation identity,
  credentials, provider settings and user content are preserved on supported reruns.
- Digest-pinned official Hermes Agent 1.x image selection for fresh installs,
  persistent storage and an Ingress route; TLS, DNS and shared infrastructure remain
  operator-owned. Existing installations never silently upgrade.
- Configure is grouped into Context, Kubernetes, Application, Options,
  Authentication / SSO and Summary, with readable spacing and concise feature prompts.
- Local/SSH execution is chosen first, invalid targets are rejected immediately,
  and SSH key selection is remote-only and metadata-based.
- Bounded read-only context/class/Pod-CIDR suggestions preserve explicit inputs;
  noninteractive configuration remains offline. No hardcoded proxy-network fallback.
- Install lists planned resources individually and separates review, confirmation,
  creation, readiness and final results.

### Authentication, optional tooling and security

- Native username/password login or OIDC using a registered public client with
  PKCE/S256. OIDC registration details distinguish operator acknowledgment from
  actual provider registration; the installer does not administer identity providers.
- Optional pinned Ansible addon and create-missing-only workspace/skill seeds;
  existing custom files and matching environments are preserved.
- Optional create-only Ed25519 identity, namespace-based comments for future keys,
  native shell PATH support, aliases and a conditional profile compatibility link.
  Existing identities are not rotated implicitly.
- Native skill-write approval is enabled by default and explicitly configurable.
  It gates `skill_manage`, not arbitrary filesystem or terminal writes.

### Configuration-aware diagnostics

- Doctor reports grouped OK/WARN/FAIL/SKIP checks, counts, actionable failures,
  independent-check continuation, conditional feature checks and meaningful exits.
- Coverage includes ownership, rollout/image, storage, routing, authentication policy,
  HTTPS, OIDC initiation, optional addon/SSH/profile metadata and skill-write approval.
- Real Ansible version commands run as UID 10000 in a disposable HOME/config/cache
  environment; the overrestrictive audit-hook wrapper was removed. Temporary files
  are cleaned up and persistent settings remain unchanged. Trusted package execution
  is not a security sandbox.
- Effective agent PATH/aliases remain explicitly unverified by doctor; it does not
  source user shell profiles. Browser login/MFA remains a separate verification boundary.

### Maintenance

- Release/status inspection, confirmed restart and protected plan/upgrade workflows
  use saved installation identity and scoped operator confirmation.
- Velero-backed full archive capture and destructive clean restore target the single
  home PVC. Archiving before FSB preserves cache-tagged data and addon binaries without
  changing source markers or shared Kopia policy. Velero remains operator-managed.
- Online capture makes a bounded non-interrupting attempt and fails closed on changing
  or unsupported data. Cold capture stops writers with explicit confirmation.
- Backup listing and exact-name deletion distinguish completed backups from tested
  recovery. Clean restore replaces data rather than merging into populated storage.
- Native credential inspection explains hash-only password storage; rotation offers
  hidden prompt, generated and environment-input modes. OIDC uses provider guidance,
  not installer-managed password rotation.

### Validation and limits

- Release validation: 273 isolated tests passed; Ruff, shell syntax and whitespace checks passed.

- MS1/MS2 configuration, installation, application behavior and doctor reporting were
  operator-accepted. Their unit/PTY and isolated checks remain historical evidence,
  not a substitute for final-release validation; simulated API readiness is not live proof.
- Live single-PVC cold backup and destructive clean restore verified **61,725 entries**,
  including cache-tagged data and addon binaries, before startup. Final doctor:
  **29 OK, 0 WARN, 0 FAIL, 3 SKIP**; the instance runs OIDC on Hermes v1.0.3.
- The protected upgrade path applied and reversed a policy change on the **same
  v1.0.3 digest**. This does not verify a cross-version application upgrade.
- Online capture fails closed on current live sockets; safe refusal and unchanged
  application identity/restarts were verified. **Successful online capture/restore
  is not proven.** Native password rotation in all three modes was tested only on v1.0.2.
- Pre-delete metadata/provenance checks are not independent payload verification;
  full payload/tree verification occurs on fresh storage before application startup.
- No automatic upgrade, restart, password/key rotation or data conversion is caused
  by updating this checkout. Preserve existing protected configuration and recovery data.
  No general reset/uninstall, provider setup or installer-managed backup system is added.
- This is a deliberately bounded release, **not acceptance of every MS3 gate**.
  General profiles/seeding remain MS4. See [maintenance contracts and remaining
  limits](docs/CMD_MAINTENANCE.md) and [the current roadmap](steering/PROJECT_DESCRIPTION.md).

## Historical releases

Entries below are retained as historical release notes. Releases before v0.3.0
are marked `(removed)`; struck-through storage items are no longer supported.

## v0.2.0 (removed) — MS2 reached — 2026-12-12

MS2 is complete: configuration usability, installation presentation and useful,
configuration-aware diagnostics. The operator accepted the configure/install
walkthrough, application behavior and final doctor report.

### Added and improved

- Configure is grouped into Context, Kubernetes, Application, Options,
  Authentication / SSO and Summary, with readable spacing and concise feature prompts.
- Local/SSH execution is chosen first, invalid targets are rejected immediately,
  and SSH key selection is remote-only and metadata-based.
- Bounded read-only context/class/Pod-CIDR suggestions preserve explicit inputs;
  noninteractive configuration remains offline. No hardcoded proxy-network fallback.
- OIDC registration details are presented separately, with explicit acknowledgment
  versus actual provider registration semantics.
- Install lists planned resources individually and separates execution phases.
- Doctor reports grouped OK/WARN/FAIL/SKIP checks, counts, actionable failures,
  independent-check continuation, conditional feature checks and meaningful exits.
- Doctor covers ownership, rollout/image, storage, routing, auth policy, HTTPS,
  OIDC initiation, optional addon/SSH/profile metadata and skill-write approval.
- Real Ansible version commands run as UID 10000 in a disposable HOME/config/cache
  environment; the overrestrictive audit-hook wrapper was removed.

### Validation and boundaries

- 142 local tests pass, including PTY walkthroughs, diagnostic matrices and negative paths.
- Live doctor on the designated k3s checkout: 30 OK, 0 WARN, 0 FAIL, 3 SKIP; exit 0.
- Effective agent PATH/aliases remain explicitly unverified by doctor; it does not
  source user shell profiles. Browser login/MFA and recovery are separate acceptance boundaries.
- Normal Ansible entrypoints use trusted installed package code, not a security sandbox;
  temporary diagnostic files are cleaned up and persistent settings remain unchanged.
- No automatic application upgrade, restart, password/key rotation or data migration
  is caused by updating to this installer release. Preserve the existing `.state/`.
- MS3 defines future maintenance commands, including full Velero backup and clean
  restore; MS4 covers profiles/general seeding. Neither is shipped in v0.2.0.
- The v0.1.0 milestone allocation below is historical; the current roadmap is in
  [PROJECT_DESCRIPTION.md](steering/PROJECT_DESCRIPTION.md).

## v0.1.0 (removed) — MS1 reached — 2026-12-12

First public release of the Hermes Agent 1.x Kubernetes installer. MS1 is accepted
based on recorded k3s checks and operator feedback, including end-user SSO.

### Included

- Interactive and unattended configuration, protected local settings, reviewed
  installation changes and read-only diagnostics.
- Digest-pinned official image selection for fresh installs, ~~separate home and workspace PVCs~~, and an operator-owned TLS/Ingress integration.
- Native password login or OIDC using a registered public client with PKCE/S256.
- Optional pinned Ansible addon and create-missing-only workspace/skill seeds;
  existing custom files and matching environments are preserved.
- Optional create-only Ed25519 identity, namespace-based comments for future keys,
  native shell PATH support, aliases and conditional profile compatibility link.
- Native skill-write approval enabled by default and explicitly configurable.

### Scope and validation

- Skill approval gates `skill_manage`, not arbitrary filesystem or terminal writes.
- No automatic upgrades, destructive reset/uninstall, provider setup, identity-provider
  administration or installer-managed backup system.
- Velero coverage/recovery acceptance and general profile seeding remain MS2.
- Local unit/PTY and isolated checks are distinct from operator acceptance. Isolated
  API readiness is simulated; no claim of CI execution or new live cluster testing
  is made by this release. See [project status](steering/PROJECT_DESCRIPTION.md#ms1-acceptance-status).
