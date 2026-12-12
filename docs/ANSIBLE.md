# Optional Ansible bootstrap

Disabled by default, including legacy configurations. This addon uses the existing
`prepare-volumes` init container, the same pinned image as Hermes, and the same
home/workspace PVC mounts. It does not activate or modify Hermes' Python environment.

## Enable

For a new installation, select `enabled` at the configure prompt, or put
`"ansible_bootstrap": "enabled"` in non-secret preseed answers. Both PVCs are required.
For an existing installation:

```sh
HERMES_SETUP_ANSIBLE_BOOTSTRAP=enabled ./configure.sh
./install.sh
./doctor.sh
```

Review all suggested values and confirm saving; Enter retains each suggestion. For
automation use `HERMES_SETUP_ANSIBLE_BOOTSTRAP=enabled ./configure.sh --non-interactive`
(or a partial `--from` JSON file). With no other overrides, only the saved Ansible
choice changes. Configuration ENV is not applied by install or doctor. Install checks the base
release and existing addon **before restarting** the gateway. Existing deployments
must already have a matching, usable addon venv; a missing, incomplete, incompatible
or mismatched environment stops reconciliation without repair. Fresh installations
create the addon during init. Interrupted addon creation is not automatically repaired.

Reconciliation creates a content-addressed, immutable `gateway-ansible-*` ConfigMap
and patches only the init command/capabilities/mounts and gateway command/mounts.
A UID/resourceVersion guard prevents concurrent Deployment replacement. The base
`gateway-policy`, authentication, Namespace identity, profiles and PVCs are retained.
No immutable ConfigMap is deleted/recreated. Other configuration changes remain rejected.
Normal install displays the scoped diff and asks for target confirmation before
changes; `--confirm CONTEXT/NAMESPACE` supplies unattended approval.
Unchanged repeat install verifies without writes or a restart.

## Runtime contract

- uv **0.13.14**: `/opt/data/uv/bin/uv`.
- Managed Python **3.13.18**: `/opt/data/uv/python`; `--no-bin` prevents global shims.
- Addon venv `/opt/data/addon-venv`: **ansible==15.1.0**, **ansible-core==2.22.1**.
- Install environment: `UV_PYTHON_INSTALL_DIR=/opt/data/uv/python`,
  `UV_CACHE_DIR=/opt/data/uv/cache`, `UV_LINK_MODE=copy`.
- Linux glibc x86_64/aarch64 only. Init and main use the identical image/architecture.
  The init process prepares volume roots as before, then drops to **10000:10000**.
- Fresh installs check PyPI metadata, a SHA-256-verified uv wheel, exact managed-Python
  availability and dependency resolution before publishing the addon environment.
  Network access to PyPI/files.pythonhosted.org and Astral's Python distribution is
  required for fresh installation. Matching environments do not reinstall/download.
- `/opt/data/ansible/tmp` and `/opt/data/ansible/cp`: owner **10000:10000**, mode **0700**.
  Incompatible existing permissions stop bootstrap; they are not silently rewritten.
- Templates, README and `AGENTS.md` are created **only when missing**, at
  `/opt/data/workspace/ansible` (the Ansible project, or **ansible-home**).
  The `tbo-ansible` skill is seeded at `/opt/data/skills/tbo-ansible/SKILL.md`,
  the default instance's supported `$HERMES_HOME/skills` location. Named profiles
  are not changed. The skill links the workspace README. `AGENTS.md` supplies
  local project context when working in the Ansible directory; existing context
  files are not modified. Start a new session or explicitly load `/tbo-ansible`.
  Existing files, including customized examples and skills, are never overwritten. Symlinked
  addon/template paths are refused. No marker is treated as proof of a valid venv.
- `/opt/data/ansible/bin` (Ansible and pyvim wrappers) and `/opt/data/uv/bin` are
  added to the gateway launcher PATH when enabled, **never addon python or pip**.
  The vendor entrypoint and `/opt/hermes/.venv/bin/python` remain in use. User bins
  follow the image/system entries. Plain `kubectl exec` bypasses this launcher;
  its command resolution is not evidence of the agent terminal's environment.
- Run from `/opt/data/workspace/ansible`, or explicitly set `ANSIBLE_CONFIG` to its
  `ansible.cfg`. No global Ansible config or dedicated SSH config is forced.
- The supplied inventory contains **localhost only**; host-key checking is enabled.
  No ansible-lint, additional Galaxy installation or remote Ansible target is configured.
  [SSH key generation](SSH.md) is a separate opt-in, not implied by Ansible. The `ansible` distribution includes its bundled collections.

Template provenance: the original `examples/bootstrap-shared/workspace/ansible/` files were copied
from `kube.hermes_setup` commit `019b9147e97c12631c25990930dc822abe2b56c7`.
The upstream MIT notice is preserved in [Third-party notices](../THIRD_PARTY_NOTICES.md).
Absolute workspace paths and requirements examples were adapted, forced `ssh -F`
removed, and the new template pins the interpreter to the addon Python. The
reference install/configure scripts were not copied or executed. The README and
`tbo-ansible` skill are new, scoped guidance, not the reference's broader personal
workspace policy. The reference uses an Ansible project directory; it does not
define a separate `ansible-home` package or a skill named `tbo-ansible`.
Skill discovery follows [Hermes skills documentation](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills/).

## Controller Python requirements

`lib/requirements.in` declares the two unchanged core pins, the controller
libraries and **pyvim==3.0.3** (the Python terminal editor, not pyvmomi or OS vim).
`lib/requirements.txt` is the exact resolved **42-package**
closure, mounted read-only as `/opt/ansible-bootstrap/requirements.txt` in the
content-addressed policy. Fresh bootstrap actually executes `uv pip install --python
/opt/data/addon-venv/bin/python -r /opt/ansible-bootstrap/requirements.txt`; this is
not a documentation-only list. Python **3.13.18**, Ansible **15.1.0**, core **2.22.1**
and runtime uv **0.13.14** remain unchanged. The writable project
`/opt/data/workspace/ansible/requirements.txt` is a create-only seed for separately
approved additions; bootstrap never overwrites it or installs arbitrary user entries.

Pins were selected from a real PyPI dependency resolution for CPython 3.13.18
(initial resolution with uv 0.13.12, then compile/install/check with the runtime's
0.13.14), followed by an isolated fresh UID-10000 install, all requested imports and
`uv pip check`. These are version pins, not wheel-hash locks. Linux x86_64 was
executed; aarch64 remains subject to its own wheel/runtime acceptance. Sources:
[PyPI](https://pypi.org/), [uv dependency installation](https://docs.astral.sh/uv/pip/packages/),
[uv compatibility/normalization](https://docs.astral.sh/uv/pip/compatibility/).

| Requested distribution | Exact version | Import |
| --- | --- | --- |
| `requests` | `2.34.2` | `requests` |
| `urllib3` | `2.8.0` | `urllib3` |
| `paramiko` | `5.1.0` | `paramiko` |
| `netaddr` | `1.3.0` | `netaddr` |
| `jmespath` | `1.1.0` | `jmespath` |
| `xmltodict` | `1.1.1` | `xmltodict` |
| `lxml` | `6.2.1` | `lxml` |
| `python-dateutil` | `4.0.0` | `dateutil` |
| `pytz` | `2026.6` | `pytz` |
| `dnspython` | `2.9.2` | `dns` |
| `jsonschema` | `4.26.0` | `jsonschema` |
| `passlib` | `1.9.6` | `passlib` |
| `pyOpenSSL` | `26.5.1` | `OpenSSL` |
| `six` | `1.17.0` | `six` |
| `psutil` | `7.2.2` | `psutil` |
| `pyvim` | `3.0.3` | `pyvim` |

The pyvim resolution constrained every previous pin unchanged and added docopt
0.6.2, prompt-toolkit 3.0.53, pyflakes 4.1.0, pygments 2.21.0 and wcwidth 0.9.6.
The real fresh Python-3.13.18 bootstrap and `pyvim --help` passed. The old docopt
dependency emits Python SyntaxWarnings under the native image smoke; help exits
successfully. No interactive editor is launched by verification.

Existing environments must match **all pinned versions** and pass the imports/check;
missing or mismatched dependencies are listed and stop without repair, rebuild,
upgrade or uninstallation. Compatible extra packages are retained. The expanded
requirements therefore introduce an **explicit migration boundary** for old venvs:
normal install may recognize the old policy, but it will not restart or install
packages until the operator separately approves and completes the constrained
migration. Do not delete the venv/PVC or bypass preflight. A matching existing
installation can use normal install after that approval/work; no special flag exists.
No live dependency migration was performed by the isolated validation.

The `tbo-ansible` template now distinguishes unresolved FQCN/collection errors from
Python import failures, including controller versus managed/delegated execution.
It teaches approved constrained uv dry-run/install, exact import validation and
separate Galaxy manifests/approval. See the [seed skill](../examples/bootstrap-shared/skills/tbo-ansible/SKILL.md).
Existing installed skills are create-only and are **not silently updated**. A live
skill refresh requires comparing its complete original hash/content and explicit
approval; a customized version must be preserved/merged rather than overwritten.
This change updates the repository template only, not active user skill files.

## Native terminal PATH and shell startup

The image launch PATH is extended without replacing HOME, provider configuration
or Hermes Python. With the addon enabled, `ansible/bin` and `uv/bin` are added;
`/opt/data/home/bin` and `/opt/data/home/.local/bin` are appended after vendor/system
entries. Addon bootstrap creates these user directories if absent and rejects
unsafe/symlinked parents. Keeping user bins later prevents accidental user commands
from shadowing the system or Hermes Python. No addon-venv/bin activation occurs.

Create-missing templates at `/opt/data/home/.bash_profile`, `.profile`, `.bashrc`
restore scoped PATH defaults after `/etc/profile` resets a login shell's PATH,
then define these aliases plus a Bash-only `shopt -s expand_aliases`. Installed
`/opt/hermes/bin` and `/opt/hermes/.venv/bin` come first; existing PATH entries
are retained (duplicates removed), followed by installed `/opt/data/ansible/bin`
and `/opt/data/uv/bin`. Missing directories are not added. No addon Python/pip,
global `/etc/profile` change, or BASH_ENV injection is used. Sourcing repeatedly
is idempotent. These defaults expose installed wrappers even if bootstrap is later
disabled; disabling does not remove existing user shell files or packages.

The aliases are:

```sh
alias ll='ls -l'
alias vim=pyvim
alias cda="cd /opt/data/workspace/ansible"
```

No existing shell file is overwritten or implicitly merged; no BASH_ENV hook is
installed. The templates do not source other files. Existing custom files can
therefore mean aliases are absent; inspect `alias ll vim cda` rather than assuming.
Creating a missing `.bash_profile` establishes Bash's normal preference over
`.profile`; operators with custom startup layouts should keep their own files.

A raw noninteractive/nonlogin `bash -c` does **not** read these startup files.
The pinned Hermes persistent local backend is different: `LocalEnvironment`
initializes with a login-shell snapshot, then runs actual commands with `bash -c`.
Its snapshot records `alias -p` and `shopt -s expand_aliases`. This was tested through
`tools.terminal_tool.terminal_tool`, not merely a shell with a fabricated HOME.
Native `ll -d .`, `cda`/`pwd`, and `vim --help` succeeded with shell flags `hBc`
(no `i`); normal commands resolved as:

```text
ssh     /usr/bin/ssh
ansible /opt/data/ansible/bin/ansible
uv      /opt/data/uv/bin/uv
python  /opt/hermes/.venv/bin/python
pyvim   /opt/data/ansible/bin/pyvim
```

The observed native PATH in the v1.0.2 fixture was:

```text
/opt/hermes/bin:/opt/hermes/.venv/bin:/opt/data/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/local/games:/usr/games:/opt/hermes/libexec:/opt/data/ansible/bin:/opt/data/uv/bin:/opt/data/home/bin:/opt/data/home/.local/bin:/usr/local/sbin:/usr/sbin:/sbin:/opt/hermes/tools/python-3.14.9+20261021-linux-x64/bin:/opt/hermes/tools/ffmpeg-9.0.1-linux-x64/bin:/opt/hermes/tools/npm-12.2.2-linux-x64/bin:/opt/hermes/tools/node-26.12.1-linux-x64/bin:/opt/hermes/tools/ripgrep-15.2.0-linux-x64
```

Upstream adds its own managed tool paths; this is observed output, not a hardcoded
replacement for the image PATH. Login initialization may reorder the inherited PATH.
Existing terminal snapshots keep their environment: start a **new terminal session**
after deployment or startup edits. Nonpersistent shells and other backends are not
covered by this alias guarantee. For explicit use in plain Bash, source a reviewed
file on a separate line before invoking an alias (Bash expands aliases while parsing).

For persistent customization, edit your own reviewed
`/opt/data/home/.bash_profile`, append `export PATH="$PATH:/trusted/absolute/bin"`,
and start a new terminal session. This uses upstream's existing login snapshot,
not a globally injected script loader. Only add trusted directories; do not prepend
the addon venv. See upstream
[local.py](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/terminal_backends/local.py)
and [environment_session_env.py](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/terminal_backends/environment_session_env.py).

**Current live acceptance (2026-12-12):** the explicitly approved fresh rebuild of
`test` and both PVCs installed the full 42-package policy, including pyvim 3.0.3.
All pins/imports and pip check passed as UID/GID 10000; uv 0.13.14 and Python
3.13.18 are verified. Inventory graph contains localhost only; syntax and localhost
ping passed (`ok=1 changed=0 unreachable=0 failed=0`). All 16 seed files matched
the mounted source. The actual noninteractive native terminal passed HOME, PATH,
wrappers, aliases, Hermes Python preservation and pyvim help with auth reads blocked.
Native discovery loaded tbo-ansible and complete AGENTS context. Second bootstrap
created zero files and preserved key fingerprint, seed/addon/home metadata and a
task-owned custom fixture, which was removed afterward. Repeat configure/install/
doctor preserved configuration bytes/mtime and all 11 inspected resource UID/
resourceVersions. The old customized skills/packages were erased by the approved
reset, not migrated. No remote Ansible enrollment or execution was performed.

**Subsequent login-PATH correction (2026-12-12):** the earlier alias-only seeds
lost addon PATH in a direct UID-10000 login shell. All three live shell files were
verified against the exact pristine installer SHA-256 before a separately
approved, guarded correction; customized files must instead be preserved for
operator review. The existing `/opt/data/.profile -> /opt/data/home/.profile`
symlink was preserved. No restart, reset, Secret, key or PVC operation was needed.
UID-10000 `bash -lc` now resolves ansible, uv, pyvim and Hermes Python with both
`HOME=/opt/data` and `HOME=/opt/data/home`; repeat sourcing is unchanged. The real
native noninteractive `terminal_tool` also passed wrappers, aliases and pyvim help
with credential/config reads blocked in that isolated probe (expected guard
warnings, not a live gateway config failure). This does not refresh existing
terminal snapshots: start a **new terminal session**. Bootstrap remains
create-missing-only; updating repository templates alone does not migrate existing
shell files or replace the mounted immutable seed policy.

## Verify in the main container

First inspect your inventory/playbook changes; never execute unreviewed user examples.
The official wrapper below drops to UID/GID 10000 and restores the gateway's scoped
PATH without displaying environment variables or credentials. Replace the namespace
and use your authorized kubectl transport/context.

```sh
kubectl -n NAMESPACE exec deployment/gateway -c gateway -- \
  /usr/bin/env PATH=/command:/usr/bin:/bin /command/with-contenv \
  /opt/hermes/docker/main-wrapper.sh /bin/sh -ec '
    id
    export UV_PYTHON_INSTALL_DIR=/opt/data/uv/python UV_CACHE_DIR=/opt/data/uv/cache
    export UV_LINK_MODE=copy PYTHONDONTWRITEBYTECODE=1
    cd /opt/data/workspace/ansible
    /opt/data/uv/bin/uv --no-cache pip check --python /opt/data/addon-venv/bin/python
    ansible --version
    ansible-inventory --graph
    ansible-playbook --syntax-check playbooks/ping-local.yml
    ansible-playbook playbooks/ping-local.yml -e ansible_python_interpreter=/opt/data/addon-venv/bin/python
  '
```

Expected recap: `localhost: ok=1 changed=0 unreachable=0 failed=0`.
The expanded dependency smoke also tests real module-documentation resolution,
an unknown FQCN, a synthetic local managed-interpreter import failure, constrained
uv dry-run/conflict refusal and repeat preservation; it performs no Galaxy install
or remote Ansible execution.
An existing user's `interpreter_python=auto_silent` is preserved; the explicit
playbook argument makes this acceptance check use the pinned addon interpreter.
A second bootstrap can be invoked through the same wrapper with
`/opt/hermes/.venv/bin/python -I -B /opt/ansible-bootstrap/ansible_bootstrap.py`.
It must report a matching environment and **0 files created**.

Local checks: `python3 -B -m unittest discover -s tests -p 'test_*.py'` and the
network-enabled `python3 -B tests/ansible_smoke.py` (UID/GID 10000). The latter uses
and removes a disposable sandbox, installs real packages, and compares file bytes
and mtimes across a second run, including a simulated operator edit.

## Disable and limits

Select `disabled` in the walkthrough, or save with
`HERMES_SETUP_ANSIBLE_BOOTSTRAP=disabled ./configure.sh --non-interactive`,
then run normal `install.sh` and approve its plan. This removes the
init/PATH integration, **not** installed packages, templates, user data or the
Ansible ConfigMap. Removal/cleanup is a separate operator decision; there is no
uninstaller or automatic package upgrade. Normal install also
accepts the reviewed pre-skill policy `gateway-ansible-925d41c6f39af8cc` and
pre-AGENTS policy `gateway-ansible-190e41d846b8d1a0`, and pre-dependency policy
`gateway-ansible-eeedd504835abd5b`, validates the full content
digest and the existing release, and moves to the new content-addressed seed
policy with one gateway restart. The old ConfigMap is
retained; all existing files, auth/provider state and PVCs are preserved. Unknown
policy revisions or drift stop without overwrite. General migrations remain unsupported.
A repeat reconcile/install is read-only.

Historical acceptance of the prior **36-package policy (without pyvim)**: it was validated through the
approved fresh k3s installation on empty home/workspace PVCs, together with OIDC
and explicitly enabled outgoing SSH generation. All pinned versions, the 15 extra
imports and pip check passed as UID/GID 10000. Native skill discovery and scoped
`AGENTS.md` context loading passed with credential/config reads blocked in the
acceptance process. Inventory, syntax check and localhost ping passed (`ok=1`,
`changed=0`, `unreachable=0`, `failed=0`). A second bootstrap created zero files;
addon/seed/SSH metadata and the public fingerprint remained unchanged. Repeat
configure/install/doctor changed no resource UID/resourceVersion. No remote
Ansible operation or provider setup is part of this validation.
