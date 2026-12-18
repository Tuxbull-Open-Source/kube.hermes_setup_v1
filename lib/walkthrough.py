"""Interactive-only, read-only configuration suggestions. No deployment operations."""
import ipaddress
import os
import re
import selectors
import shlex
import signal
import stat
import subprocess
import time
from pathlib import Path

SSH_TARGET = r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*"
CONTEXT = r"[\w][\w.:@/-]{0,240}"
NAME = r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?"
DISCOVERY_SECONDS = 8
DISCOVERY_BYTES = 65536


def bounded_read(command):
    """Cap elapsed time and captured bytes; never inherit a prompt's stdin."""
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, start_new_session=True) as process:
        try:
            data = bytearray()
            deadline = time.monotonic() + DISCOVERY_SECONDS
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise ValueError('Discovery timeout')
                    chunk = os.read(process.stdout.fileno(), min(4096, DISCOVERY_BYTES + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > DISCOVERY_BYTES:
                        raise ValueError('Discovery output limit')
            if process.wait(timeout=max(0.001, deadline - time.monotonic())) != 0:
                raise ValueError('Discovery failed')
            return data.decode('utf-8')
        finally:
            # Include SSH/kubectl descendants on timeout, cancellation or output overflow.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()


def discover(c, kind):
    """Allowlisted field projections only; never fetch kubeconfig/Secret objects."""
    if kind == 'context':
        command = ['kubectl', 'config', 'get-contexts', '-o', 'name']
    else:
        if not re.fullmatch(CONTEXT, c.get('context', ''), re.ASCII):
            return []
        projections = {
            'storage_class': ('storageclass', 'NAME:.metadata.name,DEFAULT:.metadata.annotations.storageclass\\.kubernetes\\.io/is-default-class,LEGACY:.metadata.annotations.storageclass\\.beta\\.kubernetes\\.io/is-default-class'),
            'ingress_class': ('ingressclass', 'NAME:.metadata.name,DEFAULT:.metadata.annotations.ingressclass\\.kubernetes\\.io/is-default-class'),
        }
        command = ['kubectl', '--context', c['context'], '--request-timeout=5s', 'get']
        if kind == 'trusted_proxies':
            command += ['nodes', '-o', 'jsonpath={range .items[*]}{.spec.podCIDRs[*]}{" "}{.spec.podCIDR}{"\\n"}{end}']
        else:
            resource, columns = projections[kind]
            command += [resource, '--no-headers', '-o', 'custom-columns=' + columns]
    try:
        text = read_projection(c, command)
        # Do not echo raw tool output, stderr, malformed values or terminal controls.
        if any(not ch.isprintable() and ch not in '\n\t\r' for ch in text):
            raise ValueError('Invalid discovery output')
        return text.splitlines()
    except (OSError, ValueError, subprocess.SubprocessError):
        print('Discovery unavailable; enter a reviewed value manually (lookup hint below).')
        return []


def read_projection(c, command):
    """Use the walkthrough transport without turning a failed read into an empty result."""
    if c.get('ssh_target'):
        if not re.fullmatch(SSH_TARGET, c['ssh_target']) or not usable_key(c.get('ssh_identity', '')):
            raise ValueError('SSH discovery unavailable')
        command = ['ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
                   '-o', 'ConnectTimeout=5', '-o', 'ConnectionAttempts=1',
                   '-i', c['ssh_identity'], c['ssh_target'], shlex.join(command)]
    return bounded_read(command)


def suggestion(c, key, legacy=False):
    if key == 'context':
        print('Kubernetes context is the cluster/user connection, not the deployment namespace.')
        rows = discover(c, key)
        values = sorted({row for row in rows if re.fullmatch(CONTEXT, row, re.ASCII)})
        print('Hint: kubectl config get-contexts')
        if values:
            print('Available contexts: ' + ', '.join(values))
        return values[0] if len(values) == 1 else ''
    if key in ('storage_class', 'ingress_class'):
        storage = key == 'storage_class'
        print('StorageClass is the existing Kubernetes storage provisioner used to create persistent volumes.'
              if storage else 'IngressClass is the existing ingress controller routing browser requests to the Webapp.')
        rows = discover(c, key)
        values = {}
        for row in rows:
            fields = row.split()
            if fields and re.fullmatch(NAME, fields[0]) and all(v in ('true', 'false', '<none>') for v in fields[1:]):
                values[fields[0]] = 'true' in fields[1:]
        print('Hint: kubectl get ' + ('storageclass' if storage else 'ingressclass'))
        for name, default in sorted(values.items()):
            print('  ' + name + (' (cluster default)' if default else ''))
        defaults = [name for name, default in values.items() if default]
        if len(values) == 1:
            return next(iter(values))
        if len(defaults) == 1:
            return defaults[0]
        if len(values) > 1:
            print('No unique default; select a class explicitly.')
        return ''
    if key == 'trusted_proxies':
        values = set()
        # Do not expand an absent legacy trust field simply by accepting all defaults.
        if key not in c and not legacy:
            for row in discover(c, key):
                for value in row.split():
                    try:
                        network = ipaddress.ip_network(value, strict=True)
                        if network.prefixlen and not network.is_multicast and not network.is_unspecified:
                            values.add(str(network))
                    except ValueError:
                        pass
        print('Hint: kubectl get nodes -o custom-columns=NAME:.metadata.name,PODCIDRS:.spec.podCIDRs')
        print('Docs: README.md#trusted-proxy-network')
        if len(values) > 1:
            print('Multiple Pod CIDRs; enter reviewed proxy ranges explicitly, or retain loopback-only trust.')
        return next(iter(values)) if len(values) == 1 else ''
    if key == 'public_url':
        print('Browser address used for the Ingress hostname and login redirects; you must already provide DNS and a valid certificate.')
    return ''



def usable_key(value):
    """Inspect local file metadata only; never open a private key."""
    path = Path(value)
    try:
        info = path.stat()
        return (path.is_absolute() and stat.S_ISREG(info.st_mode)
                and info.st_uid == os.getuid() and info.st_mode & 0o077 == 0
                and os.access(path, os.R_OK))
    except OSError:
        return False


def transport(c, prompt=None):
    if prompt is None:
        prompt = input
    print("\nChoose where kubectl runs. On the Kubernetes administration host, normally use local.\n"
          "Remote SSH is for the installer, not Webapp login or the Hermes agent's outgoing identity.")
    default = c.get('ssh_target', 'local')
    while True:
        target = prompt(f"Where should kubectl run (local/user@host) ? [{default}]: ").strip() or default
        if target == 'local':
            c.pop('ssh_target', None)
            c.pop('ssh_identity', None)
            return
        if re.fullmatch(SSH_TARGET, target):
            break
        print("Invalid SSH target. Enter local or user@host (no options, spaces or shell syntax).")
    c['ssh_target'] = target
    default = c.get('ssh_identity', '')
    if not usable_key(default):
        default = next((str(Path.home() / '.ssh' / name)
                        for name in ('id_ed25519', 'id_ecdsa', 'id_rsa')
                        if usable_key(str(Path.home() / '.ssh' / name))), '')
    print("\nThis local private-key file authenticates the installer to the remote kubectl host, not the Hermes agent.\n"
          "Hint: ls -la ~/.ssh/")
    while True:
        suffix = f" [{default}]" if default else ''
        value = prompt(f"SSH private key file for {target} (absolute path){suffix}: ").strip() or default
        if usable_key(value):
            c['ssh_identity'] = value
            return
        print("Use an existing readable absolute private-key path owned by you with private permissions (0600 or stricter).")
