# Ansible home

`/opt/data/workspace/ansible` is the persistent Ansible project directory
("ansible-home"), not another package, virtualenv or service. Workspace is an
ordinary directory on the single home PVC at `/opt/data`, alongside the addon
runtime and Hermes skills.

| Path | Purpose |
| --- | --- |
| `ansible.cfg` | Project configuration; use this directory as cwd |
| `requirements.txt` | Writable, approval-only controller Python additions; never auto-installed |
| `inventory/hosts.ini` | Initially localhost only, local connection |
| `playbooks/ping-local.yml` | Local ping example; no fact gathering |
| `roles/`, `roles/requirements.yml` | Workspace roles and explicit dependencies |
| `collections/`, `collections/requirements.yml` | Workspace collections and explicit dependencies |
| `group_vars/`, `host_vars/` | Variable placeholders; respect Ansible inventory/playbook variable discovery |

Baseline Python requirements are pinned in the immutable installer policy at
`/opt/ansible-bootstrap/requirements.txt`; the separate writable project
`requirements.txt` records approved additions and is never overwritten. Read the
`tbo-ansible` skill's missing-module decision tree before installing anything: first
diagnose FQCN/collection resolution versus Python imports, then controller versus
managed/delegated interpreter. Missing baseline dependencies stop bootstrap without
repair; upgrading an existing venv needs a separately approved constrained plan.

No Galaxy requirements are installed automatically. The `ansible` distribution
already includes bundled collections. Top-level variable placeholders are not a
promise that arbitrary variables there are automatically loaded by every playbook.

The `tbo-ansible` skill is seeded at `/opt/data/skills/tbo-ansible/SKILL.md`
for the default Hermes instance (`HERMES_HOME=/opt/data`). Named profile skill
stores are not modified. Load this README explicitly if the skill is unavailable
in your profile. Existing context files are never overwritten.

## Local checks

Review the files first, especially after operator customization. These commands
are intended only for the supplied localhost inventory/playbook:

```sh
cd /opt/data/workspace/ansible
export ANSIBLE_CONFIG=/opt/data/workspace/ansible/ansible.cfg
/opt/data/ansible/bin/ansible --version
/opt/data/ansible/bin/ansible-inventory -i inventory/hosts.ini --graph
/opt/data/ansible/bin/ansible-playbook -i inventory/hosts.ini --syntax-check playbooks/ping-local.yml
/opt/data/ansible/bin/ansible-playbook -i inventory/hosts.ini --limit localhost playbooks/ping-local.yml
```

Expect the local ping recap to show `ok=1 changed=0 unreachable=0 failed=0`.
Never print expanded inventory (`--list` or `--vars`) or credential files.
Remote execution, including check mode, needs explicit target/action approval.
Keep host-key checking enabled; do not assume a remote user or sudo access.

## Runtime and preservation

Wrappers under `/opt/data/ansible/bin` invoke `/opt/data/addon-venv/bin`:
Ansible 15.1.0, ansible-core 2.22.1, pyvim 3.0.3, managed Python 3.13.18;
uv 0.13.14 is `/opt/data/uv/bin/uv`. The launcher includes both wrapper directories.
Agent terminal HOME is `/opt/data/home`, not passwd home `/opt/data`. Optional
SSH bootstrap links `home/.ssh -> ../.ssh` to the canonical existing identity;
never duplicate keys or disable host-key checking. Create-missing shell defaults
provide `ll` = `ls -l`, `vim` = `pyvim`, `cda` = `cd /opt/data/workspace/ansible`.
The persistent native local terminal snapshots aliases; raw `bash -c` does not
source startup files. Verify `command -v ansible uv python pyvim` and
`alias ll vim cda`; custom startup files and older policies may differ.
Do not activate this venv or prepend its `bin` to the global PATH; Hermes uses
its own `/opt/hermes/.venv/bin/python`. The supplied config pins local execution
to the addon Python. Review interpreter and remote-temp settings before adding
remote hosts: those container paths are not assumed to exist remotely.
`/opt/data/ansible/tmp` and `/opt/data/ansible/cp` are private runtime directories.

Bootstrap creates only missing files when Ansible is enabled. Repeated bootstrap
preserves custom files; disabling retains all data and the skill. Existing
user files may therefore differ from these defaults. Dependency upgrades and
removal require a separate operator decision.
