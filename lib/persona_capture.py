"""Explicit online export transport only. No inventory, plan, or write side effects."""
import json
from pathlib import Path
import re
import subprocess

import persona_snapshot as ps
import maintenance_release
import skill_catalog
import skill_inspect
import skill_live
import skill_runtime as rt
from skill_transport import gateway
import starter_copy
from skill_selection import selected_files


def _program():
    # Send trusted checkout modules via stdin, never load Python from the PVC.
    # Separate namespaces keep runtime's inventory entry point dormant.
    program = ['import sys, types']
    for name in ('skill_runtime', 'persona_snapshot'):
        source = Path(__file__).with_name(name + '.py').read_text(encoding='utf-8')
        program.extend([f'module = sys.modules[{name!r}] = types.ModuleType({name!r})',
                        f'exec({source!r}, module.__dict__)'])
    program.append(Path(__file__).with_name('persona_probe.py').read_text(encoding='utf-8'))
    return '\n'.join(program)


def _installer_version(root):
    # Local checkout evidence only, not a publication check or a gateway claim.
    try:
        git = skill_inspect._git
        if git(root, 'rev-parse', '--show-toplevel') != str(Path(root).resolve()):
            return None
        commit = git(root, 'rev-parse', 'HEAD')
        if not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', commit):
            return None
        if git(root, 'status', '--porcelain', '--untracked-files=normal', '--ignore-submodules=none'):
            return None
        tags = [t for t in git(root, 'tag', '--points-at', commit).splitlines()
                if len(t) <= 128 and maintenance_release.version(t)]
        return tags[0].removeprefix('v') if len(tags) == 1 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def capture(app, root, c, *, note=None):
    """Return validated installed data only. Caller handles warning and publication."""
    namespace = c['namespace']
    ps.validate_snapshot(ps.new_snapshot(namespace, note=note))
    try:
        state = skill_catalog.InitialSelection(root, c.get('starter_role', 'none'))
        catalog = dict.fromkeys(sorted(state.entries))
        before = skill_live.identity(app, c)
        image = c.get('image') or app.IMAGE
        pin = re.fullmatch(r'docker\.io/nousresearch/hermes-agent:v([0-9]+\.[0-9]+\.[0-9]+)@sha256:[0-9a-f]{64}', image)
        build = pin[1] if pin and pin[1] in rt.NATIVE_COMMITS else 'unsupported'
        if build != 'unsupported' and state.selection:
            # Only attest a reproducible delivery, not a mere catalog match.
            match = re.fullmatch(r'complete:[0-9a-f]{32}:([a-z0-9-]+):([0-9a-f]{64})', before[0][3])
            if (match and match[1] == state.role and
                    starter_copy.bundle_digest(selected_files(app, root, state)) == match[2]):
                for name in state.selection:
                    catalog[name] = skill_catalog.digest(state.entries[name].files)
        raw = gateway(app, c, _program(), c['installation_id'], namespace, json.dumps(catalog),
                      build, timeout=60)
        if before != skill_live.identity(app, c):
            raise ValueError('Changed target')
        if not isinstance(raw, str) or len(raw) > ps.MAX_BYTES:
            raise ValueError('Invalid response')
        doc = ps.decode_snapshot(raw.encode('utf-8'))
        if doc['namespace'] != namespace or doc.get('note') is not None:
            raise ValueError('Wrong response')
        doc['note'] = note
        # Only the version from the identity-checked image, never its registry.
        version = re.search(r':v?([0-9]+\.[0-9]+\.[0-9]+)(?:@sha256:[0-9a-f]{64})?$', image)
        if doc.get('capabilities') is not None:
            doc['capabilities']['installer_version'] = _installer_version(root)
            doc['capabilities']['hermes_version'] = version[1] if version else None
        ps.encode_snapshot(doc)  # Final schema, integrity and formatted byte limit including note.
        return doc
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, app.InputError):
        raise app.InputError('Incomplete persona capture. Check gateway identity, access, size limits and '
                             'concurrent edits, then retry.') from None
