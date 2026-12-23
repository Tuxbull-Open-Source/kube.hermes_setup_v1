---
name: tbo-ansible-role-template
description: "Use when developing roles from the Tuxbull template."
version: 0.2.0
author: Chris Ruettimann (joe-speedboat), Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [ansible, roles, dispatch]
---
# Develop roles from the canonical Tuxbull template

Use when creating, adapting or reviewing reusable roles for target systems and
applications. The only template source is
[Tuxbull-Open-Source/ansible.template](https://github.com/Tuxbull-Open-Source/ansible.template).
This skill contains instructions, not role template code. Do not generate a private
replacement dispatcher or copy a scaffold from this skill directory.

Develop and test in **`<workspace>/ansible/roles/<RoleName>`**, then transfer the
reviewed role to the agreed final repository. Resolve the active workspace, not a
remembered absolute path. `RoleName` is the actual consumer-visible role identity;
for a new Tuxbull role it normally follows `tuxbull.<role_name>`. The repository's
name can instead follow `ansible.<role_name>`; these names serve different purposes.
Do not rename an established role solely to match metadata.

## 1. Inspect source and destination

Read workspace instructions and the existing Ansible configuration first; use
`tbo-ansible` for shared workspace/tooling conventions when available. Reuse an
existing role checkout at the required path and preserve its uncommitted changes.
Do not create a parallel generic project or overwrite a populated directory.

For a new role, resolve an appropriate published revision or the current default
branch of the canonical template, record its full commit ID, and inspect its
`AGENTS.md`, `README.md`, `tasks/main.yml`, `tasks/include-file.yml`, defaults,
handlers, metadata and `tests/README.md`. Retrieve the chosen source through the
normal Git workflow into the role development area; keep its origin and license
provenance. Do not fetch or install template content automatically during seeding.
If source access fails, report that dependency instead of fabricating a substitute.

For an existing derived role, inspect its current behavior and template revision
before proposing changes. Do not silently refresh its dispatcher. Establish the
final repository/branch and expected role identity before preparing publication;
local development does not authorize pushing to the template or another remote.

## 2. Remove demo content before implementing a new role

Immediately after importing and inspecting the canonical template for a **new**
role, clear its demonstration content before adding application behavior. Follow
the selected revision's README "Create a role" instructions and repository rules.
Identify the demo files from their contents; do not blindly delete all task files
in an existing derived role.

For the reviewed template revision, the initial cleanup includes:

- Remove the demo task files: `tasks/shared/01_run_on_all_systems.yml`, the shared
  `10_prep.yml`, `20_setup.yml`, `30_post.yml`, Rocky-8 `20_setup.yml`/`30_post.yml`
  and Rocky-9 `10_prep.yml`. Do not retain debug-only platform overrides.
- Remove demo entries from `defaults/main.yml` and `vars/main.yml`; populate these
  with the real public interface and internal values as requirements are mapped.
- Remove the demo-service restart handler from `handlers/main.yml`; add only
  handlers required and notified by the real role.
- Replace template metadata, test role references and placeholder documentation
  in the README and supporting directories with the final role's contract. Keep
  license/attribution, meaningful history and applicable repository instructions.
- Remove obsolete empty demo platform directories or `.gitstay` markers; retain
  only intentionally supported structure. No replacement role code comes from
  this skill.

**Keep `tasks/main.yml` and `tasks/include-file.yml` unchanged.** Verify the cleanup
with a file diff and a search for the template's actual demo variable names,
`demo-service` and debug-only messages. References in retained historical notes
are not executable leftovers. A cleaned scaffold is not yet a functional role;
proceed to the requirements matrix and implementation instead of treating cleanup
as completion. For an existing role, remove only identified leftover demo content
within scope, preserving its real tasks, variables and operator changes.

## 3. Translate requirements into role behavior

Before implementing a role that changes managed state, review its proposed defaults and a small use-case matrix with the operator. Cover fresh, compliant, drifted, and unknown state. For each, say what the role would change, what it would preserve, and when it would stop. Choose lifecycle modes based on those cases rather than copying them from another role.

Build a concise requirements matrix before implementing:

| Target OS/version/architecture | Application requirement | Task step/location | Variables/defaults | Verification |
| --- | --- | --- | --- | --- |

Cover supported platforms, package sources/versions, configuration, users and
permissions, directories, services/handlers, dependencies and the desired lifecycle.
Separate user-overridable defaults from internal constants and secrets. Define
install/update behavior, opt-outs, invalid-input handling and recovery implications
where required. Do not add uninstall or destructive migration merely because a
role can install an application. Verify package and application assumptions using
primary sources or approved target inspection.

## 4. Preserve the template's selection model

Treat **`tasks/main.yml` and `tasks/include-file.yml` as protected core**. Keep
both byte-identical to the selected canonical template revision. Dispatcher changes
must be proposed and merged upstream first; align derived roles only with the
reviewed merged version. Never add application-specific conditional includes to
those files to bypass the model.

Inspect the selected revision rather than assuming these semantics never change.
The reviewed template discovers ordered two-digit task basenames and selects one
implementation per basename in this order:

1. Distribution with full version, then major version, then distribution alone.
2. For AlmaLinux, Rocky and RedHat: `rhelAll` with full version, major, then bare.
3. OS family, then `shared` fallback.

A more specific implementation **replaces**, never augments, the same basename's
shared implementation. Give always-required common work its own numbered step.
Keep `tasks/shared/` platform-neutral: no OS selectors, package-manager modules
or platform-specific paths. Put those in the appropriate platform directory.
Ensure every intended step has a deliberate implementation for every supported
platform; do not rely on a condition inside a file the dispatcher cannot select.

Before editing, write the expected ordered task selection for each supported OS.
The canonical demo illustrates shadowing: Rocky 8 replaces shared `20_setup.yml`
and `30_post.yml`, while Rocky 9 replaces `10_prep.yml`. Replace or remove those
demo overrides deliberately; an untouched debug-only override can silently hide
real work added to the shared fallback. `01_run_on_all_systems.yml` runs everywhere
only because there is no more-specific file with that basename, not because its
name grants special behavior.

For an application requirement such as "install, configure and run a service",
map package/repository work to platform-specific steps, genuinely common content
to separate shared steps, and configuration changes to notified handlers. The
verification column must check the intended installed version, effective settings
and working application, not merely whether a task file was selected. Avoid
turning demo step names into a mandatory application architecture.

Implement application behavior in numbered tasks, defaults, vars, handlers, files
and templates as appropriate. Use FQCN modules and stable permissions. Replace
demonstration tasks, variables and documentation with the real role contract;
preserve source license/attribution and changelog history. Align metadata, tests
and examples to the intended consumer identity without inventing target support.

## 5. Develop and validate in the workspace role

Use the existing approved controller and record required dependencies; do not
install packages or change global tooling merely to make a check pass. Keep the
role source at `<workspace>/ansible/roles/<RoleName>` throughout development.
Use shared `playbooks/` and `inventory/` locations for task-specific harness inputs,
with real private inventory and generated results excluded from published source.

Follow the canonical template's installed-role harness instructions. Test through
a real role directory with the exact consumer name, not just a source checkout
or a symlink whose resolved basename changes role discovery. Run from the intended
Ansible workspace with explicit configuration, inventory and roles path so unrelated
dynamic inventories are not accidentally selected. The current dispatcher requires
target facts; do not reuse a synthetic no-facts harness from a different dispatcher.
Inspect controller-side discovery and any interpreter overrides in the selected
core, and verify compatibility with the actual controller and target Python rather
than trusting metadata alone. Template smoke tests run debug demonstrations; they
are not application acceptance tests. Adapt `tests/test.yml` to the final role
identity and authorized test hosts instead of retaining its localhost-only demo
as supposed remote coverage.

Validate YAML, syntax and the established lint checks. Cover supported OS paths,
variable overrides, disabled features and relevant failure paths. Exercise actual
role application only on authorized targets, then independently verify packages,
rendered configuration, service/application behavior and a second converge for
idempotency. Synthetic OS facts can test selection but do not prove an application
works on that OS. A localhost inventory does not make a service role harmless.

Proceed with necessary in-scope work under the established test mandate; do not
repeat approvals for every step. Seek a decision only for a material new target,
privilege, destructive action or other risk outside that mandate. Clearly report
blocked and untested cases rather than substituting syntax success for live QA.

## 6. Transfer the reviewed result to the final repository

When the role meets its agreed checks, prepare the transfer to the named final
repository. Inspect its instructions, branch, status and existing content first.
Use a reviewed allowlist/diff, not a blind directory copy: preserve its `.git`,
remote configuration, unrelated changes, license notices and changelog history.
Do not copy the template checkout's Git metadata, private inventory, credentials,
virtual environments, caches or generated test output into the destination.

If the workspace role is already a checkout of the final repository, use its
normal branch/review workflow instead of creating another copy. Otherwise transfer
only reviewed source, documentation and reproducible tests. Check the resulting
file diff, rerun applicable checks from the final repository layout and verify the
protected core still matches the recorded template revision. A path-dependent
local test does not establish that the published role will be discoverable.

Commit/push or open a PR only within the operator's publication authorization.
Verify the remote revision when publication was requested. Report local development,
QA, transfer and publication separately. Retain the workspace role while active;
clean only task-owned disposable output, not the role or its recovery evidence.

## Verification

Hand off the template URL and commit, workspace role path, consumer identity,
requirements-to-task mapping, actual test matrix and idempotency results. Include
the final repository/branch and verified transfer/publication state where performed.
No role code is bundled in this skill; no package installation, target execution,
repository transfer or publication occurs merely because the skill is seeded.

[Source credit and license](references/NOTICE.md).
