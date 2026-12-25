"""Explicit, offline repair of journaled portable files. Never restart or clear evidence."""
import fcntl
import hashlib
import inspect
import json
import os
import re

import maintenance_backup as backup
import persona_journal
import persona_snapshot as ps
import persona_transport as transport
from persona_writer import (MARKER, COMPONENTS, LIMIT, ValidationError, create, folder, folder_fd, publish, read,
                            records, require, safe, unique)


def _digest(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def _plan(journal, doc):
    require(type(journal['activation']) is bool and type(journal['metadata']) is bool)
    require(re.fullmatch('[a-f0-9]{32}', journal['operation_id']))
    encoded = (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode()
    require(_digest(encoded) == journal['snapshot_sha256'])
    changes = journal['changes']
    require(isinstance(changes, dict) and 0 < len(changes) <= 8192)
    for path, pair in changes.items():
        if path not in COMPONENTS:
            require(path.startswith('skills/') and path.count('/') >= 2 and journal['metadata'])
            safe(path[7:])
        require(set(pair) == {'old', 'new'} and pair['old'] != pair['new'])
        require(re.fullmatch('[a-f0-9]{64}', pair['new']))

    prior = records(doc['components'])
    for skill in doc['skills']:
        for name, data in records(skill['files']).items():
            prior['skills/' + skill['path'] + '/' + name] = data
    for path, pair in changes.items():
        require(_digest(prior.get(path)) == pair['old'])
    return prior


def _evidence(info, journal):
    changes = journal['changes']
    require(isinstance(info['paths'], list) and len(info['paths']) == len(set(info['paths'])))
    paths = set(info['paths'])
    extras = paths - changes.keys()
    require(changes.keys() <= paths and 'config.yaml' not in paths and not any(k.startswith('config_') for k in info))
    if journal['activation']:
        # A requested preference can be a no-op. Only the complete writer
        # marker and both exact hash maps can establish that no policy was staged.
        require(set(info) == {'installation_id', 'operation_id', 'stage', 'before_sha256',
                              'paths', 'previous_sha256', 'intended_sha256'})
        require(re.fullmatch(r'\.skill-stage-persona-[0-9a-f]{32}', info['stage']))
    require(not extras or (journal['metadata'] and extras <= {'skills/.usage.json', 'PERSONA_HANDOVER.md'}))
    if extras or 'previous_sha256' in info or 'intended_sha256' in info:
        for field, key in [('previous_sha256', 'old'), ('intended_sha256', 'new')]:
            values = info.get(field, {})
            require(values.keys() == paths and all(values[p] == v[key] for p, v in changes.items()))
            for path in extras:
                require((key == 'old' and values[path] is None) or re.fullmatch('[a-f0-9]{64}', values[path]))
    return extras


def _restore(home, owner, journal, doc):
    prior = _plan(journal, doc)
    changes = journal['changes']
    with folder_fd(home) as root:
        fcntl.flock(root, fcntl.LOCK_EX | fcntl.LOCK_NB)
        marker = read(root, MARKER)
        info = json.loads(marker, object_pairs_hook=unique)
        require(info['installation_id'] == journal['installation_id'] == owner)
        require(info['operation_id'] == journal['operation_id'])
        require(info['before_sha256'] == journal['snapshot_sha256'])
        current = {}
        retained = []
        for path in sorted(_evidence(info, journal)):
            current[path] = _digest(read(root, path))
            require(current[path] in (info['previous_sha256'][path], info['intended_sha256'][path]))
            if current[path] is not None and info['previous_sha256'][path] is None:
                retained.append(path)
        restore = []
        for path, pair in changes.items():
            old = prior.get(path)
            data = read(root, path)
            require(data == old or _digest(data) == pair['new'])
            current[path] = _digest(data)
            if data != old:
                (retained if old is None else restore).append(path)

        def verify():
            require(read(root, '.hermes-setup-id', 64) == owner.encode())
            require(read(root, MARKER) == marker)
            for path, expected in current.items():
                require(_digest(read(root, path)) == expected)

        verify()
        if restore:
            scratch = '.skill-stage-recover-' + os.urandom(16).hex()
            os.mkdir(scratch, 0o700, dir_fd=root)
            with folder(root, scratch) as stage:
                for i, path in enumerate(restore):
                    create(stage, str(i), prior[path])
                verify()
                for i, path in enumerate(restore):
                    parent, _, name = path.rpartition('/')
                    with folder(root, parent) as dest:
                        displaced = read(dest, name)
                        require(displaced is not None and _digest(displaced) == current[path])
                        publish(stage, str(i), dest, name, displaced, prior[path])
                    current[path] = changes[path]['old']
                verify()
            os.rmdir(scratch, dir_fd=root)
            os.fsync(root)
        return dict(restored=restore, retained=retained)


def _script():
    # Only local source is code. Snapshot bytes and journal values travel on stdin.
    header = ('from contextlib import contextmanager, ExitStack\n'
              'import ctypes, fcntl, hashlib, json, os, re, stat, sys\n'
              f'LIMIT = {LIMIT!r}\nMARKER = {MARKER!r}\nCOMPONENTS = {COMPONENTS!r}\n')
    functions = (ValidationError, require, unique, folder, folder_fd, read, create, records, safe, publish,
                 _digest, _plan, _evidence, _restore)
    code = header + '\n'.join(inspect.getsource(f) for f in functions) + """
try:
    require(os.geteuid() == 10000 and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode)
    os.umask(0o077)
    data = sys.stdin.buffer.read((384 << 20) + 1)
    require(len(data) <= (384 << 20))
    journal, doc = json.loads(data, object_pairs_hook=unique)
    result = _restore('/opt/data', sys.argv[1], journal, doc)
    print(json.dumps([journal['operation_id'], result]))
except Exception:
    sys.exit(1)
"""
    compile(code, 'persona_recover.py', 'exec')
    return code


def _stopped(client, path, journal):
    owner = client.c['installation_id']
    image = client.c.get('image', client.app.IMAGE)
    ns, dep, uid = journal['target']
    require(len(ns) == 4 and ns[0] and ns[1:3] == [owner, 'Active'] and not ns[3].startswith('pending:'))
    require(uid and dep[0] and dep[1] == owner and dep[2] == dep[3] and dep[2].isdecimal())
    require(dep[4:] == ['1', '1', 'gateway', image, 'home'] and type(journal['replicas']) is int
            and journal['replicas'] == 1)
    stopped = transport._check(client, path, journal['target'])
    generation = int(dep[2]) + 1  # Only the original scale-to-zero is permitted.
    status = stopped['status']
    require(stopped['metadata']['generation'] == generation == status['observedGeneration'])
    require(stopped['spec']['replicas'] == 0 and not any(status.get(k, 0) for k in
            ('replicas', 'readyReplicas', 'availableReplicas', 'updatedReplicas', 'terminatingReplicas')))
    spec = stopped['spec']['template']['spec']
    gateway, = spec['containers']
    require(gateway['name'] == 'gateway' and gateway['image'] == image)
    home, = [v for v in spec['volumes'] if v['name'] == 'home']
    require(home['persistentVolumeClaim']['claimName'] == 'home')
    require([m for m in gateway['volumeMounts'] if m['name'] == 'home'] ==
            [{'name': 'home', 'mountPath': '/opt/data'}])
    return stopped


def _dispatch(client, path, journal, doc, body):
    app = client.app
    code = _script()
    data = json.dumps([journal, doc], allow_nan=False)
    require(len(data) <= 384 << 20)
    stopped = _stopped(client, path, journal)
    require(not transport._consumers(client))
    helper = client.create(body)
    uid = helper['metadata']['uid']
    name = 'pod/' + body['metadata']['name']

    def isolated():
        require(_stopped(client, path, journal)['spec'] == stopped['spec'])
        consumer, = transport._consumers(client)
        require(consumer['metadata']['uid'] == uid)
        live = transport._helper(client, body, uid)
        transport._trusted(app, body, live)
        require(live['status']['phase'] == 'Running')

    try:
        transport._trusted(app, body, helper)
        client.call('wait', '--for=condition=Ready', name, '--timeout=300s', timeout=330)
        require(persona_journal.pending(app, path) == journal)
        proof = persona_journal.bind(app, journal['snapshot_path'], doc)
        require(all(journal[k] == v for k, v in proof.items()))
        require(json.dumps([journal, doc], allow_nan=False) == data)
        isolated()
        reply = transport._execute(client, name, code, data)
        operation, result = json.loads(reply, object_pairs_hook=unique)
        require(operation == journal['operation_id'])
        require(set(result) == {'restored', 'retained'})
        allowed = dict(journal['changes'])
        if journal['metadata']:
            allowed.update({p: {'old': None} for p in ('skills/.usage.json', 'PERSONA_HANDOVER.md')})
        for key, paths in result.items():
            require(isinstance(paths, list) and len(paths) == len(set(paths)))
            require(all((allowed[p]['old'] is None) == (key == 'retained') for p in paths))
        isolated()
    finally:
        backup.delete_exact(client, 'pods', transport._helper(client, body, uid))
    require(_stopped(client, path, journal)['spec'] == stopped['spec'] and not transport._consumers(client))
    require(persona_journal.pending(app, path) == journal)
    return result


def recover(app, root, path, c, doc, journal):
    """Called by persona_journal.reconcile under the installer lock; never releases the journal."""
    name = ''
    try:
        require(journal['phase'] == 'apply-pending-verification')
        require(all(journal[k] == c[k] for k in ('installation_id', 'namespace', 'context')))
        require(doc['namespace'] == c['namespace'] and _digest(ps.encode_snapshot(doc)) == journal['snapshot_sha256'])
        _plan(journal, doc)
        if journal['activation']:
            print('Activation requested. Recovery requires proof of unchanged configuration; otherwise reconcile manually.')
        print('Offline recovery only. No restart. Policy, counters, handover and new files are retained.')
        for relative, pair in journal['changes'].items():
            print('Restore if replaced:' if pair['old'] else 'Keep if added:', ascii(relative))
        try:
            answer = input(f"Restore prior files on {c['namespace']}? Type destination namespace to confirm: ")
        except EOFError:
            answer = ''
        if answer != c['namespace']:
            print('Cancelled. Recovery evidence retained.')
            return 0
        client = backup.Client(app, c, c['namespace'])
        body = transport._pod(c, c.get('image', app.IMAGE))
        name = body['metadata']['name']
        result = _dispatch(client, path, journal, doc, body)
    except (Exception, KeyboardInterrupt):
        raise app.InputError('Offline recovery not verified. Keep gateway stopped. Inspect target, locks, '
                             'journal, .persona-import.json and helper ' + name + '. Changed or uncertain activation '
                             'requires manual reconciliation.') from None
    print('Offline portable file hashes verified. Restored:', len(result['restored']))
    for relative in result['retained']:
        print('Retained addition:', ascii(relative))
    print('Gateway remains stopped. Journal and marker retained. Reconcile manually before restart.')
    return 0
