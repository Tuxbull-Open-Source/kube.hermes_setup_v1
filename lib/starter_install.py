"""One-shot Pod orchestration. The gateway has no dependency on starter sources."""
import json
import re
import secrets
import time
from pathlib import Path

import reconcile
import starter_copy

ANNOTATION = 'hermes-setup-starter'
CLAIM = 'hermes-setup-starter-claim'
POD = 'gateway-first-install'


def preflight(app, c, config=None):
    try:
        from skill_selection import resolve
        files = resolve(app, Path(__file__).resolve().parents[1], config, c)
        starter_copy.validate_files(files)
    except ValueError as exc:
        raise app.InputError(str(exc)) from None
    # A Linux exec argument must fit in 32 pages (including its NUL).
    app.require(len(starter_copy.encode(files)) < 120000, 'Starter exceeds single-argument delivery limit.')
    return files


def plan(app, c, objects, exists, gateway, *, config=None):
    if gateway:
        return None  # active or restored deployment: do not even read the catalog
    if exists:
        value = app.lookup(c, 'namespace', c['namespace'], ['metadata.annotations.' + ANNOTATION])
        if value.startswith('complete:') and value != 'complete:none':
            app.require(app.object_exists(c, app.resource(c, 'PersistentVolumeClaim', 'home')),
                        'Completed first-install home PVC is absent; restore the backup, not an empty claim.')
        if not value or value.startswith('complete:'):
            return None  # incomplete legacy or already sealed, never mint a fresh token
        match = re.fullmatch(r'pending:([a-f0-9]{32}):([a-z][a-z0-9]*(?:-[a-z0-9]+)*):([a-f0-9]{64})', value)
        app.require(match and match[2] == c.get('starter_role', 'none'),
                    'Pending first-install role differs; restore the original selection before resuming.')
        token, _, digest = match.groups()
        bound = app.lookup(c, 'namespace', c['namespace'], ['metadata.annotations.' + CLAIM])
        if bound:
            app.require(app.lookup(c, 'pvc', 'home', ['metadata.uid'], optional=True) == bound,
                        'First-install PVC was removed or replaced; refusing to create or seed replacement storage.')
    else:
        token = secrets.token_hex(16)
    files = preflight(app, c, config)
    if not files:
        app.require(not exists, 'Pending first-install sources changed; restore the original bundle to resume.')
        objects[0]['metadata']['annotations'][ANNOTATION] = 'complete:none'
        return None
    actual = starter_copy.bundle_digest(files)
    if exists:
        app.require(actual == digest, 'Pending first-install sources changed; restore the original bundle to resume.')
    value = ':'.join(('pending', token, c.get('starter_role', 'none'), actual))
    objects[0]['metadata']['annotations'][ANNOTATION] = value
    print('First install: copy ' + c.get('starter_role', 'none') + ' with temporary Pod/' + POD + '; remove it before gateway startup.', flush=True)
    return value, files


def namespace_uid(app, c, value):
    result = app.lookup(c, 'namespace', c['namespace'], ['metadata.uid', 'metadata.labels.' + app.OWNER,
                        'metadata.annotations.' + ANNOTATION, 'status.phase']).split('|')
    app.require(len(result) == 4 and result[0] and result[1:] == [c['installation_id'], value, 'Active'],
                'First-install namespace ownership or pending receipt changed.')
    return result[0]


def helper(app, c, value, files, claim_uid):
    command = ['/opt/hermes/.venv/bin/python', '-I', '-B', '-c', Path(starter_copy.__file__).read_text(),
               c['installation_id'], value.split(':')[1], c.get('starter_role', 'none'), starter_copy.encode(files)]
    obj = app.resource(c, 'Pod', POD, spec={
        'restartPolicy': 'Never', 'automountServiceAccountToken': False, 'enableServiceLinks': False,
        'securityContext': {'seccompProfile': {'type': 'RuntimeDefault'}},
        'containers': [{'name': 'copy', 'image': c.get('image', app.IMAGE), 'command': command,
                        'securityContext': {'allowPrivilegeEscalation': False, 'readOnlyRootFilesystem': True,
                                            'runAsUser': 0, 'capabilities': {'drop': ['ALL'],
                                            'add': ['CHOWN', 'FOWNER', 'SETUID', 'SETGID', 'DAC_OVERRIDE']}},
                        'volumeMounts': [{'name': 'home', 'mountPath': '/opt/data'}]}],
        'volumes': [{'name': 'home', 'persistentVolumeClaim': {'claimName': 'home'}}]})
    obj['metadata']['annotations'] = {ANNOTATION: value + ':' + claim_uid}
    return obj


def finish(app, c, transaction):
    value, files = transaction
    ns_uid = namespace_uid(app, c, value)

    def claim_uid():
        parts = app.lookup(c, 'pvc', 'home', ['metadata.uid', 'metadata.labels.' + app.OWNER,
                           'metadata.annotations.' + ANNOTATION]).split('|')
        app.require(len(parts) == 3 and parts[0] and parts[1:] == [c['installation_id'], value + ':' + ns_uid],
                    'Home PVC does not belong to this first-install transaction; no starter copy permitted.')
        return parts[0]

    uid = claim_uid()
    # Bind an observed PVC UID before permitting any volume writer. A restored or
    # recreated same-name claim with copied annotations is not our pending copy.
    before = reconcile.stamp(app, c, 'namespace', c['namespace'])
    bound = app.lookup(c, 'namespace', c['namespace'], ['metadata.annotations.' + CLAIM])
    app.require(before[0] == ns_uid and (not bound or bound == uid), 'Pending first-install PVC identity changed.')
    if not bound:
        reconcile.patch_object(app, c, 'namespace', c['namespace'], before, [
            {'op':'test', 'path':'/metadata/annotations/' + ANNOTATION, 'value':value},
            {'op':'add', 'path':'/metadata/annotations/' + CLAIM, 'value':uid}])
    app.require(app.lookup(c, 'namespace', c['namespace'], ['metadata.annotations.' + CLAIM]) == uid,
                'First-install storage binding not verified.')
    app.require(not app.object_exists(c, app.resource(c, 'ConfigMap', 'hermes-clean-restore-lock')),
                'Clean restore in progress; refusing first-install copy.')
    obj = helper(app, c, value, files, uid)

    def observe():
        raw = app.kube(c, 'get', 'pod', POD, '--ignore-not-found', '-o', 'json')
        if not raw:
            return None
        live = json.loads(raw)
        app.require(app.contains(live, obj), 'Unexpected first-install helper; refusing adoption or deletion.')
        return live

    def remove(live):
        meta = live['metadata']
        app.kube(c, 'delete', '--raw=/api/v1/namespaces/' + c['namespace'] + '/pods/' + POD, '-f', '-',
                 data=json.dumps({'apiVersion': 'v1', 'kind': 'DeleteOptions', 'preconditions': {
                     'uid': meta['uid'], 'resourceVersion': meta['resourceVersion']}}))
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            current = observe()
            if current is None:
                return
            app.require(current['metadata']['uid'] == meta['uid'], 'Helper replaced during deletion; inspect before retrying.')
            time.sleep(1)
        raise app.InputError('Helper deletion not verified; rerun install after Pod termination.')

    deploy = app.resource(c, 'Deployment', 'gateway')
    app.require(not app.object_exists(c, deploy), 'Gateway already exists; refusing first-install copy.')
    live = observe()
    if live and live.get('status', {}).get('phase') == 'Failed':
        remove(live)  # previous failed attempt; retain all volume data
        live = None
    if live is None:
        app.kube(c, 'create', '-f', '-', '-o', 'name', data=json.dumps(obj))
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        live = observe()
        app.require(live is not None, 'First-install helper disappeared; inspect before retrying.')
        phase = live.get('status', {}).get('phase')
        if phase == 'Succeeded':
            break
        app.require(phase != 'Failed', 'Starter copy failed; inspect Pod/' + POD + ' and rerun install only after resolving the cause.')
        time.sleep(2)
    else:
        raise app.InputError('Starter helper not complete; inspect Pod/' + POD + ' before retrying.')
    remove(live)
    before = reconcile.stamp(app, c, 'namespace', c['namespace'])
    app.require(before[0] == ns_uid and claim_uid() == uid, 'First-install storage or namespace identity changed.')
    field = '/metadata/annotations/' + ANNOTATION
    reconcile.patch_object(app, c, 'namespace', c['namespace'], before, [
        {'op': 'test', 'path': field, 'value': value},
        {'op': 'replace', 'path': field, 'value': value.replace('pending:', 'complete:', 1)}])
    namespace_uid(app, c, value.replace('pending:', 'complete:', 1))
