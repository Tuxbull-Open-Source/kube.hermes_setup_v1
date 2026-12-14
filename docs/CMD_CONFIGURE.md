# configure.sh — choose and save installation settings

Run from the checkout as the installation operator. Configure writes local settings, not Kubernetes resources. Interactive discovery may read the selected cluster; unattended mode does not contact it.

```sh
./configure.sh --help
./configure.sh                         # Create or review .state/instance.json
```

To explore without touching an existing configuration, use a **new private directory**. Do not install a second identity over an existing namespace.

```sh
qa_dir=$(mktemp -d)
./configure.sh --config "$qa_dir/instance.json"
```

## What the menu looks like

Illustrative existing OIDC installation, with example values. Fresh installations have a **Starter** section first; saved installations do not offer to reseed. On a short terminal the list scrolls.

```text
Setup menu
* required   <missing> = not set
1. Context
   Execution: local
   *Context: default
2. Kubernetes
   *Namespace: example-lab
   *Storage: local-path
   *Ingress: traefik
3. Application
   *URL: https://agent.example.org
   *Capacity: 10Gi
   Trusted proxies: loopback only
4. Options
   Ansible: enabled
   SSH keys: enabled
   Skill approval: True
5. Authentication / SSO
   *Mode: oidc
   *Issuer: https://login.example.org
   *Client: example-agent
   Registration: acknowledged
6. Review and save
7. Cancel

Up/Down or number; Enter selects; Esc goes back.
```

For example, press **5**, move down to **Client**, then press **Enter** to edit just that field. Use arrows for fixed choices and the `>` row for text. Esc backs out of the current edit. Switching to native login replaces the OIDC fields with **Username**. Acknowledging a client registration does not register it or test the login.

On first setup, **Stock** adds no role files. **Architect** and **Administrator** suggest Ansible and SSH; either can be disabled. An explicit answer-file or environment setting takes precedence over that suggestion. See the [profile catalog](../examples/profiles/bootstrap-profiles.json) and [Ansible add-on](MANUAL_ANSIBLE.md).

Choose **Review and save → Save configuration** to validate and write the file. The wizard prints the saved non-secret settings. Incomplete or inconsistent settings are not saved. Installation is a separate command.

## Supply answers from a file

```sh
./configure.sh --from answers.json                    # Pre-fill, then review interactively
./configure.sh --non-interactive --from answers.json  # Validate and save without prompting
```

Use supported environment values over JSON answers, JSON over saved settings, and saved settings over defaults. Keep passwords and private keys out of the answers file. See [field names and precedence](../OPERATIONS.md#configure-inputs-and-desired-state) and the [installation quickstart](../README.md#2-install).
