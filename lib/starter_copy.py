"""Standalone first-install helper; executed only in a temporary pre-gateway Pod."""
import base64
import hashlib
import json
import os
import re
import sys
import zlib
from pathlib import Path


def bundle_digest(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def encode(files):
    # Encode raw text to prevent Kubelet variable expansion in command arguments.
    raw = json.dumps(files, sort_keys=True).encode()
    return base64.b64encode(zlib.compress(raw)).decode('ascii')


def decode(payload):
    return json.loads(zlib.decompress(base64.b64decode(payload, validate=True)))


def validate_files(files):
    for name, text in files.items():
        parts = name.split('/')
        if (not isinstance(text, str) or not (name == 'SOUL.md' or
                (len(parts) >= 2 and parts[0] == 'workspace' and parts[1] != 'ansible' and
                 all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._-]*', p) for p in parts[1:])) or
                (len(parts) >= 3 and parts[0] == 'skills' and parts[1].startswith('tbo-') and
                 parts[1] != 'tbo-ansible' and all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._-]*', p) for p in parts)))):
            raise ValueError('Unsafe or unowned starter destination: ' + name)


def deliver(home, identity, token, role, files, *, runtime=False):
    validate_files(files)
    if not re.fullmatch('[a-f0-9]{32}', token) or home.is_symlink() or not home.is_dir():
        raise ValueError('Invalid first-install token or volume root.')
    record = json.dumps({'schema': 1, 'installation_id': identity, 'token': token, 'role': role,
                             'sha256': bundle_digest(files), 'paths': sorted(files)}, sort_keys=True)
    pending = home / ('.hermes-starter-pending-' + hashlib.sha256(record.encode()).hexdigest())
    receipt = home / '.hermes-starter-receipt'
    empty = all(p.name == 'lost+found' for p in home.iterdir())
    if runtime:
        # Never change ownership on a nonempty volume. Drop all root access before copying.
        if empty:
            os.chown(home, 10000, 10000)
            os.chmod(home, 0o700)
        os.setgroups([])
        os.setgid(10000)
        os.setuid(10000)
    if receipt.is_symlink() or pending.is_symlink():
        raise ValueError('Unsafe starter journal.')
    if receipt.exists():
        manifest = receipt / 'manifest.json'
        if manifest.is_symlink() or not manifest.is_file() or manifest.read_text() != record:
            raise ValueError('Unrelated completed starter installation; refusing adoption.')
        return
    if empty:
        pending.mkdir(mode=0o700)
    elif not pending.is_dir():
        raise ValueError('Refusing to seed a nonempty or previously initialized volume.')

    def publish(path, text):
        for parent in reversed(path.parents):
            if home not in parent.parents:
                continue
            if parent.is_symlink():
                raise ValueError('Unsafe starter destination directory.')
            parent.mkdir(mode=0o700, exist_ok=True)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('Unsafe starter destination.')
        if path.exists():
            return  # operator data and completed publications are never overwritten
        stage = pending / '.writing'
        stage.unlink(missing_ok=True)  # private transaction, no gateway or other helper writer
        with stage.open('xb') as f:
            f.write(text.encode())
            f.flush()
            os.fsync(f.fileno())
        os.link(stage, path)  # exclusive publication; never expose a partial file
        stage.unlink()

    for name, text in sorted(files.items()):
        publish(home / name, text)
    publish(home / '.hermes-setup-id', identity)
    if (home / '.hermes-setup-id').read_text() != identity:
        raise ValueError('Home identity mismatch.')
    publish(pending / 'manifest.json', record)
    if (pending / 'manifest.json').read_text() != record:
        raise ValueError('Starter transaction metadata mismatch.')
    (pending / '.writing').unlink(missing_ok=True)
    pending.rename(receipt)


if __name__ == '__main__':
    os.umask(0o077)
    deliver(Path('/opt/data'), *sys.argv[1:4], decode(sys.argv[4]), runtime=True)
