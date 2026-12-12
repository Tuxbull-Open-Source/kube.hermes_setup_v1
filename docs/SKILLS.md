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

## Managed ownership and enforcement

The installer writes `skills.write_approval` to its immutable managed policy, not
the user's home configuration. Normal install recognizes the reviewed old policy,
shows the difference and uses concurrency-guarded reconciliation. No special CLI
flag, direct live file edit, skill replacement or credential read is required.
Authentication, user skills, installed extras, provider state and PVCs are retained.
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

The user-confirmed fresh rebuild of `test` and both PVCs on 2026-12-12 activated
this policy. The native read-only configuration loader verified effective
`skills.write_approval: true`, emitting only that boolean with auth/private-key
reads blocked. The actual native skill_manage tool, in a disposable HOME using
the deployed managed policy, staged a create and produced no live skill. The
fixture was removed; no live custom skill was created or approved. Native discovery
found the newly seeded `tbo-ansible` and loaded the complete Ansible AGENTS context.
The old custom skills/provider state/packages were erased as explicitly approved;
humanize is not auto-installed. Doctor and no-write repeat installation pass.

Final local checks: 91 unit tests passed; the isolated Kubernetes API harness
passed for both native and OIDC starting modes, including false/true approval
transitions, protected identities, no-write repeats, concurrency refusal and
rollback injection. API readiness/exec are synthetic (no kubelet); the native
CLI/tool enforcement and terminal/addon smoke tests are separate real-image proof.
