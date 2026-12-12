# Ansible workspace

This directory is the persistent Ansible home at `/opt/data/workspace/ansible`.
Read `README.md` and load the `tbo-ansible` skill when available before working here.

## Runtime

- Run Ansible from this directory using `/opt/data/ansible/bin/` wrappers.
- Use this project's `ansible.cfg`; review existing user customizations first.
- The addon environment is `/opt/data/addon-venv`, separate from Hermes Python.
- Do not activate the addon venv globally or change Hermes' Python environment.
- Keep roles in `roles/`, collections in `collections/`, inventory in `inventory/`, and playbooks in `playbooks/`.

## Safe validation

The supplied inventory contains only localhost. Review inventory and playbook targets before executing:

```sh
cd /opt/data/workspace/ansible
export ANSIBLE_CONFIG=/opt/data/workspace/ansible/ansible.cfg
/opt/data/ansible/bin/ansible --version
/opt/data/ansible/bin/ansible-inventory -i inventory/hosts.ini --graph
/opt/data/ansible/bin/ansible-playbook -i inventory/hosts.ini --syntax-check playbooks/ping-local.yml
/opt/data/ansible/bin/ansible-playbook -i inventory/hosts.ini --limit localhost playbooks/ping-local.yml
```

Expected supplied local ping recap: `ok=1 changed=0 unreachable=0 failed=0`.

## Boundaries

- Preserve existing user files; bootstrap creates missing files only.
- Do not read or print credentials, private keys, or expanded inventory variables.
- Remote execution, including check mode, requires explicit approval for the targets and action.
- Keep SSH host-key checking enabled. Do not assume remote users or sudo access.
- Do not generate SSH keys, install Galaxy dependencies, or upgrade the addon environment without approval.
- Container-local interpreter and temporary paths must be reviewed before adding remote targets.
