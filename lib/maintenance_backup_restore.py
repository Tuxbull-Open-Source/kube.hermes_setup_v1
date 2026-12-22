"""Bounded Velero archive inspection; never extract files or print contents.

Archive layout: Velero v1.19.0 pkg/archive/parser.go. Versioned resource
copies must agree with the unversioned preferred copy. Unknown resources
fail closed rather than silently reducing the full-installation boundary.
"""
import copy
import fnmatch
import gzip
import io
import json
import os
import re
import tarfile
import time
import urllib.parse
import urllib.request
import uuid

import maintenance_credentials as credentials
from pathlib import Path, PurePosixPath

OWNER = 'hermes-setup-id'
MAX_ARCHIVE = 64 * 1024 * 1024
MAX_MEMBER = 4 * 1024 * 1024
MAX_MEMBERS = 10000
# Explicitly supported installer objects, not arbitrary owner-labelled workloads.
RESOURCES = {
    'pods': ('v1', 'Pod'),
    'persistentvolumeclaims': ('v1', 'PersistentVolumeClaim'),
    'configmaps': ('v1', 'ConfigMap'),
    'secrets': ('v1', 'Secret'),
    'services': ('v1', 'Service'),
    'deployments.apps': ('apps/v1', 'Deployment'),
    'replicasets.apps': ('apps/v1', 'ReplicaSet'),
    'ingresses.networking.k8s.io': ('networking.k8s.io/v1', 'Ingress'),
    'endpoints': ('v1', 'Endpoints'),
    'endpointslices.discovery.k8s.io': ('discovery.k8s.io/v1', 'EndpointSlice'),
}


# The init-hook plugin is the safety barrier, NOT resource modifiers. In 1.19
# modifier errors are recorded but object creation continues (restore.go).
# The init-hook action instead returns errors and prevents Pod creation. It
# preserves restore-wait before our never-completing gate. Archive validation
# rejects annotations that override spec hooks and sidecar init containers.
# Sources: pkg/restore/actions/init_restorehook_pod_action.go and
# internal/hook/item_hook_handler.go at v1.19.0.
DATA_RESOURCES = ['persistentvolumeclaims', 'configmaps', 'secrets', 'services',
                  'ingresses.networking.k8s.io', 'pods']
GATE = 'hermes-clean-restore-gate'


def data_restore(c, namespace, name, backup, modifiers, policy=None):
    gate = {'name': GATE, 'image': c['image'],
            'command': ['/opt/hermes/.venv/bin/python', '-I', '-c',
                        'import time\nwhile True: time.sleep(3600)'],
            'volumeMounts': [{'name': 'home', 'mountPath': '/backup/home'},
                             {'name': 'payload', 'mountPath': '/backup/payload', 'readOnly': True}],
            'securityContext': {'runAsUser': 0, 'runAsGroup': 0,
                                'runAsNonRoot': False, 'readOnlyRootFilesystem': True,
                                'allowPrivilegeEscalation': False,
                                'capabilities': {'drop': ['ALL'], 'add': ['CHOWN', 'DAC_OVERRIDE', 'FOWNER', 'SETFCAP']}},
            'resources': {'requests': {'cpu': '10m', 'memory': '32Mi'},
                          'limits': {'memory': '512Mi'}}}
    return {'apiVersion': 'velero.io/v1', 'kind': 'Restore',
            'metadata': {'name': name, 'namespace': namespace,
                         'labels': {OWNER: c['installation_id']}},
            'spec': {'backupName': backup, 'includedNamespaces': [c['namespace']],
                     'includedResources': DATA_RESOURCES,
                     'includeClusterResources': False, 'restorePVs': False,
                     'existingResourcePolicy': 'none',
                     'labelSelector': {'matchLabels': {OWNER: c['installation_id']}},
                     'resourceModifier': {'kind': 'ConfigMap', 'name': modifiers},
                     **({'resourcePolicy': {'kind': 'ConfigMap', 'name': policy}} if policy else {}),
                     'itemOperationTimeout': '4h0m0s',
                     'hooks': {'resources': [{'name': 'hold-application-stopped',
                                             'includedNamespaces': [c['namespace']],
                                             'postHooks': [{'init': {'initContainers': [gate]}}]}]}}}


def wait_https(app, c):
    """Allow bounded ingress convergence after a successful Pod rollout."""
    for attempt in range(6):
        try:
            app.probe_https(c)
            return
        except (ValueError, OSError):
            if attempt == 5:
                raise
            time.sleep(2)


def claim_contract(claim):
    value = copy.deepcopy(claim)
    value.pop('status', None)
    for key in ('resourceVersion', 'managedFields'):
        value['metadata'].pop(key, None)
    return value


def validate_claim_binding(c, claim, pv):
    ref = pv.get('spec', {}).get('claimRef', {})
    if (claim.get('status', {}).get('phase') != 'Bound'
            or claim['spec'].get('storageClassName') != c['storage_class']
            or pv.get('spec', {}).get('storageClassName') != c['storage_class']
            or pv.get('spec', {}).get('persistentVolumeReclaimPolicy') != 'Delete'
            or (ref.get('uid'), ref.get('name'), ref.get('namespace')) !=
               (claim['metadata']['uid'], claim['metadata']['name'], c['namespace'])):
        raise ValueError('Live claim/PV binding or reclaim policy is unsafe for clean replacement.')


def verify_restored_resources(objects, observed, operation, identity, before):
    expected = {key for key in objects if key[0] in DATA_RESOURCES}
    for key in expected:
        meta = observed.get(key, {})
        if (not meta.get('uid') or meta.get('uid') in {objects[key]['metadata']['uid'], before.get(key, {}).get('uid')}
                or meta.get('labels', {}).get(OWNER) != identity
                or meta.get('labels', {}).get('velero.io/restore-name') != operation):
            raise ValueError('Restored resource missing, foreign, reused or not created by this Restore.')
    unexpected = {key for key, meta in observed.items() if meta.get('labels', {}).get(OWNER) == identity
                  and key[0] not in {'endpoints', 'endpointslices.discovery.k8s.io'}} - expected
    if unexpected:
        raise ValueError('Unexpected owned objects appeared during restoration; no resume allowed.')


def verify_restored_volumes(plan, uid, pods, pvrs, namespace):
    seen = set()
    for pvr in pvrs:
        spec, status = pvr.get('spec', {}), pvr.get('status', {})
        pod = spec.get('pod', {})
        key = pod.get('name'), spec.get('volume')
        if (key in seen or key not in plan['snapshots']
                or pvr.get('metadata', {}).get('labels', {}).get('velero.io/restore-uid') != uid
                or pod.get('namespace') != namespace
                or pod.get('uid') != pods.get(pod.get('name'), {}).get('metadata', {}).get('uid')
                or spec.get('snapshotID') != plan['snapshots'][key]
                or status.get('phase') != 'Completed'):
            raise ValueError('Restored volume evidence is incomplete or changed; application stays stopped.')
        seen.add(key)
    if seen != set(plan['snapshots']):
        raise ValueError('Missing required PodVolumeRestore; application stays stopped.')


def check_boundary(metadata, identity, *, require_gateway=True):
    """Account for every namespaced object, without fetching Secret contents."""
    metadata = dict(metadata)
    owned = {key: meta for key, meta in metadata.items() if meta.get('labels', {}).get(OWNER) == identity}
    if any(key[0] == 'persistentvolumeclaims' and key[1] != 'home' for key in metadata):
        raise ValueError('Only single-home storage may enter the deletion boundary.')
    if any(meta.get('labels', {}).get(OWNER) not in (None, identity) for meta in metadata.values()):
        raise ValueError('Conflicting installation ownership in target namespace.')
    if any(key[0] not in RESOURCES for key in owned):
        raise ValueError('Unsupported owned resource; clean replacement boundary needs review.')
    allowed = set(owned)
    uids = {meta['uid'] for meta in owned.values()}
    derived = {'replicasets.apps', 'pods', 'endpoints', 'endpointslices.discovery.k8s.io'}
    changed = True
    while changed:
        changed = False
        for key, meta in metadata.items():
            if key not in allowed and key[0] in derived and any(o.get('uid') in uids and o.get('controller') for o in meta.get('ownerReferences', [])):
                allowed.add(key)
                uids.add(meta['uid'])
                changed = True
    for key, meta in metadata.items():
        if key in allowed:
            continue
        # Kubernetes-created namespace infrastructure is not installation data.
        if key in {('serviceaccounts', 'default'), ('configmaps', 'kube-root-ca.crt')}:
            continue
        if key[0] in {'events', 'events.events.k8s.io'}:
            continue
        raise ValueError('Unexpected/unowned namespace resource blocks restore: '+key[0]+'/'+key[1])
    if require_gateway and {key for key in owned if key[0] == 'deployments.apps'} != {('deployments.apps', 'gateway')}:
        raise ValueError('Expected exactly the owned gateway Deployment.')
    return {key: metadata[key] for key in allowed}


def deletion_request(resource, meta, namespace):
    if resource not in RESOURCES:
        raise ValueError('Deletion outside supported namespaced boundary.')
    if (meta.get('namespace') != namespace or not meta.get('uid') or not meta.get('resourceVersion')
            or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', value)
                   for value in (namespace, meta.get('name', '')))):
        raise ValueError('Deletion identity/concurrency metadata is missing.')
    api, _ = RESOURCES[resource]
    prefix = '/api/v1' if api == 'v1' else '/apis/'+api
    path = prefix+'/namespaces/'+namespace+'/'+resource.split('.')[0]+'/'+meta['name']
    return ({'apiVersion': 'v1', 'kind': 'DeleteOptions', 'propagationPolicy': 'Foreground',
             'preconditions': {'uid': meta['uid'], 'resourceVersion': meta['resourceVersion']}}, path)


def capture_notice(evidence):
    if evidence.get('capture_mode') == 'offline':
        return ('Cold runtime exclusions: omitted Unix sockets='+str(evidence['omitted_entries'])
                +'. Socket endpoints are recreated by their applications; captured durable entries remain strictly verified.')
    if evidence.get('capture_mode') != 'online':
        return ''
    return ('WARNING: Online best-effort capture has dirty/unverified consistency; omitted entries='
            +str(evidence['omitted_entries'])+'; changed entries='+str(evidence['changed_entries'])
            +'. Restoring and verifying the captured tree does not establish full source fidelity or database consistency.')


def archival_gateway_pods(c, backup, objects, volumes):
    """Classify the single online Deployment additional-item Pod, never restore it.

    Older captures omitted it from inventory because the Backup label selector
    is bypassed by additional-item collection. Require the exact supported
    gateway template/selector and ReplicaSet naming relationship, not merely an
    owner label. This is archival classification, not authority to run the Pod.
    """
    carriers = {v['pod'] for v in volumes}
    extras = [obj for (kind, name), obj in objects.items() if kind == 'pods' and name not in carriers]
    if not extras:
        return []
    if backup['metadata']['annotations'].get('hermes-setup.io/mode') != 'online' or len(extras) != 1:
        raise ValueError('Unexpected backed-up Pods; review the backup boundary.')
    dep = objects[('deployments.apps', 'gateway')]
    template = dep['spec']['template']
    selector = dep['spec']['selector']

    def matches(actual, expected):
        if isinstance(expected, dict):
            return isinstance(actual, dict) and all(k in actual and matches(actual[k], v) for k, v in expected.items())
        if isinstance(expected, list):
            return isinstance(actual, list) and len(actual) == len(expected) and all(matches(a, e) for a, e in zip(actual, expected))
        return actual == expected

    pod = extras[0]
    meta = pod['metadata']
    labels = meta.get('labels', {})
    hash_value = labels.get('pod-template-hash', '')
    refs = meta.get('ownerReferences', [])
    expected_rs = 'gateway-'+hash_value
    if (pod.get('kind') != 'Pod' or meta.get('namespace') != c['namespace']
            or labels.get(OWNER) != c['installation_id']
            or not re.fullmatch('[a-z0-9]{1,16}', hash_value)
            or not re.fullmatch(re.escape(expected_rs)+r'-[a-z0-9]{5}', meta['name'])
            or len(refs) != 1 or refs[0].get('apiVersion') != 'apps/v1'
            or refs[0].get('kind') != 'ReplicaSet' or refs[0].get('name') != expected_rs
            or not refs[0].get('uid') or refs[0].get('controller') is not True
            or not selector.get('matchLabels') or selector.get('matchExpressions')
            or not matches(labels, selector['matchLabels'])
            or any(not matches(meta.get(field, {}), template.get('metadata', {}).get(field, {}))
                   for field in ('labels', 'annotations'))
            or not matches(pod['spec'], template['spec'])
            or any(len(pod['spec'].get(k, [])) != len(template['spec'].get(k, []))
                   for k in ('containers', 'initContainers', 'volumes'))):
        raise ValueError('Additional Pod is not the archived gateway template/owner; nothing deleted.')
    rs = objects.get(('replicasets.apps', expected_rs))
    if rs is not None and (rs['metadata']['uid'] != refs[0]['uid'] or not any(
            o.get('uid') == dep['metadata']['uid'] and o.get('controller') is True
            for o in rs['metadata'].get('ownerReferences', []))):
        raise ValueError('Archived ReplicaSet ownership disagrees; nothing deleted.')
    return [meta['name']]


def restore_objects(objects, plan):
    """Only validated carrier Pods enter the data restore/readback boundary."""
    excluded = {('pods', name) for name in plan['archival_pods']}
    if plan.get('reset_native'):
        excluded.update((kind, name) for kind, name in objects if kind == 'secrets' and
                        re.fullmatch(r'gateway-basic|gateway-password-[0-9a-f]{24}', name))
    return {key: obj for key, obj in objects.items() if key not in excluded}


def restore_policy(c, namespace, name, objects):
    # Velero v1.19: RestoreSpec.ResourcePolicy; resource_policies.go
    # NamespacedFilterPolicy/ResourceFilter.names; restore.go filters BEFORE
    # creating objects. Unlike modifiers, this is a selection boundary.
    # No controllers are selected, so none can add their application Pods.
    rules = []
    for resource in DATA_RESOURCES:
        names = sorted(key[1] for key in objects if key[0] == resource)
        if names:
            for value in names:
                if not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', value):
                    raise ValueError('Restore policy requires exact names, not patterns.')
            rules.append({'kinds': [resource], 'names': names,
                          'labelSelector': {'matchLabels': {OWNER: c['installation_id']}}})
    return {'apiVersion': 'v1', 'kind': 'ConfigMap', 'immutable': True,
            'metadata': {'name': name, 'namespace': namespace, 'labels': {OWNER: c['installation_id']}},
            'data': {'policy.json': json.dumps({'version': 'v1', 'namespacedFilterPolicies': [
                {'namespaces': [c['namespace']], 'resourceFilters': rules}]})}}


def check_token_source(saved, objects, volumes):
    enabled = saved.get('session_token_auth', False)
    if (type(enabled) is not bool or sum(v['name'] == 'session-token' for v in volumes) != int(enabled)
            or any(k == 'secrets' and name.startswith('gateway-session-token-') for k, name in objects)):
        raise ValueError('Unsafe session-token archive; nothing deleted. Check Secret exclusion and enabled/disabled state.')
    return enabled


def validate_inventory(c, backup, objects, pvbs, *, ownership=None):
    """Prove required objects and FSB associations before planning deletion."""
    import maintenance_backup as b
    try:
        ann = backup['metadata']['annotations']
        if ann.get('hermes-setup.io/format') != b.payload.FORMAT:
            raise ValueError('Only fresh single-home full archives are supported; nothing deleted.')
        payload_evidence = b.validate_payload_evidence(strict_json(ann['hermes-setup.io/payload']),
                                                       mode=ann.get('hermes-setup.io/mode', 'offline'))
        saved = strict_json(ann['hermes-setup.io/config'])
        # Token Secrets are never restorable, even if retired or omitted from annotations.
        template = objects[('deployments.apps', 'gateway')]['spec'].get('template', {})
        volumes = template.get('spec', {}).get('volumes', [])
        check_token_source(saved, objects, volumes)
        capacity = b.capacity_bytes(saved['storage_size'])
        if payload_evidence['archive_bytes'] > capacity or payload_evidence['logical_bytes'] + payload_evidence['entries']*4096 > capacity:
            raise ValueError('Payload exceeds declared staging or fresh PVC capacity; nothing deleted.')
        for field in ('namespace', 'context', 'installation_id', 'storage_class', 'ssh_target', 'ssh_identity'):
            if saved.get(field) != c.get(field):
                raise ValueError('Cross-target or storage migration is not supported.')
        replicas = int(ann['hermes-setup.io/replicas'])
        if replicas not in (0, 1):
            raise ValueError('Only the supported zero/one gateway topology can be restored.')
        inventory = strict_json(ann['hermes-setup.io/inventory'])
        # Metrics are virtual observations; early development captures listed
        # them even though Velero correctly omits them from resource archives.
        inventory = [v for v in inventory if not v['resource'].endswith('.metrics.k8s.io')]
        recorded = {(v['resource'], v['name']): v['uid'] for v in inventory}
        actual = {k: v['metadata']['uid'] for k, v in objects.items() if k[0] != 'namespaces'}
        volumes = strict_json(ann['hermes-setup.io/volumes'])
        archival_pods = archival_gateway_pods(c, backup, objects, volumes)
        # Narrow compatibility for old online selector inventories. Never remove
        # recorded entries from comparison: their UIDs must still match exactly.
        legacy_extra = {('pods', name) for name in archival_pods} - set(recorded)
        if legacy_extra:
            selector = {'matchLabels': {OWNER: c['installation_id']}, 'matchExpressions': [
                {'key': 'pod-template-hash', 'operator': 'DoesNotExist'}]}
            if (ann.get('hermes-setup.io/inventory-policy') is not None
                    or backup.get('spec', {}).get('labelSelector') != selector):
                raise ValueError('Unrecorded additional Pod is not a legacy online capture.')
            # Old inventories provide no Pod UID attestation. Require the
            # surviving ReplicaSet UID to prove the complete ownership chain
            # back to the archived Deployment UID. A matching name is not proof.
            for key in legacy_extra:
                ref = objects[key]['metadata']['ownerReferences'][0]
                rs = (ownership or {}).get(('replicasets.apps', ref['name']), {})
                dep_uid = objects[('deployments.apps', 'gateway')]['metadata']['uid']
                if (rs.get('uid') != ref['uid'] or rs.get('namespace') != c['namespace']
                        or rs.get('labels', {}).get(OWNER) != c['installation_id']
                        or not any(o.get('apiVersion') == 'apps/v1' and o.get('kind') == 'Deployment'
                                   and o.get('name') == 'gateway' and o.get('uid') == dep_uid
                                   and o.get('controller') is True for o in rs.get('ownerReferences', []))):
                    raise ValueError('Legacy additional Pod lacks a verified ReplicaSet/Deployment UID chain; nothing deleted.')
        compared = {k: uid for k, uid in actual.items() if k not in legacy_extra}
        if len(recorded) != len(inventory) or recorded != compared:
            raise ValueError('Archive and recorded resource inventory disagree; nothing deleted.')
        if {k for k in objects if k[0] == 'deployments.apps'} != {('deployments.apps', 'gateway')}:
            raise ValueError('Unsupported controller inventory.')
        claims = {'home'}
        if {k[1] for k in objects if k[0] == 'persistentvolumeclaims'} != claims:
            raise ValueError('Backup must contain exactly the home PVC.')
        volumes = strict_json(ann['hermes-setup.io/volumes'])
        if len(volumes) != len(claims) or {v['claim'] for v in volumes} != claims:
            raise ValueError('Incomplete claim/volume inventory.')
        snapshots = {}
        for v in volumes:
            pod = objects[('pods', v['pod'])]
            pvc = objects[('persistentvolumeclaims', v['claim'])]
            if (pod['metadata']['uid'] != v['pod_uid'] or pvc['metadata']['uid'] != v['claim_uid']
                    or pvc['spec']['storageClassName'] != saved['storage_class']
                    or pvc['spec'].get('dataSource') or pvc['spec'].get('dataSourceRef')
                    or pvc['spec'].get('selector') or pvc['spec'].get('volumeMode', 'Filesystem') != 'Filesystem'):
                raise ValueError('Archive PVC identity/provisioning mismatch.')
            found = [vol for vol in pod['spec']['volumes'] if vol['name'] == 'home'
                     and vol.get('persistentVolumeClaim', {}).get('claimName') == v['claim']]
            carriers = [vol for vol in pod['spec']['volumes'] if vol['name'] == 'payload'
                        and vol.get('emptyDir') == {'sizeLimit': saved['storage_size']}]
            if v['volume'] != 'payload' or len(carriers) != 1:
                raise ValueError('Full archive requires the isolated bounded payload volume.')
            evidence = [p for p in pvbs if p.get('metadata', {}).get('labels', {}).get('velero.io/backup-uid') == backup['metadata']['uid']
                        and tuple(p.get('spec', {}).get('pod', {}).get(k) for k in ('name', 'namespace', 'uid')) == (v['pod'], c['namespace'], v['pod_uid'])
                        and p.get('spec', {}).get('volume') == v['volume']]
            if len(found) != 1 or len(evidence) != 1:
                raise ValueError('Archive Pod/volume evidence mismatch.')
            p = evidence[0]
            if (p['metadata'].get('labels', {}).get('velero.io/pvc-uid')
                    or p['metadata'].get('annotations', {}).get('velero.io/pvc-name')
                    or p.get('status', {}).get('phase') != 'Completed'
                    or not p.get('status', {}).get('snapshotID')):
                raise ValueError('FSB claim/snapshot evidence mismatch.')
            progress = p['status'].get('progress', {})
            if (type(progress.get('bytesDone')) is not int
                    or progress['bytesDone'] < payload_evidence['archive_bytes']
                    or progress['bytesDone'] != progress.get('totalBytes')):
                raise ValueError('FSB did not process all required payload bytes; nothing deleted.')
            snapshots[(v['pod'], v['volume'])] = p['status']['snapshotID']
        # Every restored Pod must be an actual data carrier, not an extra workload.
        if {k[1] for k in objects if k[0] == 'pods'} != {v['pod'] for v in volumes} | set(archival_pods):
            raise ValueError('Unexpected backed-up Pods; review the backup boundary.')
        for (resource, _), obj in objects.items():
            if resource != 'pods':
                continue
            spec = obj['spec']
            if (any('hook.restore.velero.io/' in a for a in obj['metadata'].get('annotations', {}))
                    or any(i.get('restartPolicy') or i['name'] in (GATE, 'restore-wait') for i in spec.get('initContainers', []))
                    or spec.get('ephemeralContainers') or spec.get('hostPID') or spec.get('hostIPC')
                    or any('hostPath' in v for v in spec.get('volumes', []))):
                raise ValueError('Unsafe restore hook/sidecar/Pod cannot be staged.')
        return {'config': saved, 'replicas': replicas, 'snapshots': snapshots, 'volumes': volumes,
                'payload': payload_evidence, 'archival_pods': archival_pods}
    except (KeyError, TypeError, OverflowError):
        raise ValueError('Incomplete backup inventory/configuration; contents suppressed.') from None


def strict_json(raw):
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError('Duplicate JSON key.')
            value[key] = item
        return value
    return json.loads(raw, object_pairs_hook=pairs)


def read_archive(raw, c):
    """Return in-memory objects. Reject links, ambiguous paths and bombs."""
    if len(raw) > MAX_ARCHIVE:
        raise ValueError('Backup archive exceeds bounded inspection limit.')
    objects, copies, seen = {}, [], set()
    total = 0
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
            unpacked = compressed.read(MAX_ARCHIVE+1)
        if len(unpacked) > MAX_ARCHIVE:
            raise ValueError('Expanded archive exceeds bounded inspection limit.')
        with tarfile.open(fileobj=io.BytesIO(unpacked), mode='r:') as tar:
            for index, member in enumerate(tar):
                path = PurePosixPath(member.name)
                if (index >= MAX_MEMBERS or member.name in seen or path.is_absolute()
                        or '..' in path.parts or '\\' in member.name
                        or str(path) != member.name.rstrip('/')
                        or not (member.isdir() or member.isfile())
                        or member.sparse is not None):
                    raise ValueError('Unsafe or duplicate archive member.')
                seen.add(member.name)
                if member.isdir():
                    continue
                total += member.size
                if member.size > MAX_MEMBER or total > MAX_ARCHIVE:
                    raise ValueError('Backup archive exceeds bounded inspection limit.')
                parts = list(path.parts)
                if parts == ['metadata', 'version']:
                    continue
                if len(parts) < 4 or parts[0] != 'resources':
                    raise ValueError('Unsupported archive layout.')
                resource = parts[1]
                versioned = parts[2] not in ('namespaces', 'cluster')
                version = parts.pop(2).removesuffix('-preferredversion') if versioned else None
                obj = strict_json(tar.extractfile(member).read())
                meta = obj['metadata']
                if resource == 'namespaces':
                    if parts != ['resources', 'namespaces', 'cluster', c['namespace']+'.json']:
                        raise ValueError('Archive namespace boundary mismatch.')
                    expected = ('v1', 'Namespace')
                else:
                    if resource not in RESOURCES:
                        raise ValueError('Unsupported archive resource type.')
                    if (len(parts) != 5 or parts[2:4] != ['namespaces', c['namespace']]
                            or meta.get('namespace') != c['namespace']):
                        raise ValueError('Archive namespace boundary mismatch.')
                    expected = RESOURCES[resource]
                if ((obj.get('apiVersion'), obj.get('kind')) != expected
                        or parts[-1] != meta['name']+'.json'
                        or not meta.get('uid')
                        or meta.get('labels', {}).get(OWNER) != c['installation_id']
                        or (version is not None and version != expected[0].split('/')[-1])):
                    raise ValueError('Archive resource identity/ownership mismatch.')
                key = resource, meta['name']
                if versioned:
                    copies.append((key, obj))
                elif key in objects:
                    raise ValueError('Duplicate archive resource identity.')
                else:
                    objects[key] = obj
        for key, obj in copies:
            if key not in objects or objects[key] != obj:
                raise ValueError('Versioned archive copies disagree or lack preferred object.')
        if not objects:
            raise ValueError('Backup archive has no supported resources.')
        return objects
    except (tarfile.TarError, OSError, EOFError, KeyError, TypeError, UnicodeError, RecursionError):
        raise ValueError('Invalid backup archive; contents suppressed.') from None


def verify_restore_warnings(velero, backup, restored, objects):
    count = restored.get('status', {}).get('warnings', 0)
    if not count:
        return
    raw = download_archive(velero, backup, 'RestoreResults', restored['metadata']['name'])
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            raw = stream.read(MAX_ARCHIVE + 1)
        if len(raw) > MAX_ARCHIVE:
            raise ValueError('Restore results exceed bounded inspection limit.')
    result = strict_json(raw)
    warnings = result.get('warnings', {})
    allowed = {obj['spec']['volumeName'] for key, obj in objects.items()
               if key[0] == 'persistentvolumeclaims' and obj['spec'].get('volumeName')}
    lines = warnings.get('cluster', [])
    if (result.get('errors') or set(warnings) != {'cluster'} or len(lines) != count
            or len(lines) != len(allowed)
            or {line.rsplit('/resources/persistentvolumes/cluster/', 1)[-1]
                for line in lines} != {name + '.json: no such file or directory' for name in allowed}
            or not all('/resources/persistentvolumes/cluster/' in line for line in lines)):
        raise ValueError('Unclassified restore warnings; application remains gated.')
    print('Verified expected missing archived PV warnings: the fresh home PVC is dynamically provisioned.', flush=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Backup archive redirects are not accepted.')


def download_archive(velero, backup, target_kind="BackupContents", target_name=None):
    """Use official DownloadRequest/BackupContents. Never log signed URLs."""
    location = velero.get('backupstoragelocations.velero.io', backup['spec']['storageLocation'])
    if location.get('status', {}).get('phase') != 'Available':
        raise ValueError('Selected backup storage location is not Available.')
    config = location.get('spec', {}).get('config', {})
    origins = {urllib.parse.urlsplit(config[key]).netloc.lower() for key in ('publicUrl', 's3Url')
               if config.get(key) and urllib.parse.urlsplit(config[key]).scheme == 'https'}
    if not origins:
        raise ValueError('Archive inspection requires a configured HTTPS publicUrl/s3Url on the selected BSL; no storage settings were changed.')
    name = 'hermes-inspect-'+uuid.uuid4().hex[:20]
    request = velero.create({'apiVersion': 'velero.io/v1', 'kind': 'DownloadRequest',
                            'metadata': {'name': name, 'namespace': velero.c['namespace']},
                            'spec': {'target': {'kind': target_kind, 'name': target_name or backup['metadata']['name']}}})
    deadline = time.monotonic()+120
    while time.monotonic() < deadline:
        live = velero.get('downloadrequests.velero.io', name)
        if live['metadata']['uid'] != request['metadata']['uid']:
            raise ValueError('Archive download request identity changed.')
        status = live.get('status', {})
        if status.get('phase') == 'Failed':
            raise ValueError('Velero could not authorize archive download; no target changed.')
        if status.get('phase') == 'Processed' and status.get('downloadURL'):
            url = status['downloadURL']
            parsed = urllib.parse.urlsplit(url)
            if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment
                    or parsed.netloc.lower() not in origins):
                raise ValueError('Sensitive backup inspection requires an accessible certificate-valid HTTPS download endpoint; do not disable TLS checks.')
            try:
                opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
                with opener.open(url, timeout=30) as response:
                    raw = response.read(MAX_ARCHIVE+1)
                if len(raw) > MAX_ARCHIVE:
                    raise ValueError('Archive exceeds inspection limit.')
                return raw
            except Exception:  # noqa: BLE001 -- never expose signed URL in transport diagnostics
                raise ValueError('Archive download failed; URL and contents suppressed. Verify endpoint reachability/TLS from the installer host.') from None
        time.sleep(2)
    raise ValueError('Archive download authorization timed out; no target changed.')


def metadata_inventory(target):
    result = {}
    kinds = target.call('api-resources', '--verbs=list', '--namespaced=true', '-o', 'name').splitlines()
    for kind in sorted(set(kinds)):
        # Metrics API exposes virtual observations, not restorable API objects.
        if kind.endswith('.metrics.k8s.io'):
            continue
        if not re.fullmatch('[a-z0-9.-]+', kind):
            raise ValueError('Unsafe API discovery resource.')
        raw = target.call('get', kind, '-o=jsonpath-as-json={.items[*].metadata}')
        for meta in strict_json(raw):
            key = kind, meta['name']
            if key in result or not meta.get('uid') or not meta.get('resourceVersion'):
                raise ValueError('Incomplete namespace inventory.')
            result[key] = meta
    return result


def get_metadata(target, kind, name):
    raw = target.call('get', kind, name, '--ignore-not-found', '-o=jsonpath-as-json={.metadata}')
    values = strict_json(raw) if raw.strip() else []
    return values[0] if values else None


def remove_exact(target, resource, meta):
    body, path = deletion_request(resource, meta, target.c['namespace'])
    target.call('delete', '--raw='+path, '-f', '-', data=json.dumps(body))
    deadline = time.monotonic()+300
    while time.monotonic() < deadline:
        live = get_metadata(target, resource, meta['name'])
        if live is None:
            return
        if live['uid'] != meta['uid']:
            raise ValueError('Resource replaced during deletion; stop and inspect concurrent changes.')
        time.sleep(2)
    raise ValueError('Resource deletion remains pending; application must stay stopped.')


def no_active_operations(velero, c, backup=None):
    for kind in ('backups.velero.io', 'restores.velero.io'):
        for obj in velero.get(kind)['items']:
            spec = obj.get('spec', {})
            namespaces = spec.get('includedNamespaces', [])
            if (not namespaces or any(fnmatch.fnmatchcase(c['namespace'], pattern) for pattern in namespaces)) and obj.get('status', {}).get('phase') not in {'Completed', 'PartiallyFailed', 'Failed', 'FailedValidation'}:
                raise ValueError('An overlapping Velero operation is active or unclassified.')
    for kind in ('podvolumebackups.velero.io', 'podvolumerestores.velero.io'):
        for obj in velero.get(kind)['items']:
            namespace = obj.get('spec', {}).get('pod', {}).get('namespace')
            if (not namespace or namespace == c['namespace']) and obj.get('status', {}).get('phase') not in {'Completed', 'Failed', 'Canceled'}:
                raise ValueError('A volume operation is still active or unclassified; no recovery allowed.')
    if backup is not None and any(v.get('spec', {}).get('backupName') == backup['metadata']['name']
           for v in velero.get('deletebackuprequests.velero.io')['items']):
        raise ValueError('Selected backup has a deletion request; no restore allowed.')


def config_path_ready(app, path, c):
    path = Path(path)
    if (any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file()
            or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o7777 != 0o600
            or path.parent.stat().st_mode & 0o7777 != 0o700
            or not os.access(path.parent, os.W_OK) or app.validate(app.load(path)) != c):
        raise ValueError('Restore requires unchanged saved settings in an operator-owned mode-600 file and writable mode-700 directory.')


def restore_modifiers(c, namespace, name):
    # Only non-safety-critical metadata adjustments. Init hook is fail-closed.
    rules = [{'conditions': {'groupResource': 'persistentvolumeclaims', 'namespaces': [c['namespace']]},
              'mergePatches': [{'patchData': json.dumps({'spec': {'volumeName': None},
                  'metadata': {'annotations': {'pv.kubernetes.io/bind-completed': None,
                      'pv.kubernetes.io/bound-by-controller': None,
                      'volume.kubernetes.io/selected-node': None}}})}]},
             {'conditions': {'groupResource': 'pods', 'namespaces': [c['namespace']]},
              'mergePatches': [{'patchData': json.dumps({'metadata': {'ownerReferences': None,
                   'labels': {OWNER: c['installation_id']}, 'finalizers': None},
                   'spec': {'automountServiceAccountToken': False}})}]}]
    return {'apiVersion': 'v1', 'kind': 'ConfigMap', 'immutable': True,
            'metadata': {'name': name, 'namespace': namespace, 'labels': {OWNER: c['installation_id']}},
            'data': {'modifiers.json': json.dumps({'version': 'v1', 'resourceModifierRules': rules})}}


def check_auth_inputs(actual, expected):
    """Reject additional credential sources or changed launch arguments before startup."""
    for group in ('containers', 'initContainers'):
        if len(actual.get(group, [])) != len(expected.get(group, [])):
            raise ValueError('Unexpected recovery container count.')
        for container, wanted in zip(actual.get(group, []), expected.get(group, [])):
            for field in ('command', 'args', 'envFrom'):
                if container.get(field, []) != wanted.get(field, []):
                    raise ValueError('Recovery container launch or authentication inputs changed.')
            env = copy.deepcopy(container.get('env', []))
            for entry in env:
                if 'valueFrom' not in entry:
                    entry.setdefault('value', '')
            if env != wanted.get('env', []):
                raise ValueError('Recovery environment does not match the managed configuration.')


def verify_config_objects(app, saved, objects):
    """Prove restored non-secret configuration against the installed renderer."""
    from maintenance_backup import matches_managed_configuration

    saved = app.validate(saved)
    deployment = objects[('deployments.apps', 'gateway')]
    volumes = deployment['spec']['template']['spec']['volumes']
    enabled = check_token_source(saved, objects, volumes)
    policy_name = next(v['configMap']['name'] for v in volumes if v['name'] == 'policy')
    policy = objects[('configmaps', policy_name)]
    data = policy['data']
    legacy = 'skills' not in strict_json(data['config.yaml'])
    native = saved['mode'] == 'username-password'
    if enabled or (native and policy_name != 'gateway-policy'):
        # Reproduce the original immutable revision before deriving a new one.
        # Add-on toggles can postdate it; only those flags and local metadata may differ.
        import reconcile
        release = strict_json(data['release.json'])
        password = release['password_secret']
        if not re.fullmatch(r'gateway-basic|gateway-password-[0-9a-f]{24}', password):
            raise ValueError('Invalid password Secret reference in archived policy.')
        source = app.validate(dict(release['config']))
        if source.get('session_token_auth', False) != enabled:
            raise ValueError('Archived policy disagrees with session-token settings.')
        comparable = dict(source)
        for field in ('starter_role', 'oidc_registration', 'ansible_bootstrap', 'ssh_keygen'):
            comparable.pop(field, None)
            if field in saved:
                comparable[field] = saved[field]
        if not legacy:
            comparable.setdefault('skills_write_approval', True)
            saved.setdefault('skills_write_approval', True)
        if comparable != saved:
            raise ValueError('Archived authentication settings disagree with the backup.')
        revision = app.revision_objects(source, password, legacy_skills_policy=legacy,
                                        session_token_secret=release.get('session_token_secret'))[1]
        if revision['metadata']['name'] != policy_name:
            raise ValueError('Archived session-token policy identity mismatch.')
        expected = reconcile.feature_objects(app, saved, password, revision)
    elif policy_name == 'gateway-policy':
        expected = app.render(saved, legacy_skills_policy=legacy)
    else:
        release = strict_json(data['release.json'])
        expected = app.revision_objects(saved, release['password_secret'], legacy_skills_policy=legacy)
    if any(v['name'] == 'ansible-bootstrap' for v in volumes):
        # Resolve only known, full-digest-pinned predecessors from this archive (never the cluster).
        expected = app.reviewed_feature_baseline(saved, expected, deployment['spec']['template']['spec'],
            read_policy=lambda name: objects[('configmaps', name)]['data'])
    for obj in expected:
        if obj['kind'] == 'Namespace':
            continue
        key = next((key for key, value in objects.items() if value['kind'] == obj['kind'] and key[1] == obj['metadata']['name']), None)
        if key is None:
            raise ValueError('Backup misses a required configured resource.')
        wanted = copy.deepcopy(obj)
        actual = copy.deepcopy(objects[key])
        if obj['kind'] == 'Deployment':
            if enabled or native:
                check_auth_inputs(actual['spec']['template']['spec'], wanted['spec']['template']['spec'])
            wanted['spec'].pop('replicas', None)
            # Kubernetes JSON elides literal empty EnvVar values on capture.
            for group in ('containers', 'initContainers'):
                for container in actual['spec']['template']['spec'].get(group, []):
                    for entry in container.get('env', []):
                        if 'value' not in entry and 'valueFrom' not in entry:
                            entry['value'] = ''
        if not matches_managed_configuration(app, actual, wanted):
            raise ValueError('Backed-up objects do not reproduce the recorded configuration.')
    if enabled or native:
        # Canonical disabled state: installer.validate omits the false field.
        saved = app.validate(dict(saved, session_token_auth=False))
        expected = app.revision_objects(saved, 'gateway-basic', legacy_skills_policy=legacy)
        expected = app.reviewed_feature_baseline(saved, expected, deployment['spec']['template']['spec'],
            read_policy=lambda name: objects[('configmaps', name)]['data'])
        safe = expected[1]
        existing = objects.get(('configmaps', safe['metadata']['name']))
        if existing is not None and not matches_managed_configuration(app, existing, safe):
            raise ValueError('Conflicting token-free policy in archive; nothing deleted.')
    return saved, expected


def prepare_configuration(app, plan, objects):
    plan['reset_native'] = plan['config']['mode'] == 'username-password'
    plan['disable_token'] = plan['config'].get('session_token_auth', False)
    plan['config'], plan['expected'] = verify_config_objects(app, plan['config'], objects)
    plan['carrier_config'] = dict(plan['config'], image=objects[('deployments.apps', 'gateway')]['spec']['template']['spec']['containers'][0]['image'])


def recovery_deployment(app, target, objects, plan):
    if not (plan.get('disable_token') or plan.get('reset_native')):
        return copy.deepcopy(objects['deployments.apps', 'gateway'])
    from maintenance_backup import matches_managed_configuration

    # A previous identical, immutable token-off policy may already have been restored.
    policy = plan['expected'][1]
    name = policy['metadata']['name']
    if ('configmaps', name) in objects:
        actual = target.get('configmap', name)
    else:
        actual = target.create(policy)
    if not matches_managed_configuration(app, actual, policy):
        raise ValueError('Token-free policy verification failed; gateway remains stopped.')
    return copy.deepcopy(next(o for o in plan['expected'] if o['kind'] == 'Deployment'))


def execute_clean(velero, c, backup, plan, objects, before, namespace, config_path):
    """Destructive phase. No rollback to populated home data and no automatic retry."""
    import maintenance_backup as b
    app = velero.app
    target = b.Client(app, c, c['namespace'])
    native = plan.get('reset_native', False)
    if native:
        credentials.restore_preflight(c, plan['config'])
    operation = 'hermes-restore-'+uuid.uuid4().hex[:20]
    resumed = None
    lock_name = 'hermes-clean-restore-lock'
    lock = target.create({'apiVersion': 'v1', 'kind': 'ConfigMap', 'immutable': True,
                         'metadata': {'name': lock_name, 'namespace': c['namespace'], 'labels': {OWNER: c['installation_id']}},
                         'data': {'operation': operation, 'backup': backup['metadata']['name']}})
    print('Restore operation: '+operation+'; recovery lock: '+lock_name, flush=True)
    try:
        def guard():
            ns = target.get('namespace', c['namespace'])
            if ns['metadata']['uid'] != namespace['metadata']['uid'] or ns['metadata'].get('labels', {}).get(OWNER) != c['installation_id']:
                raise ValueError('Namespace identity changed; refusing further changes.')
            current_lock = get_metadata(target, 'configmaps', lock_name)
            if not current_lock or current_lock['uid'] != lock['metadata']['uid']:
                raise ValueError('Recovery lock changed; refusing further changes.')
            current = b.owned_backup(app, c, velero.get('backups.velero.io', backup['metadata']['name']))
            if (current['metadata']['uid'] != backup['metadata']['uid'] or current['spec'] != backup['spec']
                    or current['metadata'].get('annotations') != backup['metadata'].get('annotations')
                    or current.get('status', {}).get('phase') != 'Completed' or current.get('status', {}).get('errors', 0)):
                raise ValueError('Selected backup changed; refusing further changes.')
            if any(v.get('spec', {}).get('backupName') == backup['metadata']['name']
                   for v in velero.get('deletebackuprequests.velero.io')['items']):
                raise ValueError('Selected backup is being deleted; refusing further changes.')
        guard()
        now = metadata_inventory(target)
        now.pop(('configmaps', lock_name), None)
        if check_boundary(now, c['installation_id']) != before:
            raise ValueError('Installation changed after confirmation; no deletion performed.')
        no_active_operations(velero, c, backup)
        fresh_pvbs = velero.get('podvolumebackups.velero.io', selector='velero.io/backup-name='+backup['metadata']['name'])['items']
        if validate_inventory(c, backup, objects, fresh_pvbs, ownership=before)['snapshots'] != plan['snapshots']:
            raise ValueError('Snapshot identity changed during confirmation; no deletion performed.')
        # Foreground deletion of the controller stops and collects its Pods/RSs.
        # Never scale a restored controller: it would kill the FSB carrier Pod.
        if native:
            credentials.restore_preflight(c, plan['config'])
        remove_exact(target, 'deployments.apps', before[('deployments.apps', 'gateway')])
        # Delete Service before generated endpoints, otherwise its controllers
        # recreate them while the deletion loop is waiting for absence.
        priority = {'replicasets.apps': 0, 'pods': 1, 'services': 2,
                    'endpoints': 3, 'endpointslices.discovery.k8s.io': 3,
                    'persistentvolumeclaims': 4}
        for key, meta in sorted(before.items(), key=lambda item: (priority.get(item[0][0], 2), item[0])):
            if key == ('deployments.apps', 'gateway'):
                continue
            guard()
            current = get_metadata(target, *key)
            if current is None:
                if key[0] not in {'pods', 'replicasets.apps', 'endpoints', 'endpointslices.discovery.k8s.io'}:
                    raise ValueError('Approved object disappeared concurrently; stop and inspect.')
                continue
            if current['uid'] != meta['uid']:
                raise ValueError('Approved object was replaced concurrently; refusing deletion.')
            # Status and GC legitimately change revisions; spec-bearing resources
            # require the original revision, generated dependents only their UID.
            if key[0] not in {'pods', 'replicasets.apps', 'endpoints', 'endpointslices.discovery.k8s.io', 'persistentvolumeclaims'} and current['resourceVersion'] != meta['resourceVersion']:
                raise ValueError('Approved object revision changed: '+key[0]+'/'+key[1]+'; refusing deletion.')
            if key[0] == 'persistentvolumeclaims':
                if target.get('pods')['items']:
                    raise ValueError('Pod appeared before claim deletion; no storage deletion allowed.')
                if key[1] in plan.get('old_pvs', {}):
                    claim = target.get('persistentvolumeclaims', key[1])
                    old_claim = plan['old_claims'][key[1]]
                    if claim_contract(claim) != claim_contract(old_claim):
                        raise ValueError('PVC specification or metadata changed after review.')
                    current = claim['metadata']
                    old_pv = plan['old_pvs'][key[1]]
                    pv = target.get('persistentvolumes', old_pv['metadata']['name'])
                    validate_claim_binding(c, claim, pv)
                    if pv['metadata']['uid'] != old_pv['metadata']['uid'] or pv['spec'] != old_pv['spec']:
                        raise ValueError('PV changed after review; no claim deletion allowed.')
            remove_exact(target, key[0], current)
        for old_pv in plan.get('old_pvs', {}).values():
            deadline = time.monotonic()+300
            while target.get('persistentvolumes', old_pv['metadata']['name'], optional=True) is not None:
                if time.monotonic() >= deadline:
                    raise ValueError('Old PV reclamation still pending; no fresh restore started.')
                time.sleep(2)
        guard()
        # All owned names must actually be absent; no overlay restore.
        for key in objects:
            if key[0] != 'namespaces' and get_metadata(target, *key) is not None:
                raise ValueError('Restore destination is not empty; no overlay permitted.')
        selected = restore_objects(objects, plan)
        policy_name = operation+'-policy'
        policy = restore_policy(plan['config'], velero.c['namespace'], policy_name, selected)
        policy_live = velero.create(policy)
        if policy_live.get('data') != policy['data'] or policy_live.get('immutable') is not True:
            raise ValueError('Restore selection policy readback changed; no Restore submitted.')
        modifier_name = operation+'-modifiers'
        velero.create(restore_modifiers(plan['config'], velero.c['namespace'], modifier_name))
        request = data_restore(plan.get('carrier_config', plan['config']), velero.c['namespace'], operation,
                               backup['metadata']['name'], modifier_name, policy_name)
        # No Secret allowlist would otherwise leave this resource kind unconstrained.
        if native and not any(kind == 'secrets' for kind, _ in selected):
            request['spec']['includedResources'] = [kind for kind in DATA_RESOURCES if kind != 'secrets']
        restored = velero.create(request)
        completed = velero.wait('restores.velero.io', operation)
        if (completed['metadata']['uid'] != restored['metadata']['uid']
                or completed.get('status', {}).get('progress', {}).get('itemsRestored') != completed.get('status', {}).get('progress', {}).get('totalItems')
                or not completed.get('status', {}).get('progress', {}).get('totalItems')):
            raise ValueError('Restore resource completion is not exact; application remains gated.')
        verify_restore_warnings(velero, backup, completed, objects)
        guard()
        observed = metadata_inventory(target)
        observed.pop(('configmaps', lock_name), None)
        observed = check_boundary(observed, c['installation_id'], require_gateway=False)
        verify_restored_resources(selected, observed, operation, c['installation_id'], before)
        pods = {p['metadata']['name']: p for p in target.get('pods')['items']}
        if set(pods) != {key[0] for key in plan['snapshots']}:
            raise ValueError('Unexpected restored Pod inventory; application stays stopped.')
        for pod in pods.values():
            init = pod['spec'].get('initContainers', [])
            names = [v['name'] for v in init]
            if ('restore-wait' not in names or GATE not in names or names.index(GATE) != names.index('restore-wait')+1
                    or pod['metadata'].get('ownerReferences')
                    or pod['metadata'].get('labels', {}).get('velero.io/restore-name') != operation):
                raise ValueError('Restore carrier isolation was not verified.')
        pvrs = velero.get('podvolumerestores.velero.io', selector='velero.io/restore-name='+operation)['items']
        verify_restored_volumes(plan, restored['metadata']['uid'], pods, pvrs, c['namespace'])
        for v in plan['volumes']:
            pvc = target.get('persistentvolumeclaims', v['claim'])
            meta = pvc['metadata']
            if (meta['uid'] == v['claim_uid'] or meta['uid'] == before.get(('persistentvolumeclaims', v['claim']), {}).get('uid')
                    or meta.get('labels', {}).get('velero.io/restore-name') != operation
                    or pvc.get('status', {}).get('phase') != 'Bound'):
                raise ValueError('Fresh restored claim identity/binding not verified.')
        for pod in pods.values():
            deadline = time.monotonic()+300
            while True:
                live = target.get('pod', pod['metadata']['name'])
                if live['metadata']['uid'] != pod['metadata']['uid']:
                    raise ValueError('Restore carrier changed before extraction.')
                if any(s.get('name') == GATE and 'running' in s.get('state', {}) for s in live.get('status', {}).get('initContainerStatuses', [])):
                    break
                if time.monotonic() >= deadline:
                    raise ValueError('Restore gate did not start; no extraction or application resume.')
                time.sleep(2)
            b.run_payload(target, pod, GATE, 'restore', plan['payload'])
            print('Captured snapshot contents verified: archive SHA256='+plan['payload']['archive_sha256']+'; tree SHA256='+plan['payload']['tree_sha256']+'; entries='+str(plan['payload']['entries'])+'. Captured file bytes, links and portable metadata verified.', flush=True)
            if capture_notice(plan['payload']):
                print('\n'+capture_notice(plan['payload'])+'\n', flush=True)
            remove_exact(target, 'pods', pod['metadata'])
        guard()
        if target.get('pods')['items']:
            raise ValueError('Unexpected Pods remain; gateway will not start.')
        # Never submit the archived token-enabled template, even at zero replicas.
        # ReplicaSets/endpoints are Kubernetes-generated, not application config.
        if native:
            password, stamp = credentials.create_recovery_secret(app, plan['config'])
        deployment = recovery_deployment(app, target, objects, plan)
        deployment.pop('status', None)
        for field in ('uid', 'resourceVersion', 'creationTimestamp', 'managedFields', 'generation', 'ownerReferences', 'finalizers'):
            deployment['metadata'].pop(field, None)
        deployment['spec']['replicas'] = 0
        stopped = target.create(deployment)
        saved = dict(plan['config'])
        config_path_ready(app, config_path, c)
        app.save_image_selection(config_path, c, saved)
        # Reconcile the namespace fingerprint without replacing namespace identity.
        expected_ns = next(o for o in plan['expected'] if o['kind'] == 'Namespace')
        ns = target.get('namespace', c['namespace'])
        operations = [{'op': 'test', 'path': '/metadata/uid', 'value': namespace['metadata']['uid']},
                      {'op': 'test', 'path': '/metadata/resourceVersion', 'value': ns['metadata']['resourceVersion']},
                      {'op': 'add', 'path': '/metadata/annotations/hermes-setup-config',
                       'value': expected_ns['metadata']['annotations']['hermes-setup-config']}]
        target.call('patch', 'namespace', c['namespace'], '--type=json', '-p', json.dumps(operations))
        guard()
        if native or plan.get('disable_token'):
            # Check actual mounted auth policy, namespace and gateway before first start.
            check_auth_inputs(stopped['spec']['template']['spec'], deployment['spec']['template']['spec'])
            if (stopped['spec']['replicas'] != 0 or app.load(config_path) != saved
                    or b.capture_configuration(app, saved) != saved):
                raise ValueError('Token-free configuration not verified; refusing gateway startup.')
            guard()
        if native:
            credentials.verify_recovery_secret(app, saved, stamp)
        resumed = copy.deepcopy(stopped)
        resumed['spec']['replicas'] = plan['replicas']
        # Set before transmission: a lost response may follow API acceptance.
        resumed = b.scale(target, stopped, plan['replicas'])
        if plan['replicas']:
            target.call('rollout', 'status', 'deployment/gateway', '--timeout=300s')
            wait_https(app, saved)
            app.verify_release(saved, plan['expected'])
        elif b.capture_configuration(app, saved) != saved:
            raise ValueError('Stopped gateway configuration does not match the backup.')
        else:
            print('Original replicas=0: preserved stopped state; readiness/application health intentionally not tested.', flush=True)
        if app.load(config_path) != saved:
            raise ValueError('Saved restored configuration readback failed.')
        if native:
            if plan['replicas']:
                try:
                    credentials.verify_authentication(app, saved, password)
                except (Exception, KeyboardInterrupt):
                    raise ValueError('Restored native login verification failed; password withheld.') from None
            credentials.verify_recovery_secret(app, saved, stamp)
            credentials.restore_preflight(c, saved)
        guard()
        remove_exact(target, 'configmaps', get_metadata(target, 'configmaps', lock_name))
    except BaseException:
        if resumed is not None:
            try:
                current = target.get('deployment', 'gateway')
                if current['metadata']['uid'] == resumed['metadata']['uid'] and current['spec'] == resumed['spec']:
                    b.scale(target, current, 0)
                else:
                    print('Gateway changed concurrently; automatic stop refused. Inspect immediately.', flush=True)
            except BaseException:  # noqa: BLE001 -- report failed emergency stop, preserve original failure
                print('Gateway stop could not be verified; inspect immediately.', flush=True)
        print('Restore incomplete: '+operation+'. Recovery lock retained. Do not retry, resume writers or delete staging resources while Velero volume operations may be active. Inspect this exact Restore and PodVolumeRestores in '+velero.c['namespace']+'. No rollback or backup substitution was attempted.', flush=True)
        raise

    # The lock has been released. A broken terminal must not trigger an emergency stop.
    if native:
        try:
            credentials.restore_preflight(c, saved)
            print('Native username: ' + saved['username'] + '\nNew password (save now): ' + password, flush=True)
        except (Exception, KeyboardInterrupt):
            raise ValueError('Recovery completed but password delivery failed. Check gateway status; '
                             'reset native credentials through supported maintenance. Do not retry restore.') from None
    print('Clean restore completed: fresh home PVC, required FSB snapshot and saved configuration verified; original replicas='+str(plan['replicas'])+'. Browser login and application-data acceptance remain manual.', flush=True)
    return 0


def clean_restore(velero, c, backup, pvbs, config_path):
    import maintenance_backup as b
    app = velero.app
    target = b.Client(app, c, c['namespace'])
    try:
        if backup.get('metadata', {}).get('annotations', {}).get(b.PREFIX+'format') != b.payload.FORMAT:
            raise ValueError('Only fresh single-home full archives are supported; nothing deleted.')
        config_path_ready(app, config_path, c)
        no_active_operations(velero, c, backup)
        namespace = target.get('namespace', c['namespace'])
        if namespace['metadata'].get('labels', {}).get(OWNER) != c['installation_id']:
            raise ValueError('Namespace ownership mismatch.')
        server = velero.get('deployment', 'velero')
        image = next(v['image'] for v in server['spec']['template']['spec']['containers'] if v['name'] == 'velero')
        if not re.search(r':v1\.19\.\d+(?:@sha256:[a-f0-9]{64})?$', image):
            raise ValueError('Clean restore requires Velero v1.19.x.')
        agent = velero.get('daemonset', 'node-agent')['status']
        if not agent.get('desiredNumberScheduled') or agent.get('numberReady') != agent['desiredNumberScheduled']:
            raise ValueError('Node-agent is not ready.')
        repositories = [v for v in velero.get('backuprepositories.velero.io')['items']
                        if v.get('spec', {}).get('volumeNamespace') == c['namespace']
                        and v.get('spec', {}).get('backupStorageLocation') == backup['spec']['storageLocation']
                        and v.get('spec', {}).get('repositoryType') == 'kopia']
        if len(repositories) != 1 or repositories[0].get('status', {}).get('phase') != 'Ready':
            raise ValueError('Selected FSB repository is missing, ambiguous or not Ready.')
        storage = target.get('storageclass', c['storage_class'])
        if storage.get('provisioner') != 'rancher.io/local-path' or storage.get('reclaimPolicy') != 'Delete':
            raise ValueError('Clean replacement requires the validated local-path/Delete storage backend.')
        before = check_boundary(metadata_inventory(target), c['installation_id'])
        if ('configmaps', 'hermes-clean-restore-lock') in before:
            raise ValueError('Previous clean restore requires operator recovery; lock already exists.')
        objects = read_archive(download_archive(velero, backup), c)
        plan = validate_inventory(c, backup, objects, pvbs, ownership=before)
        prepare_configuration(app, plan, objects)
        plan['old_pvs'] = {}
        plan['old_claims'] = {}
        for resource, name in before:
            if resource == 'persistentvolumeclaims':
                claim = target.get(resource, name)
                pv = target.get('persistentvolumes', claim['spec']['volumeName'])
                validate_claim_binding(c, claim, pv)
                if claim['metadata']['uid'] != before[(resource, name)]['uid']:
                    raise ValueError('Claim changed during storage preflight.')
                plan['old_pvs'][name] = pv
                plan['old_claims'][name] = claim
        print('Clean replacement in '+c['context']+'/'+c['namespace']+'. ALL post-backup conversations, provider settings, skills, workspace files and SSH identities will be lost/reverted.', flush=True)
        if plan['reset_native']:
            credentials.restore_preflight(c, plan['config'])
            print('Native login: '+plan['config']['username']+' at '+plan['config']['public_url']+
                  '. Replace password and signing key. New password shown once after verification. '
                  'Use a private, unrecorded terminal.', flush=True)
        if plan['disable_token']:
            print('NOTICE: Session-token authentication will be disabled before gateway startup. '
                  'Previous tokens will not be restored. Verify primary login before enabling a fresh token.', flush=True)
        for key in sorted(before):
            print('  delete '+key[0]+'/'+key[1]+(' (absent from backup)' if key not in objects else ' (replace from backup)'), flush=True)
        print('Restore onto a newly provisioned home PVC; namespace identity/shared infrastructure retained. ReplicaSets/endpoints are regenerated. Original replicas='+str(plan['replicas'])+'.', flush=True)
        if capture_notice(plan['payload']):
            print('\n'+capture_notice(plan['payload'])+'\n', flush=True)
        b.confirm(app, 'Confirm irreversible clean replacement, including saved installer configuration.', c['context']+'/'+c['namespace'])
        config_path_ready(app, config_path, c)
        return execute_clean(velero, c, backup, plan, objects, before, namespace, config_path)
    except (ValueError, KeyError, TypeError, StopIteration) as error:
        if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError):
            raise app.InputError(str(error)) from None
        raise app.InputError('Restore validation failed; sensitive details suppressed. Inspect backup compatibility before retrying.') from None
