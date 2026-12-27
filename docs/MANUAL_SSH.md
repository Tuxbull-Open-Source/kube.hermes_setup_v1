# Native outgoing SSH identity and agent HOME

Outgoing SSH key generation is independent of Ansible and defaults to disabled.
Interactive specialist starters suggest enabling it. Choose **Options → SSH keys**
in `./configure.sh` or use `HERMES_SETUP_SSH_KEYGEN=enabled ./configure.sh --non-interactive`
with an existing configuration. Saving does not generate a key. Follow the
[target-specific next steps](CMD_CONFIGURE.md#colors-and-next-steps). On an existing
gateway, review the plan and expected restart before applying a change. Disabling
generation does not revoke remote access or delete keys.

## One persistent identity, two home conventions

The canonical directory is **`/opt/data/.ssh`** on the home PVC. The enabled SSH
bootstrap creates **`/opt/data/home/.ssh -> ../.ssh`**, never copies or moves keys.
Default files remain `/opt/data/.ssh/id_ed25519` and `id_ed25519.pub`. Native SSH,
Git and Ansible need no per-call absolute identity override. Agent `~/.ssh` reaches
the same files. No SSH config, global HOME change, image build or extra PVC is used.

This is deliberate compatibility with official **v1.0.2**, commit
`750c82d8c6ea29fe0d431cd71d4baef86692eb64`:

- [Dockerfile](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/Dockerfile)
  creates `hermes` UID 10000 with passwd home `/opt/data` and includes OpenSSH.
- [main-wrapper.sh](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/docker/main-wrapper.sh)
  exports `HOME=/opt/data` and drops privileges. App/provider/Codex paths remain unchanged.
- [hermes_constants.py](https://github.com/NousResearch/hermes-agent/blob/v1.0.2/hermes_constants.py)
  `get_subprocess_home()` gives `/opt/data/home` for default `terminal.home_mode: auto`
  in this container. Shell tilde therefore differs from passwd home.
- OpenSSH uses passwd home for its user config and tilde expansion, not shell HOME.
  `ssh -G example.com` reports `identityfile ~/.ssh/id_ed25519` and
  `userknownhostsfile /opt/data/.ssh/known_hosts /opt/data/.ssh/known_hosts2`.
  `-G` exits after configuration output, before loading identities or connecting.
  See [OpenSSH ssh.c](https://github.com/openssh/openssh-portable/blob/V_10_0_P1/ssh.c)
  (`process_config_files`, `config_test`, `tilde_expand_paths`).

The compatibility link is installer-specific, not an upstream-required layout.
Named profiles and custom terminal HOME modes are not provisioned automatically;
the outgoing identity remains shared by the OS user. Hermes' remote SSH terminal
backend (`TERMINAL_SSH_*`) is separate. The operator's installer transport key is
also separate. The installer checks its metadata and OpenSSH uses it for transport;
it is never copied into the gateway.

## Future key comments

New keys use `hermes-<namespace>` from the installer's configured namespace:
namespace `test` produces `hermes-test`. Bootstrap requires an explicit
`--namespace` (also for preflight), validates the Kubernetes DNS label, and never
infers it from environment variables. Canonical filenames remain `id_ed25519`
and `id_ed25519.pub`. Existing keys and comments, including `hermes-instance`,
are preserved unchanged even if bootstrap receives a different namespace.
An approved bootstrap policy update does not rotate a live key or rewrite its comment.

## Create-only and fail-closed behavior

- Generation runs as UID 10000. New directory/private/public modes are
  0700/0600/0644. The Ed25519 key has an empty passphrase for noninteractive use;
  protect the PVC and backups and enroll public keys only under your own policy.
- Existing canonical `.ssh` must be a real runtime-owned 0700 directory. The
  only supported link is runtime-owned `home/.ssh -> ../.ssh`; all its ancestors
  must be real directories, and the agent home must not be group/world writable.
  Generation still uses the real canonical path, never a symlink destination.
- Any other alias, symlinked parent, existing second `.ssh` directory (even empty),
  file collision or unsafe permissions stops before changes. Two nonempty SSH
  directories are never merged. Preserve them and ask the operator to resolve them.
- Existing pairs are preserved by metadata inspection, without reading private
  contents or deriving their public halves. Partial pairs stop. Custom key/config
  filenames skip generation; config contents are never inspected. Only ordinary
  `known_hosts`, `known_hosts.old`, `authorized_keys` are allowed alongside a new pair.
  Hardlinks, nested directories, symlink entries and special files stop.
- Exclusive `.hermes-keygen-pending` staging and no-overwrite publication preserve
  evidence of incomplete generation. A failed/interrupted run never regenerates
  automatically. Existing permissions are not silently repaired.
- No host-key checking relaxation, SSH configuration, forwarding, enrollment or
  remote SSH/Ansible execution. Disabling removes integration, not persistent data.
  If both keys are intentionally removed while enabled, a future init may generate
  a new pair: disable first if that is not desired.

## PATH and shell behavior

See [Ansible runtime and shell guide](MANUAL_ANSIBLE.md#native-terminal-path-and-shell-startup).
After seeding shell files, the Ansible bootstrap creates
`/opt/data/.profile -> /opt/data/home/.profile` only when the source is a regular
UID-10000-owned file and the destination is absent. It runs as UID/GID 10000,
checks metadata only, and never reads, executes or replaces the source profile.
Existing destinations, including custom or dangling symlinks, remain untouched;
missing sources are skipped and symlinked sources/parents are rejected. Repeats
leave the link unchanged. This exposes the profile to login shells that select
`.profile` (Bash may prefer `.bash_profile` or `.bash_login`); it does not make
noninteractive shells automatically load the profile.

PATH is inherited through the vendor launcher rather than relying on `.bashrc`.
Addon Python never enters PATH. The optional Ansible seed creates missing shell
files containing the requested aliases; custom files remain untouched.

## Verification and current deployment boundary

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
python3 -B tests/native_environment_smoke.py
```

The second command requires UID/GID 10000, package download access, the extracted
v1.0.2 rootfs at `.qa/image` and `.qa/proot-static`. Run it only in an approved
test environment. It installs the pinned addon into a disposable home, verifies pyvim
help, repeat metadata and public fingerprint, and calls the image's **actual
`tools.terminal_tool.terminal_tool`** as UID 10000. It is not a synthetic subprocess
environment test or an authenticated user session. A Python audit hook blocks
credential/config/private-key opens before native imports. `ssh -G` is offline;
no target authentication is attempted. Disposable homes are removed afterward.

## Validation boundary

On the installed gateway, `./doctor.sh` checks enabled SSH metadata and the home
link, not whether the keys match or a remote server accepts them. See
[maintenance validation](CMD_MAINTENANCE.md#validation-and-remaining-acceptance)
for current single-PVC recovery evidence, including preserved identities.
End-user authenticated sessions and remote SSH access remain separate operator acceptance.
Earlier deployments: see [guide](../archive/bevore_v0.3.0_deployment.md).
