"""Online additional-item archives: strict classification, never restore app Pods."""
import copy
import json
import unittest

import maintenance_backup as b
import maintenance_backup_restore as r
import test_maintenance_backup_restore as restore_tests


def online_fixture(recorded=True):
    c, backup, objects, pvbs = restore_tests.PlanTests().fixture()
    ann = backup['metadata']['annotations']
    ann[b.PREFIX+'mode'] = 'online'
    evidence = json.loads(ann[b.PREFIX+'payload'])
    evidence.update(capture_mode='online', consistency='best-effort', omitted_entries=0, changed_entries=0)
    ann[b.PREFIX+'payload'] = json.dumps(evidence)
    backup['spec'] = {'labelSelector': {'matchLabels': {r.OWNER: 'id'}, 'matchExpressions': [
        {'key': 'pod-template-hash', 'operator': 'DoesNotExist'}]}}
    template = {'metadata': {'labels': {r.OWNER: 'id', 'app': 'gateway'}},
                'spec': {'containers': [{'name': 'gateway', 'image': 'pinned-image'}],
                         'volumes': [{'name': 'home', 'persistentVolumeClaim': {'claimName': 'home'}}]}}
    dep = objects[('deployments.apps', 'gateway')]
    dep['spec'].update(replicas=1, selector={'matchLabels': {r.OWNER: 'id', 'app': 'gateway'}}, template=template)
    pod = {'apiVersion': 'v1', 'kind': 'Pod', 'metadata': {
        'name': 'gateway-865b6c549c-g2lnk', 'namespace': 'test', 'uid': 'app-pod',
        'labels': {r.OWNER: 'id', 'app': 'gateway', 'pod-template-hash': '865b6c549c'},
        'ownerReferences': [{'apiVersion': 'apps/v1', 'kind': 'ReplicaSet',
                             'name': 'gateway-865b6c549c', 'uid': 'rs-uid', 'controller': True}]},
        'spec': copy.deepcopy(template['spec'])}
    objects[('pods', pod['metadata']['name'])] = pod
    if recorded:
        inventory = json.loads(ann[b.PREFIX+'inventory'])
        inventory.append({'resource': 'pods', 'name': pod['metadata']['name'], 'uid': 'app-pod'})
        ann[b.PREFIX+'inventory'] = json.dumps(inventory)
    return c, backup, objects, pvbs


class OnlineArchiveTests(unittest.TestCase):
    def test_listing_reports_capture_consistency_not_unknown_recovery_history(self):
        _c, backup, _objects, pvbs = restore_tests.PlanTests().fixture()
        backup['metadata'].update(name='cold')
        backup['metadata']['annotations'][b.PREFIX+'mode'] = 'offline'
        self.assertEqual(b.backup_row(backup, pvbs)[3], 'offline / writers stopped')
        backup['metadata']['annotations'][b.PREFIX+'mode'] = 'online'
        self.assertEqual(b.backup_row(backup, pvbs)[3], 'dirty/unverified')

    def test_legacy_additional_gateway_pod_is_classified_not_restored(self):
        for recorded in (False, True):
            c, backup, objects, pvbs = online_fixture(recorded)
            ownership = {('replicasets.apps', 'gateway-865b6c549c'): {
                'uid': 'rs-uid', 'namespace': 'test', 'labels': {r.OWNER: 'id'},
                'ownerReferences': [{'apiVersion': 'apps/v1', 'kind': 'Deployment',
                                     'name': 'gateway', 'uid': 'deployment', 'controller': True}]}}
            plan = r.validate_inventory(c, backup, objects, pvbs, ownership=ownership)
            self.assertEqual(plan['archival_pods'], ['gateway-865b6c549c-g2lnk'])
            self.assertEqual(set(plan['snapshots']), {('capture', 'payload')})
            selected = r.restore_objects(objects, plan)
            self.assertNotIn(('pods', 'gateway-865b6c549c-g2lnk'), selected)
            self.assertIn(('pods', 'capture'), selected)
            policy = r.restore_policy(c, 'velero', 'policy', selected)
            rules = json.loads(policy['data']['policy.json'])['namespacedFilterPolicies'][0]
            self.assertEqual(rules['namespaces'], ['test'])
            self.assertEqual(next(v for v in rules['resourceFilters'] if v['kinds'] == ['pods'])['names'], ['capture'])
            self.assertTrue(all(v['labelSelector'] == {'matchLabels': {r.OWNER: 'id'}} for v in rules['resourceFilters']))
            spec = r.data_restore(c, 'velero', 'restore', 'backup', 'modifier', 'policy')['spec']
            self.assertEqual(spec['resourcePolicy'], {'kind': 'ConfigMap', 'name': 'policy'})
            self.assertNotIn('deployments.apps', spec['includedResources'])

    def test_api_defaulted_pod_metadata_is_not_template_drift(self):
        c, backup, objects, pvbs = online_fixture()
        objects[('deployments.apps', 'gateway')]['spec']['template']['metadata']['creationTimestamp'] = None
        pod = objects[('pods', 'gateway-865b6c549c-g2lnk')]
        pod['metadata']['creationTimestamp'] = '2026-12-13T10:00:00Z'
        pod['spec']['nodeName'] = 'node'
        self.assertEqual(r.validate_inventory(c, backup, objects, pvbs)['archival_pods'], [pod['metadata']['name']])

    def test_legacy_extra_pod_requires_complete_owner_uid_chain(self):
        c, backup, objects, pvbs = online_fixture(False)
        with self.assertRaises(ValueError):
            r.validate_inventory(c, backup, objects, pvbs)

    def test_new_inventory_cannot_use_legacy_missing_uid_exception(self):
        c, backup, objects, pvbs = online_fixture(False)
        backup['metadata']['annotations'][b.PREFIX+'inventory-policy'] = 'online-additional-pods-v1'
        with self.assertRaises(ValueError):
            r.validate_inventory(c, backup, objects, pvbs)

    def test_unknown_or_changed_pods_and_uid_mismatches_fail_closed(self):
        for mutation in ('uid', 'owner', 'hash', 'image', 'container', 'volume', 'label', 'hook', 'offline', 'missing', 'extra'):
            c, backup, objects, pvbs = online_fixture(True)
            pod = objects[('pods', 'gateway-865b6c549c-g2lnk')]
            if mutation == 'uid': pod['metadata']['uid'] = 'replacement'
            if mutation == 'owner': pod['metadata']['ownerReferences'][0]['name'] = 'foreign-rs'
            if mutation == 'hash': pod['metadata']['labels'].pop('pod-template-hash')
            if mutation == 'image': pod['spec']['containers'][0]['image'] = 'other'
            if mutation == 'container': pod['spec']['containers'].append({'name': 'other'})
            if mutation == 'volume': pod['spec']['volumes'].append({'name': 'other', 'emptyDir': {}})
            if mutation == 'label': pod['metadata']['labels'][r.OWNER] = 'foreign'
            if mutation == 'hook': pod['metadata']['annotations'] = {'init.hook.restore.velero.io/container-image': 'evil'}
            if mutation == 'offline': backup['metadata']['annotations'][b.PREFIX+'mode'] = 'offline'
            if mutation == 'missing': objects.pop(('persistentvolumeclaims', 'home'))
            if mutation == 'extra': objects[('pods', 'unknown')] = copy.deepcopy(pod)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                r.validate_inventory(c, backup, objects, pvbs)
