"""Velero v1.19 FSB integration; sensitive contents are never displayed.

API references: https://velero.io/docs/v1.19/file-system-backup/ and
https://github.com/vmware-tanzu/velero/tree/v1.19.0/pkg/apis/velero/v1
Filesystem backup is not a transactional database snapshot. Recovery testing is
an independent acceptance gate, never inferred from a Completed Backup.
"""
import argparse
import json
import re
import shlex
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import maintenance_backup_payload as payload

OWNER = 'hermes-setup-id'
PREFIX = 'hermes-setup.io/'
TERMINAL = {'Completed', 'PartiallyFailed', 'Failed', 'FailedValidation'}
VOLUME_TERMINAL = {'Completed', 'Failed', 'Canceled'}
WAIT_SECONDS = 14400
POLL_SECONDS = 5


DEFAULT_TTL = '720h0m0s'


def retention(value):
    match = re.fullmatch(r'([1-9][0-9]{0,6})([dh])', value)
    if match:
        hours = int(match[1]) * (24 if match[2] == 'd' else 1)
        if hours <= (2**63 - 1) // 3_600_000_000_000:  # Velero uses Go time.Duration.
            return f'{hours}h0m0s'
    raise argparse.ArgumentTypeError('Expected positive whole days or hours within the Velero duration range, e.g. 365d or 48h.')


def valid_note(value):
    return isinstance(value, str) and 0 < len(value) <= 80 and value.isprintable() and bool(value.strip())


def backup_note(value):
    if not valid_note(value):
        raise argparse.ArgumentTypeError('Use 1–80 printable characters on one line for the backup note.')
    return value.strip()


def exact_name(value):
    if len(value) > 253 or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', value):
        raise argparse.ArgumentTypeError('Expected one exact Kubernetes backup name; no wildcards.')
    return value


def volume_evidence(backup, pvbs):
    """Require exact pod UID/volume matches and a durable FSB snapshot ID.

    bytesDone is a logical processed-byte metric, never deduplicated disk usage.
    Missing progress may still establish a snapshot, but size remains unknown.
    """
    try:
        expected = json.loads(backup.get('metadata', {}).get('annotations', {}).get(PREFIX + 'volumes', 'null'))
        if not isinstance(expected, list) or not expected:
            raise ValueError()
        keys = [(e['pod_uid'], e['volume']) for e in expected]
        if len(set(keys)) != len(keys) or any(not all(k) for k in keys):
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        return 0, None, None, ['missing volume inventory']
    matched = [p for p in pvbs if p.get('metadata', {}).get('labels', {}).get('velero.io/backup-uid') == backup['metadata'].get('uid')]
    success, sizes, errors = 0, [], []
    for key in keys:
        found = [p for p in matched if (p.get('spec', {}).get('pod', {}).get('uid'), p.get('spec', {}).get('volume')) == key]
        if len(found) != 1:
            errors.append(key[1] + ': missing or duplicate volume evidence')
            continue
        status = found[0].get('status', {})
        progress = status.get('progress', {})
        done, total = progress.get('bytesDone'), progress.get('totalBytes')
        if status.get('phase') != 'Completed' or not status.get('snapshotID'):
            errors.append(key[1] + ': no completed snapshot')
            continue
        if done is not None and total is not None and done != total:
            errors.append(key[1] + ': incomplete byte progress')
            continue
        success += 1
        sizes.append(done if type(done) is int and done >= 0 else None)
    size = sum(sizes) if len(sizes) == len(keys) and all(s is not None for s in sizes) else None
    return success, len(keys), size, errors


def backup_manifest(c, namespace, storage, name, mode, volumes, replicas, inventory, ttl=DEFAULT_TTL):
    return {'apiVersion': 'velero.io/v1', 'kind': 'Backup',
            'metadata': {'name': name, 'namespace': namespace, 'labels': {OWNER: c['installation_id']},
                         'annotations': {PREFIX+'mode': mode, PREFIX+'namespace': c['namespace'],
                                         PREFIX+'context': c['context'], PREFIX+'replicas': str(replicas),
                                         PREFIX+'volumes': json.dumps(volumes, sort_keys=True),
                                         PREFIX+'inventory': json.dumps(inventory, sort_keys=True),
                                         PREFIX+'format': payload.FORMAT}},
            'spec': {'includedNamespaces': [c['namespace']],
                     'labelSelector': dict({'matchLabels': {OWNER: c['installation_id']}},
                                           **({'matchExpressions': [{'key': 'pod-template-hash', 'operator': 'DoesNotExist'}]} if mode == 'online' else {})),
                     'includeClusterResources': False, 'snapshotVolumes': False,
                     'defaultVolumesToFsBackup': False, 'storageLocation': storage,
                     'ttl': ttl, 'csiSnapshotTimeout': '10m0s',
                     'itemOperationTimeout': '4h0m0s'}}


def helper_pod(c, name):
    return {'apiVersion': 'v1', 'kind': 'Pod',
            'metadata': {'name': name, 'namespace': c['namespace'],
                         'labels': {OWNER: c['installation_id'], PREFIX+'cold-helper': 'true'},
                         'annotations': {'backup.velero.io/backup-volumes': 'payload'}},
            'spec': {'restartPolicy': 'Never', 'automountServiceAccountToken': False,
                     'securityContext': {'runAsUser': 0, 'runAsGroup': 0, 'runAsNonRoot': False},
                     'containers': [{'name': 'hold', 'image': c['image'],
                                     'command': ['/opt/hermes/.venv/bin/python', '-I', '-c', 'import time; time.sleep(604800)'],
                                     'securityContext': {'readOnlyRootFilesystem': True, 'allowPrivilegeEscalation': False,
                                                         'capabilities': {'drop': ['ALL'], 'add': ['DAC_READ_SEARCH']}},
                                     'resources': {'requests': {'cpu': '100m', 'memory': '128Mi', 'ephemeral-storage': c['storage_size']},
                                                   'limits': {'memory': '4Gi', 'ephemeral-storage': c['storage_size']}},
                                     'volumeMounts': [{'name': 'home', 'mountPath': '/backup/home', 'readOnly': True},
                                                      {'name': 'payload', 'mountPath': '/backup/payload'}]}],
                     'volumes': [{'name': 'home', 'persistentVolumeClaim': {'claimName': 'home'}},
                                 {'name': 'payload', 'emptyDir': {'sizeLimit': c['storage_size']}}]}}


def capacity_bytes(value):
    match = re.fullmatch(r'([1-9][0-9]*)(Mi|Gi)', value)
    if not match:
        raise ValueError('Unsupported staging capacity.')
    return int(match[1]) * (1024**2 if match[2] == 'Mi' else 1024**3)


def run_payload(target, pod, container, action, value):
    current = target.get('pod', pod['metadata']['name'])
    if current['metadata']['uid'] != pod['metadata']['uid']:
        raise target.app.InputError('Payload carrier identity changed.')
    source = Path(payload.__file__).read_text()
    raw = target.call('exec', pod['metadata']['name'], '-c', container, '--',
                      '/opt/hermes/.venv/bin/python', '-I', '-c', source, '--structured-result', action,
                      '/backup/home', '/backup/payload', json.dumps(value) if isinstance(value, dict) else str(value),
                      timeout=3600 if action == 'restore' else 600)
    invalid = 'Invalid or oversized full payload response; capture/restore is unverified.'
    if len(raw) > 4096:
        raise target.app.InputError(invalid)
    try:
        result = json.loads(raw)
    except (ValueError, RecursionError):
        raise target.app.InputError(invalid) from None
    if not isinstance(result, dict):
        raise target.app.InputError(invalid)
    if 'payload_error' in result:
        code = result['payload_error']
        if set(result) != {'payload_error'} or not isinstance(code, str):
            raise target.app.InputError(invalid)
        message = payload.ERROR_MESSAGES.get(code, payload.ERROR_MESSAGES['operation_failed'])
        raise target.app.InputError(message)
    if action == 'estimate':
        if (set(result) != {'entries', 'estimated_bytes'} or any(type(v) is not int or v <= 0 for v in result.values())
                or result['entries'] > payload.MAX_ENTRIES or result['estimated_bytes'] > value):
            raise target.app.InputError(invalid)
    elif action in {'pack', 'pack-online'}:
        validate_payload_evidence(result, mode='online' if action == 'pack-online' else 'offline')
    elif result.get('verified') is not True:
        raise target.app.InputError('Full restored contents were not verified.')
    return result


def validate_payload_evidence(value, *, mode=None):
    if (not isinstance(value, dict) or mode not in (None, 'online', 'offline')
            or value.get('format') != payload.FORMAT
            or any(not isinstance(value.get(k), str) or not re.fullmatch('[a-f0-9]{64}', value[k])
                   for k in ('tree_sha256', 'archive_sha256'))
            or any(type(value.get(k)) is not int or value[k] < 0 for k in ('archive_bytes', 'logical_bytes', 'entries'))
            or not 1 <= value['entries'] <= payload.MAX_ENTRIES or value['archive_bytes'] < 10240):
        raise ValueError('Missing or invalid full payload evidence.')
    provenance = {'capture_mode', 'consistency', 'omitted_entries', 'changed_entries'}
    if provenance.intersection(value):
        capture_mode = value.get('capture_mode')
        if (any(type(value.get(k)) is not int or value[k] < 0 for k in ('omitted_entries', 'changed_entries'))
                or capture_mode not in {'online', 'offline'}
                or (mode is not None and capture_mode != mode)
                or (capture_mode == 'online' and value.get('consistency') != 'best-effort')
                or (capture_mode == 'offline' and (value.get('consistency') != 'cold-runtime-exclusions'
                                                   or value['changed_entries'] != 0))):
            raise ValueError('Invalid payload provenance.')
    elif mode == 'online':
        raise ValueError('Missing online payload provenance.')
    return value


def owned_backup(app, c, obj):
    meta = obj.get('metadata', {})
    annotations = meta.get('annotations', {})
    if (meta.get('labels', {}).get(OWNER) != c['installation_id'] or
            annotations.get(PREFIX+'namespace') != c['namespace'] or
            annotations.get(PREFIX+'context') != c['context']):
        raise app.InputError('Backup identity/context/namespace mismatch; refusing operation.')
    return obj


def delete_exact(client, resource, obj):
    """Only core namespaced resources; Kubernetes performs atomic UID checks."""
    meta = obj['metadata']
    if resource not in {'pods', 'persistentvolumeclaims'} or meta['namespace'] != client.c['namespace']:
        raise client.app.InputError('Deletion outside the approved boundary.')
    for value in (meta['namespace'], meta['name']):
        exact_name(value)
    body = {'apiVersion': 'v1', 'kind': 'DeleteOptions', 'propagationPolicy': 'Foreground',
            'preconditions': {'uid': meta['uid'], 'resourceVersion': meta['resourceVersion']}}
    client.call('delete', '--raw=/api/v1/namespaces/'+meta['namespace']+'/'+resource+'/'+meta['name'],
                '-f', '-', data=json.dumps(body))
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        live = client.get(resource, meta['name'], optional=True)
        if live is None:
            return
        if live['metadata']['uid'] != meta['uid']:
            raise client.app.InputError('Deleted resource was replaced concurrently; refusing further changes.')
        time.sleep(POLL_SECONDS)
    raise client.app.InputError('Deletion still pending; no further changes are safe.')


def scale(client, deployment, replicas):
    meta = deployment['metadata']
    patch = [{'op': 'test', 'path': '/metadata/uid', 'value': meta['uid']},
             {'op': 'test', 'path': '/metadata/resourceVersion', 'value': meta['resourceVersion']},
             {'op': 'test', 'path': '/spec/replicas', 'value': deployment['spec']['replicas']},
             {'op': 'replace', 'path': '/spec/replicas', 'value': replicas}]
    result = json.loads(client.call('patch', 'deployment', 'gateway', '--type=json', '-p', json.dumps(patch), '-o', 'json'))
    live = client.get('deployment', 'gateway')
    if live['metadata']['uid'] != meta['uid'] or live['spec']['replicas'] != replicas:
        raise client.app.InputError('Replica change not verified; operator recovery required.')
    return result


class Client:
    def __init__(self, app, config, namespace):
        self.app, self.c = app, dict(config, namespace=namespace)

    def call(self, *args, data=None, timeout=None):
        if timeout is not None:
            return self.app.kube(self.c, *args, data=data, timeout=timeout)
        return self.app.kube(self.c, *args, data=data)

    def get(self, kind, name=None, selector=None, optional=False):
        args = ['get', kind]
        if name:
            args.append(name)
        if selector:
            args.extend(['-l', selector])
        if optional:
            args.append('--ignore-not-found')
        raw = self.call(*args, '-o', 'json')
        return json.loads(raw) if raw else None

    def create(self, body):
        result = json.loads(self.call('create', '-f', '-', '-o', 'json', data=json.dumps(body)))
        found = self.get(body['kind'], result['metadata']['name'])
        if found['metadata']['uid'] != result['metadata']['uid']:
            raise self.app.InputError('Created resource changed identity; operator recovery required.')
        return found

    def wait(self, kind, name, *, accept_failure=False):
        deadline = time.monotonic() + WAIT_SECONDS
        displayed = {}
        def report(key, line):
            if displayed.get(key) != line:
                print(line, flush=True)
                displayed[key] = line
        try:
            while time.monotonic() < deadline:
                obj = self.get(kind, name)
                status = obj.get('status', {})
                phase = status.get('phase', 'waiting')
                progress = status.get('progress', {})
                items = progress.get('itemsBackedUp', progress.get('itemsRestored'))
                total = progress.get('totalItems')
                counts = 'not yet reported' if items is None and total is None else f'{items if items is not None else "not yet reported"}/{total if total is not None else "not yet reported"}'
                label = 'Resources' if kind == 'backups.velero.io' else name
                report('resources', f'  {label}: {phase}; {counts}')
                if kind in {'backups.velero.io', 'restores.velero.io'}:
                    operation = 'backup' if kind == 'backups.velero.io' else 'restore'
                    volume_kind = 'podvolume'+operation+'s.velero.io'
                    volume_items = self.get(volume_kind, selector='velero.io/'+operation+'-name='+name).get('items', [])
                    if not volume_items:
                        report('volumes', '  Volumes: waiting; not yet reported')
                    for pvb in volume_items:
                        vs = pvb.get('status', {})
                        vp = vs.get('progress', {})
                        done, total_bytes = vp.get('bytesDone'), vp.get('totalBytes')
                        size = 'not yet reported' if done is None and total_bytes is None else (human_size(done) if done is not None else 'not yet reported')+'/'+(human_size(total_bytes) if total_bytes is not None else 'not yet reported')
                        meta, spec = pvb.get('metadata', {}), pvb.get('spec', {})
                        key = (meta.get('uid', meta.get('name')), spec.get('pod', {}).get('uid'), spec.get('volume'))
                        report(key, f'  {spec.get("volume", "volume")}: {vs.get("phase", "waiting")}; {size}')
                if phase in TERMINAL:
                    if not accept_failure and (phase != 'Completed' or status.get('errors', 0)):
                        errors = status.get('errors')
                        raise self.app.InputError(f'{name}: {phase}; errors={errors if errors is not None else "not reported by Velero"}; recovery not verified.')
                    return obj
                time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            print(f'Interrupted: {kind}/{name} in {self.c["namespace"]} may still be running; do not resume cold-backup writers.', flush=True)
            raise
        raise self.app.InputError(f'{kind}/{name} in {self.c["namespace"]}: timeout; operation may still be running. Inspect with kubectl in the saved context; do not resume cold-backup writers.')


def confirm(app, text, expected, *, backup=False):
    if not sys.stdin.isatty():
        raise app.InputError('Interactive terminal confirmation is required; no changes made.')
    print(text, flush=True)
    prompt = 'Type '+expected+' to continue: '
    if backup:
        print(flush=True)
        prompt = f'Type "{expected}" to backup hermes agent in namespace "{expected}" to continue: '
    if input(prompt) != expected:
        raise app.InputError('Canceled; no changes made.')


def human_size(size):
    if size is None:
        return 'unknown'
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if size < 1024 or unit == 'TiB':
            return f'{size:.1f} {unit}'
        size /= 1024


def backup_row(backup, pvbs):
    meta, status = backup['metadata'], backup.get('status', {})
    good, expected, size, _ = volume_evidence(backup, pvbs)
    note = meta.get('annotations', {}).get(PREFIX+'note')
    return [meta['name'], meta.get('creationTimestamp', 'unknown'),
            meta.get('annotations', {}).get(PREFIX+'mode', 'unknown'),
            ('dirty/unverified' if meta.get('annotations', {}).get(PREFIX+'mode') == 'online' else
             'offline / writers stopped' if meta.get('annotations', {}).get(PREFIX+'mode') == 'offline' else 'unknown'),
            status.get('phase', 'unknown'),
            f'{good}/{expected if expected is not None else "unknown"}', human_size(size),
            status.get('expiration', 'unknown'), note if valid_note(note) else '',
            *[str(status[key]) if status.get(key) is not None else '-' for key in ('warnings', 'errors')]]


def list_backups(velero, c):
    backups = velero.get('backups.velero.io', selector=OWNER+'='+c['installation_id'])['items']
    print(f'Context: {c["context"]}  Namespace: {c["namespace"]}  Times: UTC')
    headers = ['NAME', 'CREATED', 'MODE', 'CONSISTENCY', 'STATUS', 'VOLUMES',
               'PROCESSED SIZE', 'EXPIRES', 'NOTE', 'WARN', 'ERROR']
    rows = []
    for backup in sorted(backups, key=lambda b: b['metadata'].get('creationTimestamp', ''), reverse=True):
        pvbs = velero.get('podvolumebackups.velero.io', selector='velero.io/backup-name='+backup['metadata']['name'])['items']
        rows.append(backup_row(backup, pvbs))
    widths = [max(len(row[i]) for row in [headers, *rows]) for i in range(len(headers))]
    print('  '.join(value.ljust(width) for value, width in zip(headers, widths)).rstrip())
    print('  '.join('-' * width for width in widths))
    for row in rows:
        print('  '.join(value.rjust(width) if i in (5, 6, 9, 10) else value.ljust(width)
                        for i, (value, width) in enumerate(zip(row, widths))).rstrip())
    print('Size: reported volume-data bytes processed; not physical/deduplicated usage or reclaimable space. Completed is not a recovery test.')
    print('WARN/ERROR: - = not reported by Velero; 0 = reported zero.')


def require_no_restore_lock(app, c):
    if app.kube(c, 'get', 'configmap', 'hermes-clean-restore-lock', '--ignore-not-found', '-o', 'name').strip():
        raise app.InputError('A clean-restore recovery lock exists; inspect that operation before other backup mutations.')


def deletion_candidate(velero, c, name):
    require_no_restore_lock(velero.app, c)
    exact_name(name)
    backup = owned_backup(velero.app, c, velero.get('backups.velero.io', name))
    if backup.get('status', {}).get('phase') not in TERMINAL:
        raise velero.app.InputError('Backup is not terminal; refusing deletion while capture may be active.')
    requests = velero.get('deletebackuprequests.velero.io')['items']
    if any(r.get('spec', {}).get('backupName') == name and r.get('status', {}).get('phase') != 'Processed' for r in requests):
        raise velero.app.InputError('A deletion request is already in progress.')
    return backup


def delete_many(velero, c, names, *, force=False):
    if not names or len(set(names)) != len(names):
        raise velero.app.InputError('Specify one or more distinct exact backup names; nothing deleted.')
    selected = []
    print(f'Deletion target: context {c["context"]}, namespace {c["namespace"]}', flush=True)
    for name in names:
        backup = deletion_candidate(velero, c, name)
        pvbs = velero.get('podvolumebackups.velero.io', selector='velero.io/backup-name='+name)['items']
        print(' | '.join(backup_row(backup, pvbs)))
        selected.append((name, backup['metadata']['uid']))
    warning = ('Delete the listed recovery points and associated volume data/snapshots. '
               'Displayed size is not guaranteed reclaimed space. Application and home PVC remain untouched.')
    if force:
        print(warning, flush=True)
    else:
        confirm(velero.app, warning, ' '.join(names))
    completed = []
    for name, uid in selected:
        try:
            submit_deletion(velero, c, name, uid)
        except (Exception, KeyboardInterrupt):
            print('Stopped. Verified deleted: ' + (', '.join(completed) or 'none') +
                  '. Inspect before retrying: ' + name + '. Not attempted: ' +
                  (', '.join(names[len(completed)+1:]) or 'none'), file=sys.stderr, flush=True)
            raise
        completed.append(name)
    return 0


def delete_backup(velero, c, name):
    return delete_many(velero, c, [name])


def submit_deletion(velero, c, name, uid):
    live = deletion_candidate(velero, c, name)
    if live['metadata']['uid'] != uid:
        raise velero.app.InputError('Backup changed during confirmation; refusing deletion.')
    request_name = 'hermes-delete-'+uuid.uuid4().hex[:20]
    velero.create({'apiVersion': 'velero.io/v1', 'kind': 'DeleteBackupRequest',
                   'metadata': {'name': request_name, 'namespace': velero.c['namespace'],
                                'labels': {OWNER: c['installation_id'], 'velero.io/backup-name': name,
                                           'velero.io/backup-uid': uid}},
                   'spec': {'backupName': name}})
    print('Deletion request: '+request_name, flush=True)
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        request = velero.get('deletebackuprequests.velero.io', request_name, optional=True)
        remaining = velero.get('backups.velero.io', name, optional=True)
        if request and request.get('status', {}).get('errors'):
            raise velero.app.InputError('Velero deletion reported errors; inspect request '+request_name+' (raw messages suppressed).')
        if remaining is None and (request is None or request.get('status', {}).get('phase') == 'Processed'):
            if velero.get('podvolumebackups.velero.io', selector='velero.io/backup-name='+name)['items']:
                raise velero.app.InputError('Backup removed but PodVolumeBackup cleanup is incomplete.')
            print('Velero deletion completed; Backup and volume-operation records are absent. Physical reclamation is backend-dependent.')
            return 0
        time.sleep(POLL_SECONDS)
    raise velero.app.InputError('Deletion still pending: '+request_name+'; inspect before retrying.')


def discover(app, c):
    locations = json.loads(app.kube(c, 'get', 'backupstoragelocations.velero.io', '--all-namespaces', '-o', 'json'))['items']
    candidates = [b for b in locations if b.get('spec', {}).get('default') is True and b.get('status', {}).get('phase') == 'Available']
    if len(candidates) != 1:
        raise app.InputError('Require exactly one Available default Velero BackupStorageLocation across namespaces; no configuration changed.')
    meta = candidates[0]['metadata']
    return Client(app, c, meta['namespace']), meta['name']


def required_volumes(app, c, pods, claims):
    pvcs = [v for v in claims if v['metadata']['name'] == 'home']
    if len(pvcs) != 1 or pvcs[0]['metadata'].get('labels', {}).get(OWNER) != c['installation_id'] or pvcs[0].get('status', {}).get('phase') != 'Bound':
        raise app.InputError('home: require an owned Bound claim.')
    matches = [(p, v) for p in pods for v in p.get('spec', {}).get('volumes', []) if v.get('persistentVolumeClaim', {}).get('claimName') == 'home']
    if any(p['metadata'].get('labels', {}).get(OWNER) != c['installation_id'] for p, _ in matches):
        raise app.InputError('home: foreign claim consumer; refusing capture.')
    if len(matches) != 1 or matches[0][0].get('status', {}).get('phase') != 'Running' or matches[0][0]['metadata'].get('deletionTimestamp'):
        raise app.InputError('home: require exactly one stable Running pod mounting the claim.')
    pod, volume = matches[0]
    annotations = pod['metadata'].get('annotations', {})
    excluded = annotations.get('backup.velero.io/backup-volumes-excludes', '').split(',')
    if volume['name'] in excluded or pod['metadata'].get('labels', {}).get('velero.io/exclude-from-backup') == 'true':
        raise app.InputError('home: explicitly excluded from filesystem backup.')
    mounts = [m for container in pod['spec'].get('containers', []) for m in container.get('volumeMounts', []) if m['name'] == volume['name']]
    if any(m.get('subPath') or m.get('subPathExpr') for m in mounts):
        raise app.InputError('home: subPath backup is unsupported.')
    return [{'pod_uid': pod['metadata']['uid'], 'pod': pod['metadata'].get('name'),
             'volume': volume['name'], 'claim': 'home', 'claim_uid': pvcs[0]['metadata']['uid']}]


def inventory(client, identity, *, online=False):
    """Only metadata leaves kubectl, including for Secrets and ConfigMaps."""
    kinds = client.call('api-resources', '--verbs=list', '--namespaced=true', '-o', 'name').splitlines()
    result = []
    template = '{{range .items}}{{.metadata.name}}{{"\\t"}}{{.metadata.uid}}{{"\\t"}}{{index .metadata.labels "velero.io/exclude-from-backup"}}{{"\\n"}}{{end}}'
    for kind in sorted(set(kinds)):
        if kind.endswith('.metrics.k8s.io'):
            continue  # Virtual observations are not backup/restore resources.
        if '/' in kind or not re.fullmatch('[a-z0-9.-]+', kind):
            raise client.app.InputError('Invalid API discovery resource.')
        rows = client.call('get', kind, '-l', OWNER+'='+identity, '-o', 'go-template='+template)
        if online:
            selected = client.call('get', kind, '-l', OWNER+'='+identity+',!pod-template-hash', '-o', 'go-template='+template)
            if kind not in {'pods', 'replicasets.apps'} and selected != rows:
                raise client.app.InputError('Online selector would omit owned configuration; no full capture possible.')
            # Velero's Deployment additional-item action includes its active
            # Pod even when !pod-template-hash excludes it from initial listing.
            # ReplicaSets remain excluded. Record every Pod UID, then constrain
            # the final capture to the preflight app Pod plus our carrier.
            if kind != 'pods':
                rows = selected
        for row in rows.splitlines():
            name, uid, excluded = row.split('\t')
            # Retired credentials remain owned even after disabling token auth.
            # Omitting them from our inventory alone would NOT exclude them from Velero.
            if kind == 'secrets' and re.fullmatch(r'gateway-session-token-[a-f0-9]{24}', name):
                if excluded != 'true':
                    raise client.app.InputError('Session-token Secret requires velero.io/exclude-from-backup=true; refusing capture.')
                continue
            if excluded == 'true':
                raise client.app.InputError(kind+'/'+name+': excluded from backup; full capture impossible.')
            result.append({'resource': kind, 'name': name, 'uid': uid})
    return result


def preflight(velero, c, offline):
    app = velero.app
    require_no_restore_lock(app, c)
    target = Client(app, c, c['namespace'])
    namespace = target.get('namespace', c['namespace'])
    deployment = target.get('deployment', 'gateway')
    for obj in (namespace, deployment):
        if obj['metadata'].get('labels', {}).get(OWNER) != c['installation_id']:
            raise app.InputError('Target ownership mismatch; no changes made.')
    server = velero.get('deployment', 'velero')
    images = [v['image'] for v in server['spec']['template']['spec']['containers'] if v['name'] == 'velero']
    if len(images) != 1 or not re.search(r':v1\.19\.\d+(?:@sha256:[a-f0-9]{64})?$', images[0]):
        raise app.InputError('This integration requires an identifiable Velero v1.19.x server; no changes made.')
    agent = velero.get('daemonset', 'node-agent')
    status = agent.get('status', {})
    if not status.get('desiredNumberScheduled') or status.get('numberReady') != status.get('desiredNumberScheduled'):
        raise app.InputError('Velero node-agent is not ready on every scheduled node.')
    active = velero.get('backups.velero.io', selector=OWNER+'='+c['installation_id'])['items']
    if any(v.get('status', {}).get('phase') not in TERMINAL for v in active):
        raise app.InputError('Another backup may still be capturing this installation.')
    claims = target.get('persistentvolumeclaims')['items']
    configured = {'home'}
    owned = {p['metadata']['name'] for p in claims if p['metadata'].get('labels', {}).get(OWNER) == c['installation_id']}
    if owned != configured or {p['metadata']['name'] for p in claims} != configured:
        raise app.InputError('Configured and namespace PVC inventory differ; refusing incomplete backup.')
    storage = target.get('storageclass', c['storage_class'])
    if storage.get('provisioner') != 'rancher.io/local-path':
        raise app.InputError('Only the local-path filesystem backend is supported by this integration; other drivers require explicit compatibility validation.')
    pods = target.get('pods')['items']
    # Claim consumers must be descendants of exactly the owned gateway Deployment.
    rs = target.get('replicasets')['items']
    rs_uids = {r['metadata']['uid'] for r in rs if any(o.get('uid') == deployment['metadata']['uid'] and o.get('controller') for o in r['metadata'].get('ownerReferences', []))}
    for pod in pods:
        mounts_claim = any(v.get('persistentVolumeClaim', {}).get('claimName') in configured for v in pod.get('spec', {}).get('volumes', []))
        if mounts_claim and not any(o.get('uid') in rs_uids and o.get('controller') for o in pod['metadata'].get('ownerReferences', [])):
            raise app.InputError('Unexpected claim consumer; no writers will be stopped.')
        if mounts_claim and not offline and not pod['metadata'].get('labels', {}).get('pod-template-hash'):
            raise app.InputError('Online capture requires a hashed gateway Pod distinct from the neutral carrier.')
    volumes = required_volumes(app, c, pods, claims) if pods or not offline else []
    if offline and deployment['spec'].get('replicas') == 0 and not volumes:
        for claim in claims:
            if claim['metadata']['name'] in configured and claim.get('status', {}).get('phase') != 'Bound':
                raise app.InputError('Cold capture requires the Bound home PVC before downtime.')
    return deployment, volumes, inventory(target, c['installation_id'], online=not offline)


def check_home(target, config, name):
    body = helper_pod(config, name)
    body['metadata']['labels'].pop(PREFIX+'cold-helper')
    body['metadata']['labels'][PREFIX+'inventory-helper'] = name
    helper = target.create(body)

    def checked_helper():
        current = target.get('pod', name, optional=True)
        if current is None:
            raise target.app.InputError('Inventory helper '+name+' disappeared; refusing downtime.')
        meta = current['metadata']
        labels = meta.get('labels') or {}
        if (meta.get('uid') != helper['metadata']['uid'] or labels.get(OWNER) != config['installation_id']
                or labels.get(PREFIX+'inventory-helper') != name):
            raise target.app.InputError('Inspect inventory helper '+name+'; identity uncertain, refusing deletion.')
        return current

    result = None
    try:
        target.call('wait', '--for=condition=Ready', 'pod/'+name, '--timeout=300s', timeout=330)
        result = run_payload(target, checked_helper(), 'hold', 'estimate', capacity_bytes(config['storage_size']))
    finally:
        try:
            delete_exact(target, 'pods', checked_helper())
        except Exception:
            if result is not None:
                raise
            print('Could not verify inventory helper cleanup; inspect '+name+'.', file=sys.stderr, flush=True)
    print(f"  Inventory: {result['entries']}/{payload.MAX_ENTRIES} entries; "
          f"estimated staging: {human_size(result['estimated_bytes'])}", flush=True)


def cold_start(velero, c, deployment, name, *, recovery=None):
    target = Client(velero.app, c, c['namespace'])
    stopped = scale(target, deployment, 0)
    print('Gateway stopped; waiting for all claim consumers to disappear.', flush=True)
    expected = {'home'}
    deadline = time.monotonic() + 300
    while True:
        consumers = [p for p in target.get('pods')['items'] if any(v.get('persistentVolumeClaim', {}).get('claimName') in expected for v in p.get('spec', {}).get('volumes', []))]
        if not consumers:
            break
        if time.monotonic() >= deadline:
            raise velero.app.InputError('Writers did not stop; gateway remains at zero, no backup started.')
        time.sleep(POLL_SECONDS)
    helper = target.create(helper_pod(c, name))
    if recovery is not None:
        recovery.update(stopped=stopped, helper=helper)
    target.call('wait', '--for=condition=Ready', 'pod/'+name, '--timeout=300s')
    live = target.get('pod', name)
    if live['metadata']['uid'] != helper['metadata']['uid']:
        raise velero.app.InputError('Cold helper identity changed; refusing capture or recovery.')
    helper = live
    volumes = required_volumes(velero.app, c, target.get('pods')['items'], target.get('persistentvolumeclaims')['items'])
    volumes[0]['volume'] = 'payload'
    return stopped, helper, volumes


def cold_finish(velero, c, stopped, helper, replicas):
    target = Client(velero.app, c, c['namespace'])
    current_helper = target.get('pod', helper['metadata']['name'])
    if current_helper['metadata']['uid'] != helper['metadata']['uid']:
        raise velero.app.InputError('Cold helper identity changed; gateway remains stopped.')
    delete_exact(target, 'pods', current_helper)
    current = target.get('deployment', 'gateway')
    if (current['metadata']['uid'] != stopped['metadata']['uid'] or
            current['metadata'].get('generation') != stopped['metadata'].get('generation') or
            current['spec'] != stopped['spec']):
        raise velero.app.InputError('Deployment changed during capture; refusing automatic resume.')
    # Status updates legitimately advance resourceVersion; compare spec/generation
    # first, then use the freshly observed revision as the atomic patch precondition.
    scale(target, current, replicas)
    if replicas:
        target.call('rollout', 'status', 'deployment/gateway', '--timeout=300s')
    print(f'Application recovery: restored original replicas={replicas}; helper removed.', flush=True)


def recover_before_backup(velero, c, stopped, helper, replicas):
    """Only called when no Backup create request was sent and identities are known."""
    from maintenance_backup_restore import no_active_operations

    target = Client(velero.app, c, c['namespace'])
    require_no_restore_lock(velero.app, c)
    no_active_operations(velero, c)
    namespace = target.get('namespace', c['namespace'])
    current = target.get('deployment', 'gateway')
    carrier = target.get('pod', helper['metadata']['name'])
    if (any(obj['metadata'].get('labels', {}).get(OWNER) != c['installation_id']
            for obj in (namespace, current, carrier))
            or carrier['metadata']['uid'] != helper['metadata']['uid']
            or carrier['metadata'].get('labels', {}).get(PREFIX+'cold-helper') != 'true'
            or carrier['spec'] != helper['spec']
            or current['metadata']['uid'] != stopped['metadata']['uid']
            or current['metadata'].get('generation') != stopped['metadata'].get('generation')
            or current['spec'] != stopped['spec']):
        raise velero.app.InputError('Recovery ownership or specification changed; automatic recovery refused.')
    cold_finish(velero, c, stopped, helper, replicas)


def matches_managed_configuration(app, actual, expected):
    """Allow Kubernetes defaults, but require the complete rendered ConfigMap files."""
    if not app.contains(actual, expected):
        return False
    if expected['kind'] == 'ConfigMap':
        return (actual.get('data') == expected.get('data') and
                actual.get('binaryData', {}) == expected.get('binaryData', {}))
    if expected['kind'] != 'Deployment':
        return True

    # contains() already checked volume order, names, mounts and required fields.
    pod = actual['spec']['template']['spec']
    desired = expected['spec']['template']['spec']
    managed = set()
    for wanted, volume in zip(desired.get('volumes', []), pod.get('volumes', [])):
        if 'configMap' not in wanted:
            continue
        managed.add(wanted['name'])
        source = volume['configMap']
        if (set(volume) != set(wanted) or source.get('optional', False) is not False or
                source.get('defaultMode', 0o644) != 0o644 or
                set(source) - {'name', 'optional', 'defaultMode'}):
            return False
    for group in ('containers', 'initContainers'):
        for container in pod.get(group, []):
            for mount in container.get('volumeMounts', []):
                if mount['name'] in managed and ('subPath' in mount or 'subPathExpr' in mount):
                    return False
    return True


def capture_configuration(app, c):
    """Record verified deployed settings, not pending saved desired settings."""
    import copy

    import reconcile
    name = app.lookup(c, 'deployment', 'gateway', ['spec.template.spec.volumes[?(@.name=="policy")].configMap.name'])
    old, _password, objects = reconcile.baseline(app, c, name)
    # Preserve the local first-install selection across recovery, never a gateway policy.
    if 'starter_role' in c:
        old['starter_role'] = c['starter_role']
    if old.get('mode') == 'oidc':
        registration = old['issuer']+'|'+old['client_id']+'|'+old['public_url']+'/auth/callback'
        if c.get('oidc_registration') == registration:
            old['oidc_registration'] = registration
    objects = app.reviewed_feature_baseline(old, objects, app.deployment_spec(old, objects))
    # verify_release deliberately requires a running one-replica gateway. Cold
    # backup also supports an intentionally stopped installation; compare the
    # complete rendered non-secret specification without pretending readiness.
    for obj in objects:
        if obj['kind'] not in {'Namespace', 'ConfigMap', 'Deployment', 'PersistentVolumeClaim', 'Service', 'Ingress'}:
            raise app.InputError('Unsupported managed configuration resource.')
        actual = json.loads(app.kube(c, 'get', obj['kind'], obj['metadata']['name'], '-o', 'json'))
        expected = copy.deepcopy(obj)
        if obj['kind'] == 'Deployment':
            expected['spec'].pop('replicas', None)
            # Kubernetes omits zero-valued EnvVar.value in JSON. A literal
            # EnvVar without value/valueFrom is semantically the empty string.
            pod = actual['spec']['template']['spec']
            for group in ('containers', 'initContainers'):
                for container in pod.get(group, []):
                    for entry in container.get('env', []):
                        if 'value' not in entry and 'valueFrom' not in entry:
                            entry['value'] = ''
        if not matches_managed_configuration(app, actual, expected):
            raise app.InputError('Deployed configuration drift; full recoverable capture cannot be established.')
    return old


def create_backup(velero, c, storage, offline, *, confirm_namespace=None, ttl=DEFAULT_TTL, note=None):
    if confirm_namespace is not None and confirm_namespace != c['namespace']:
        raise velero.app.InputError('--confirm-namespace does not match the saved target; nothing changed.')
    saved = capture_configuration(velero.app, c)
    deployment, volumes, resources = preflight(velero, c, offline)
    replicas = deployment['spec']['replicas']
    mode = 'offline' if offline else 'online'
    print(('Offline' if offline else 'Online')+' backup', flush=True)
    print('  Retention: '+ttl, flush=True)
    print(f'  Target: namespace {c["namespace"]}; home PVC and owned resources', flush=True)
    print(f'  Context: {c["context"]}', flush=True)
    print('  Application: '+('stopped during capture' if offline else 'stays running'), flush=True)
    print('  Staging: read-only source PVC; separate disk emptyDir ('+saved['storage_size']+')', flush=True)
    print('  Scope: includes tagged caches, credentials and SSH identities. Sparse files expand to logical bytes; capacity/read/storage failures remain errors. No global Velero policy is changed.', flush=True)
    if saved.get('session_token_auth', False):
        print('  NOTICE: session-token Secrets are excluded. A compatible restore disables session-token access. '
              'Verify primary login before enabling a fresh token after recovery.', flush=True)
    if note is None and sys.stdin.isatty():
        while True:
            answer = input('Backup note (optional; Enter leaves it empty): ')
            if not answer.strip():
                break
            if valid_note(answer):
                note = answer.strip()
                break
            print('Use up to 80 printable characters on one line.')
    warning = ('Offline capture causes downtime and may leave the gateway stopped on interruption.' if offline else
               'Online best-effort capture never stops, restarts or pauses the app. Runtime objects may be omitted and files may change; omissions/changes are recorded. Consistency is dirty/unverified even when none are observed. This is NOT a database-consistent or point-in-time snapshot.')
    print(flush=True)
    warning = 'WARNING: ' + warning
    warning += ' Temporary node staging holds sensitive data until helper cleanup.'
    if confirm_namespace is None:
        confirm(velero.app, warning, c['namespace'], backup=True)
    else:
        print(warning, flush=True)
    # Revalidate after the interactive pause, before any write.
    latest, latest_volumes, latest_resources = preflight(velero, c, offline)
    if capture_configuration(velero.app, c) != saved or latest['metadata']['resourceVersion'] != deployment['metadata']['resourceVersion'] or latest_volumes != volumes or latest_resources != resources:
        raise velero.app.InputError('Target changed during confirmation; no changes made.')
    name = 'hermes-'+datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')+'-'+uuid.uuid4().hex[:12]
    helper = stopped = None
    capture_may_be_active = False
    backup_creation_attempted = False
    succeeded = False
    target = Client(velero.app, c, c['namespace'])
    online_body = None
    cold_recovery = {}
    checking = offline and replicas > 0
    try:
        helper_config = dict(saved)
        print('\nCapture', flush=True)
        if 'image' not in helper_config:
            helper_config['image'] = velero.app.IMAGE
        if checking:
            print('  Checking home before stopping the gateway: '+name+'-check', flush=True)
            check_home(target, helper_config, name+'-check')
            latest, current_volumes, current_resources = preflight(velero, c, offline)
            if (latest['metadata']['resourceVersion'] != deployment['metadata']['resourceVersion']
                    or current_volumes != volumes or current_resources != resources
                    or capture_configuration(velero.app, c) != saved):
                raise velero.app.InputError('Target changed during inventory; refusing downtime.')
            checking = False
        if offline:
            stopped, helper, volumes = cold_start(velero, helper_config, deployment, name+'-cold', recovery=cold_recovery)
        else:
            online_body = helper_pod(helper_config, name+'-online')
            online_body['metadata']['labels'].pop(PREFIX+'cold-helper')
            online_body['metadata']['labels'][PREFIX+'online-helper'] = name
            helper = target.create(online_body)
            target.call('wait', '--for=condition=Ready', 'pod/'+helper['metadata']['name'], '--timeout=300s', timeout=330)
            live = target.get('pod', helper['metadata']['name'])
            if live['metadata']['uid'] != helper['metadata']['uid']:
                raise velero.app.InputError('Online helper identity changed.')
            helper = live
            volumes = required_volumes(velero.app, c, [helper], target.get('persistentvolumeclaims')['items'])
            volumes[0]['volume'] = 'payload'
        print('  Archive: creating', flush=True)
        evidence = run_payload(target, helper, 'hold', 'pack' if offline else 'pack-online', capacity_bytes(saved['storage_size']))
        print('  Archive: captured', flush=True)
        print('  Captured entries: '+str(evidence['entries']), flush=True)
        if offline and evidence.get('capture_mode') == 'offline':
            print('  Omitted Unix sockets: '+str(evidence['omitted_entries'])+' (runtime endpoints; recreated by applications)', flush=True)
        if not offline:
            print('  Omitted entries: '+str(evidence['omitted_entries']), flush=True)
            print('  Detected changes: '+str(evidence['changed_entries']), flush=True)
        resources = inventory(target, c['installation_id'], online=not offline)
        if not offline and ({r['uid'] for r in resources if r['resource'] == 'pods'} !=
                            {helper['metadata']['uid']} | {v['pod_uid'] for v in latest_volumes}
                            or any(r['resource'] == 'replicasets.apps' for r in resources)):
            raise velero.app.InputError('Online inventory must contain exactly the original gateway Pod and neutral carrier; no ReplicaSets.')
        body = backup_manifest(c, velero.c['namespace'], storage, name, mode, volumes, replicas, resources, ttl)
        if note is not None:
            body['metadata']['annotations'][PREFIX+'note'] = note
        if not offline:
            body['metadata']['annotations'][PREFIX+'inventory-policy'] = 'online-additional-pods-v1'
        body['metadata']['annotations'].update({PREFIX+'config': json.dumps(saved, sort_keys=True), PREFIX+'format': payload.FORMAT, PREFIX+'payload': json.dumps(evidence, sort_keys=True)})
        print(f'\nVelero backup\n  Name: {name}\n  Namespace: {velero.c["namespace"]}', flush=True)
        # Set before the request: a transport failure can mean API acceptance.
        capture_may_be_active = True
        backup_creation_attempted = True
        created = velero.create(body)
        completed = velero.wait('backups.velero.io', name, accept_failure=True)
        if completed['metadata']['uid'] != created['metadata']['uid']:
            raise velero.app.InputError('Backup identity changed during capture.')
        pvbs = velero.get('podvolumebackups.velero.io', selector='velero.io/backup-name='+name)['items']
        if any(p.get('status', {}).get('phase') not in VOLUME_TERMINAL for p in pvbs):
            raise velero.app.InputError('Volume capture still active or unknown; backup unverified.')
        capture_may_be_active = False
        good, expected, _size, errors = volume_evidence(completed, pvbs)
        status = completed.get('status', {})
        progress = status.get('progress', {})
        print('\nResult', flush=True)
        print('  Status: '+status.get('phase', 'not reported by Velero'), flush=True)
        print(f'  Resources: {progress.get("itemsBackedUp", "not yet reported")}/{progress.get("totalItems", "not yet reported")}', flush=True)
        print(f'  Volumes: {good}/{expected if expected is not None else "not yet reported"}', flush=True)
        print('  Processed: '+(human_size(_size) if _size is not None else 'not reported by Velero')+' (logical volume-data bytes; not physical/deduplicated storage)', flush=True)
        print('  Consistency: '+('offline; writers stopped' if offline else 'best-effort; dirty/unverified'), flush=True)
        print('  Recovery test: not performed', flush=True)
        for field in ('expiration', 'warnings', 'errors'):
            label = 'Expiry' if field == 'expiration' else field.title()
            value = status.get(field)
            print(f'  {label}: {value if value is not None else "not reported by Velero"}', flush=True)
        if offline:
            print('\nCleanup', flush=True)
            cold_finish(velero, c, stopped, helper, replicas)
            helper = None
        progress = status.get('progress', {})
        if _size is None or _size < evidence['archive_bytes']:
            raise velero.app.InputError('Backup did not process all payload bytes; not a full recovery point.')
        if status.get('phase') != 'Completed' or status.get('errors', 0) or errors or good != expected or not expected or progress.get('itemsBackedUp') != progress.get('totalItems') or not progress.get('totalItems'):
            raise velero.app.InputError('Backup '+name+': incomplete resource/volume evidence; not a verified full backup.')
        succeeded = True
        return 0
    except BaseException:
        if not backup_creation_attempted:
            print('No recovery point created; Velero Backup creation was not attempted.', flush=True)
            print('No Velero backup logs exist for this attempt. Check the capture error below.', flush=True)
        else:
            print('Check whether Velero accepted the request. If the Backup exists, inspect:', flush=True)
            print('  '+shlex.join(['kubectl', '--context', c['context'], '--namespace', velero.c['namespace'],
                                    'describe', 'backups.velero.io', name]), flush=True)
            print('With the Velero CLI (logs may be unavailable until completion):', flush=True)
            for action in ('describe', 'logs'):
                command = ['velero', 'backup', action, name, '--kubecontext', c['context'],
                           '--namespace', velero.c['namespace']]
                if action == 'describe':
                    command.append('--details')
                print('  '+shlex.join(command), flush=True)
        if checking:
            print('Inventory preflight failed. Gateway stop was not requested.', flush=True)
        elif offline:
            stopped = stopped if stopped is not None else cold_recovery.get('stopped')
            helper = helper if helper is not None else cold_recovery.get('helper')
            recovered = False
            if not backup_creation_attempted and stopped is not None and helper is not None:
                print('\nApplication recovery', flush=True)
                try:
                    recover_before_backup(velero, c, stopped, helper, replicas)
                    recovered = True
                except BaseException:  # noqa: BLE001 -- preserve capture failure, never leak raw recovery errors
                    print('  Recovery: incomplete or refused; helper removal and original replicas are not both verified. Inspect before changing writers.', flush=True)
            if not recovered:
                print(f'Backup {name}: application recovery requires attention. Original replicas={replicas}; helper={name}-cold. Capture may be active={capture_may_be_active}. Do not resume writes until all volume operations are terminal; inspect the saved context and Velero namespace.', flush=True)
        elif backup_creation_attempted:
            print(f'Inspect Backup {name} in {velero.c["namespace"]}; capture may continue. Application was not intentionally stopped.', flush=True)
        raise
    finally:
        if online_body is not None:
            # Cover API acceptance with a lost create response too. Removing our
            # carrier can fail a pending backup, but never interrupts the app.
            current = target.get('pod', online_body['metadata']['name'], optional=True)
            if current is not None:
                if (current['metadata'].get('labels', {}).get(PREFIX+'online-helper') != name
                        or (helper is not None and current['metadata']['uid'] != helper['metadata']['uid'])):
                    raise velero.app.InputError('Online helper identity changed; refusing cleanup of a replacement.')
                delete_exact(target, 'pods', current)
            print('\nCleanup\n  Helper: '+('removed' if current is not None else 'absent')+'\n  Application: was not stopped', flush=True)
            if not succeeded:
                print('  Any interrupted capture is unverified.', flush=True)


def restore_backup(velero, c, name, config_path=None):
    """Clean replacement with archive validation and fail-closed init gating."""
    exact_name(name)
    backup = owned_backup(velero.app, c, velero.get('backups.velero.io', name))
    if backup.get('metadata', {}).get('annotations', {}).get(PREFIX+'format') != payload.FORMAT:
        raise velero.app.InputError('Only the fresh single-home full archive format is supported; nothing deleted.')
    if backup.get('status', {}).get('phase') != 'Completed' or backup.get('status', {}).get('errors', 0):
        raise velero.app.InputError('Restore requires a Completed backup with no errors; nothing changed.')
    pvbs = velero.get('podvolumebackups.velero.io', selector='velero.io/backup-name='+name)['items']
    good, expected, _, errors = volume_evidence(backup, pvbs)
    if errors or not expected or good != expected:
        raise velero.app.InputError('Restore requires complete volume evidence; nothing changed.')
    if config_path is None:
        raise velero.app.InputError('Protected saved configuration path is required for clean restore.')
    from maintenance_backup_restore import clean_restore
    return clean_restore(velero, c, backup, pvbs, config_path)


def run(app, c, args):
    velero, storage = discover(app, c)
    if args.command == 'restore':
        if not args.accept_data_loss:
            raise app.InputError('--accept-data-loss is required; nothing changed.')
        return restore_backup(velero, c, args.backup, args.config)
    if args.backup_command == 'list':
        list_backups(velero, c)
        return 0
    if args.backup_command == 'delete':
        return delete_many(velero, c, args.backup, force=args.force)
    if args.backup_command == 'create':
        return create_backup(velero, c, storage, args.offline, confirm_namespace=args.confirm_namespace, ttl=args.ttl or DEFAULT_TTL, note=args.note)
    raise app.InputError('Unknown backup command.')


def configure_parser(subparsers):
    backup = subparsers.add_parser('backup', help='Create/list/delete sensitive full Velero backups')
    actions = backup.add_subparsers(dest='backup_command', required=True)
    create = actions.add_parser('create', help='Create and wait for a full filesystem backup')
    mode = create.add_mutually_exclusive_group(required=True)
    mode.add_argument('--online', action='store_true', help='Keep app running; best-effort archive with recorded omissions/changes; dirty/unverified, not a database/point-in-time snapshot')
    mode.add_argument('--offline', action='store_true', help='Stop writers; capture through a neutral helper Pod')
    create.add_argument('--note', type=backup_note, help='Short non-secret note shown by backup list (1–80 printable characters; if omitted, a terminal prompts, Enter skips)')
    create.add_argument('--ttl', type=retention, default=None, metavar='DURATION',
                        help='Retention for this backup only, in whole days or hours (e.g. 365d or 48h; default 30d)')
    create.add_argument('--confirm-namespace', metavar='NAMESPACE', help='Confirm the exact saved namespace instead of typing it interactively; all checks still apply')
    actions.add_parser('list', help='List this installation; size is reported volume-data bytes processed, not PVC capacity or physical/deduplicated storage')
    delete = actions.add_parser('delete', help='Delete exact recovery points after preflighting all names; stop on first failure')
    delete.add_argument('backup', metavar='BACKUP', nargs='+', type=exact_name, help='One or more exact names, in deletion order')
    delete.add_argument('--force', action='store_true', help='Skip the typing prompt only; does not bypass safety checks')
    restore = subparsers.add_parser('restore', help='Destructive clean replacement from a full Velero FSB backup',
                                    description='Requires a verified single-home-tar-v1 inventory/configuration, Velero 1.19 node-agent, local-path/Delete storage, reachable certificate-valid HTTPS archive download, --accept-data-loss and interactive context/namespace confirmation. Recreates the home PVC, gates restored Pods, reconciles saved settings and resumes original replicas only after complete recovery. Never overlays populated home data.')
    restore.add_argument('backup', type=exact_name)
    restore.add_argument('--accept-data-loss', action='store_true', required=True,
                         help='Acknowledge loss of post-backup conversations, settings, skills, workspace and SSH identities')
