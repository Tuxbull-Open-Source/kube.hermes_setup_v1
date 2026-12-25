"""Confirmed import only. The standalone writer validates the offline baseline and verifies bytes."""
import hashlib
import json
from pathlib import Path
import re
import time
import uuid

import maintenance_backup as backup
from maintenance_backup_restore import wait_https
import persona_capture
import persona_snapshot
import skill_apply
import skill_live

PYTHON = '/opt/hermes/.venv/bin/python'
LABEL = backup.PREFIX + 'persona-helper'
MANAGED = {'name': 'HERMES_MANAGED_DIR', 'value': '/opt/webapp-policy'}
MOUNT = {'name': 'policy', 'mountPath': MANAGED['value'], 'readOnly': True}


def _pod(c, image, policy=None):
    name = 'persona-' + uuid.uuid4().hex
    body = {'apiVersion': 'v1', 'kind': 'Pod',
            'metadata': {'namespace': c['namespace'], 'name': name,
                         'labels': {backup.OWNER: c['installation_id'], LABEL: name}},
            'spec': {'restartPolicy': 'Never', 'automountServiceAccountToken': False,
                     'enableServiceLinks': False, 'activeDeadlineSeconds': 900,
                     'securityContext': {'runAsUser': 10000, 'runAsGroup': 10000, 'runAsNonRoot': True,
                                         'seccompProfile': {'type': 'RuntimeDefault'}},
                     'volumes': [{'name': 'home', 'persistentVolumeClaim': {'claimName': 'home'}}],
                     'containers': [{'name': 'hold', 'image': image,
                                     'command': [PYTHON, '-I', '-S', '-B', '-c', 'import time; time.sleep(900)'],
                                     'securityContext': {'allowPrivilegeEscalation': False,
                                                         'readOnlyRootFilesystem': True, 'capabilities': {'drop': ['ALL']}},
                                     'volumeMounts': [{'name': 'home', 'mountPath': '/opt/data'}]}]}}
    if policy is not None:
        spec = body['spec']
        spec['volumes'].append({'name': 'policy', 'configMap': {'name': policy, 'defaultMode': 420}})
        container = spec['containers'][0]
        container['volumeMounts'].append(MOUNT.copy())
        container['env'] = [MANAGED.copy()]
    return body


def _consumers(client):
    return [p for p in client.get('pods')['items'] for v in p['spec'].get('volumes', [])
            if v.get('persistentVolumeClaim', {}).get('claimName') == 'home']


def _check(client, path, target):
    app, c = client.app, client.c
    skill_apply.private(app, path, c)
    pending = skill_apply.read_record(app, skill_apply.companion(path, 'plan'))
    app.require(not (pending and pending.get('dispatched')), 'Reconcile the interrupted skill apply first.')
    app.require_single_layout(c)
    backup.require_no_restore_lock(app, c)
    app.require(backup.capture_configuration(app, c) == c, 'Deployed configuration differs from saved settings.')
    ns, dep, uid = target
    namespace = client.get('namespace', c['namespace'])
    claim = client.get('persistentvolumeclaim', 'home')
    deployment = client.get('deployment', 'gateway')
    for obj, expected in ((namespace, ns[0]), (claim, uid), (deployment, dep[0])):
        meta = obj['metadata']
        app.require(meta['uid'] == expected and not meta.get('deletionTimestamp') and
                    meta['labels'][app.OWNER] == c['installation_id'], 'Target identity changed.')
    app.require(namespace['status']['phase'] == 'Active' and claim['status']['phase'] == 'Bound' and
                namespace['metadata'].get('annotations', {}).get('hermes-setup-starter', '') == ns[3],
                'Namespace, starter or claim changed.')
    return deployment


def _policy(app, spec):
    # capture_configuration already verified the installer's immutable release.
    volumes = [v for v in spec['volumes'] if v['name'] == 'policy']
    gateway = [c for c in spec['containers'] if c['name'] == 'gateway']
    app.require(len(volumes) == len(gateway) == 1, 'Expected one gateway policy.')
    name = volumes[0].get('configMap', {}).get('name', '')
    container = gateway[0]
    app.require(re.fullmatch('gateway-policy(?:-[a-f0-9]{16})?', name) and
                volumes[0] in ({'name': 'policy', 'configMap': {'name': name}},
                               {'name': 'policy', 'configMap': {'name': name, 'defaultMode': 420}}) and
                [e for e in container.get('env', []) if e['name'] == MANAGED['name']] == [MANAGED] and
                [v for v in container['volumeMounts'] if v['name'] == 'policy'] == [MOUNT],
                'Managed policy mount differs from installer settings.')
    return name


def _preflight(client, path, target):
    app, c = client.app, client.c
    app.require(skill_live.identity(app, c) == target, 'Target changed. Review and export again.')
    deployment = _check(client, path, target)
    app.require(str(deployment['metadata']['generation']) == target[1][2] and deployment['spec']['replicas'] == 1,
                'Gateway changed after review.')
    _gateway(client, deployment, _consumers(client))
    return deployment


def _gateway(client, deployment, pods):
    app, c = client.app, client.c
    app.require(len(pods) == 1 and pods[0]['status']['phase'] == 'Running', 'Expected only the running gateway.')
    child = pods[0]
    app.require(_policy(app, child['spec']) == _policy(app, deployment['spec']['template']['spec']),
                'Running gateway policy differs from deployment.')
    for kind in ('ReplicaSet', 'Deployment'):
        meta = child['metadata']
        refs = [r for r in meta.get('ownerReferences', []) if r.get('controller')]
        app.require(not meta.get('deletionTimestamp') and meta['labels'][app.OWNER] == c['installation_id'] and
                    len(refs) == 1 and refs[0]['kind'] == kind, 'Unexpected home consumer.')
        ref = refs[0]
        child = client.get('replicaset', ref['name']) if kind == 'ReplicaSet' else deployment
        app.require((ref['name'], ref['uid']) == (child['metadata']['name'], child['metadata']['uid']),
                    'Gateway controller changed.')


def _helper(client, body, uid):
    current = client.get('pod', body['metadata']['name'])
    meta = current['metadata']
    client.app.require(uid and meta['uid'] == uid and client.app.contains(meta, body['metadata']),
                       'Helper identity changed. Refusing deletion.')
    return current


def _trusted(app, body, pod):
    spec = pod['spec']
    app.require(app.contains(spec, body['spec']) and not pod['metadata'].get('deletionTimestamp') and
                not any(spec.get(k) for k in ('initContainers', 'ephemeralContainers', 'hostPID', 'hostIPC', 'hostNetwork'))
                and spec['securityContext'] == body['spec']['securityContext'] and
                spec['volumes'] == body['spec']['volumes'], 'Unexpected helper specification.')
    container = spec['containers'][0]
    expected = body['spec']['containers'][0]
    app.require(container['volumeMounts'] == expected['volumeMounts'] and
                container['securityContext'] == expected['securityContext'] and
                container.get('env') == expected.get('env') and
                not any(container.get(k) for k in ('args', 'envFrom', 'lifecycle', 'volumeDevices',
                                                   'livenessProbe', 'readinessProbe', 'startupProbe')),
                'Unexpected helper container.')


def _offline(client, path, target, stopped):
    current = _check(client, path, target)
    client.app.require(current['spec'] == stopped['spec'] and current['spec']['replicas'] == 0 and
                       current['metadata']['generation'] == stopped['metadata']['generation'],
                       'Stopped deployment changed.')
    return current


def _resume(client, path, target, stopped, replicas):
    _restore(client, path, target, stopped, replicas, draining=False)


def _restore(client, path, target, stopped, replicas, *, draining):
    current = _offline(client, path, target, stopped)
    pods = _consumers(client)
    if pods:
        client.app.require(draining, 'Home is still mounted.')
        _gateway(client, current, pods)
    resumed = backup.scale(client, current, replicas)
    print('Gateway replicas restored; checking readiness.', flush=True)
    client.call('rollout', 'status', 'deployment/gateway', '--timeout=300s')
    live = _check(client, path, target)
    client.app.require(live['spec'] == resumed['spec'] and live['metadata']['generation'] == resumed['metadata']['generation'],
                       'Gateway changed during rollout.')
    print('Gateway ready. Checking consumer HTTPS health.', flush=True)
    wait_https(client.app, client.c)
    print('Consumer HTTPS health verified.', flush=True)


def _execute(client, pod, code, data):
    # Pin the UTF-8 frame boundary and digest in the short exec URL, never
    # in the input. Leave the bounded JSON reader on the same buffered stream.
    source = code + '\n'
    encoded = source.encode('utf-8')
    bootstrap = ("import hashlib,sys\n"
                 f"source=sys.stdin.buffer.read({len(encoded)})\n"
                 f"if hashlib.sha256(source).hexdigest() != '{hashlib.sha256(encoded).hexdigest()}': sys.exit(1)\n"
                 "exec(compile(source,'<persona>','exec'))")
    return client.call('exec', '-i', pod, '-c', 'hold', '--', PYTHON, '-I', '-S', '-B',
                       '-c', bootstrap, client.c['installation_id'], data=source + data, timeout=300)


def _transfer(client, path, target, deployment, body, code, request, data):
    app = client.app
    name = body['metadata']['name']
    # Pin the only acceptable post-patch state even if the scale reply is lost.
    meta = deployment['metadata']
    stopped = dict(spec=dict(deployment['spec'], replicas=0),
                   metadata=dict(meta, generation=meta['generation'] + 1))
    uid = None
    draining = True
    safe = True
    try:
        response = backup.scale(client, deployment, 0)
        app.require(response['spec'] == stopped['spec'] and response['metadata']['uid'] == meta['uid'] and
                    response['metadata']['generation'] == stopped['metadata']['generation'], 'Unexpected scale response.')
        deadline = time.monotonic() + 300
        while _consumers(client):
            app.require(time.monotonic() < deadline, 'Home consumers did not stop.')
            time.sleep(backup.POLL_SECONDS)
        draining = False
        _offline(client, path, target, stopped)
        helper = client.create(body)
        uid = helper['metadata']['uid']
        _trusted(app, body, helper)
        client.call('wait', '--for=condition=Ready', 'pod/' + name, '--timeout=300s', timeout=330)
        _offline(client, path, target, stopped)
        pods = _consumers(client)
        app.require(len(pods) == 1 and pods[0]['metadata']['uid'] == uid, 'Unexpected home consumer.')
        live = _helper(client, body, uid)
        _trusted(app, body, live)
        app.require(live['status']['phase'] == 'Running' and json.dumps(request, allow_nan=False) == data,
                    'Helper or plan changed.')
        # A timeout, interruption or lost reply may follow a partial write.
        safe = False
        result = _execute(client, 'pod/' + name, code, data)
        safe = result in ('OK', 'NOT_STARTED')
        if result == 'NOT_STARTED':
            return False  # finally must confirm cleanup, restart and HTTPS first
        app.require(result == 'OK', 'No write acknowledgement.')
        print('Offline persona checksums verified.', flush=True)
        return True
    finally:
        if uid:
            current = _helper(client, body, uid)
            backup.delete_exact(client, 'pods', current)
            if safe:
                _trusted(app, body, current)
        if draining:
            _restore(client, path, target, stopped, deployment['spec']['replicas'], draining=True)
        elif safe:
            _resume(client, path, target, stopped, deployment['spec']['replicas'])


def apply(app, root, path, c, request, *, target):
    try:
        for key in ('before', 'incoming'):
            persona_snapshot.validate_snapshot(request[key])
        incoming = {item['path']: item['enabled'] for item in request['incoming']['skills']}
        activation = dict(request['activation'])
        for path_key in request['skills']:
            activation[path_key] = incoming[path_key]
        data = json.dumps(request, allow_nan=False)
    except (ValueError, KeyError, TypeError):
        raise app.InputError('Invalid persona plan. Review and export again.') from None
    app.require(len(data) <= 384 << 20 and any(request.get(k) for k in ('components', 'skills', 'activation', 'handover')),
                'Empty or oversized persona plan.')
    code = Path(__file__).with_name('persona_writer.py').read_text(encoding='utf-8')
    compile(code, 'persona_writer.py', 'exec')
    client = backup.Client(app, c, c['namespace'])
    with skill_apply.locked(app, path, c):
        backup.require_no_restore_lock(app, c)
        app.require(skill_live.identity(app, c) == target, 'Target changed. Review and export again.')
        fresh = persona_capture.capture(app, root, c)
        deployment = _preflight(client, path, target)
        policy = _policy(app, deployment['spec']['template']['spec'])
        if request['skills'] or request['activation']:
            config = client.get('configmap', policy)
            settings = json.loads(config['data']['config.yaml']).get('skills')
            # Only the installer's exact generated dashboard-auth template may
            # be excluded from this offline helper. Ignore no arbitrary overrides.
            if '.env' in config['data']:
                revision = json.loads(config['data']['release.json'])
                expected = next(o for o in app.revision_objects(c, revision['password_secret'],
                                session_token_secret=revision.get('session_token_secret')) if o['kind'] == 'ConfigMap')
                app.require(expected['metadata']['name'] == policy and expected['data'] == config['data'],
                            'Unsupported managed authentication revision.')
            app.require(config.get('immutable') is True and not config.get('binaryData') and
                        settings == {'write_approval': c.get('skills_write_approval', True)} and
                        type(settings['write_approval']) is bool, 'Unsupported managed skill policy.')
        body = _pod(c, c.get('image', app.IMAGE), policy)
        if request['skills'] or request['activation']:
            body['spec']['volumes'][1]['configMap']['items'] = [{'key': 'config.yaml', 'path': 'config.yaml'}]
        app.require(dict(fresh, exported_at=request['before']['exported_at']) == request['before'] and
                    json.dumps(request, allow_nan=False) == data, 'Persona changed. Review and export again.')
        skill_apply.private(app, path, c)
        backup.require_no_restore_lock(app, c)
        try:
            from persona_journal import operation
            with operation(app, path, c, target, request):
                applied = _transfer(client, path, target, deployment, body, code, request, data)
                if applied and activation:
                    observed = persona_capture.capture(app, root, c)
                    live = _check(client, path, target)
                    states = {item['path']: item['enabled'] for item in observed['skills']}
                    app.require(live['spec'] == deployment['spec'] and
                                live['metadata']['generation'] == deployment['metadata']['generation'] + 2 and
                                all(type(value) is bool and states.get(key) is value
                                    for key, value in activation.items()), 'Live activation not verified.')
        except (Exception, KeyboardInterrupt):
            state = 'unknown'
            try:
                live = client.get('deployment', 'gateway')
                if live['metadata']['uid'] == target[1][0]:
                    state = 'requested replicas=' + str(int(live['spec']['replicas']))
                    if 'status' in live:
                        state += ', ready=' + str(int(live['status'].get('readyReplicas', 0)))
            except Exception:
                pass
            raise app.InputError('Import or recovery not verified. Gateway: ' + state + '. Inspect helper ' +
                                 body['metadata']['name'] + ' and /opt/data/.persona-import.json against the retained '
                                 'pre-import snapshot. Do not start or retry until reconciled. No automatic rollback.') from None
        app.require(applied, 'Offline validation refused the import; no persona files changed. Gateway recovered. '
                    'Check capacity, native policy support and target drift before replanning.')
