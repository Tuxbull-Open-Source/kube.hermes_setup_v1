"""Synthetic PVC and Kubernetes API only."""
import hashlib
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_persona_transport as fixtures
from test_ms1 import app
import persona_snapshot as ps
import persona_journal as journal


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Recovery(unittest.TestCase):
    kube = fixtures.Transport.kube

    def setUp(self):
        fixtures.Transport.setUp(self)
        self.dep['spec']['replicas'] = 0
        self.dep['metadata']['generation'] = 6
        self.dep['status'] = {'observedGeneration': 6}
        self.home = self.root / 'fake-pvc'
        self.home.mkdir()
        self.soul = self.home / 'SOUL.md'
        self.soul.write_bytes(b'new')
        self.extra_file = self.home / 'memories/USER.md'
        self.extra_file.parent.mkdir()
        self.extra_file.write_bytes(b'added')
        self.doc = ps.new_snapshot('test', components=[ps.file_record('SOUL.md', b'PRIVATE')])
        self.saved = ps.write_snapshot(self.doc, root=self.root, pre_import=True)
        self.journal = dict(operation_id='b' * 32, installation_id=self.c['installation_id'],
                            namespace='test', context=self.c['context'], phase='apply-pending-verification',
                            replicas=1, target=list(self.target), snapshot_path=str(self.saved),
                            snapshot_sha256=digest(ps.encode_snapshot(self.doc)), activation=False,
                            metadata=False, changes={'SOUL.md': dict(old=digest(b'PRIVATE'), new=digest(b'new')),
                                                     'memories/USER.md': dict(old=None, new=digest(b'added'))})
        (self.home / '.hermes-setup-id').write_text(self.c['installation_id'])
        self.marker = self.home / '.persona-import.json'
        self.mark = dict(installation_id=self.c['installation_id'], operation_id='b' * 32,
                         before_sha256=self.journal['snapshot_sha256'], paths=list(self.journal['changes']))
        self.marker.write_text(json.dumps(self.mark))

    def offline(self):
        import persona_recover as recovery
        return recovery._restore(self.home, self.c['installation_id'], self.journal, self.doc)

    def test_exact_restore_retains_additions_and_marker(self):
        self.assertEqual(self.offline(), {'restored': ['SOUL.md'], 'retained': ['memories/USER.md']})
        self.assertEqual(self.soul.read_bytes(), b'PRIVATE')
        self.assertEqual(self.extra_file.read_bytes(), b'added')
        self.assertEqual(json.loads(self.marker.read_text()), self.mark)
        self.assertEqual(self.offline()['restored'], [])

    def test_refuse_before_first_write(self):
        def refused():
            with self.assertRaises((ValueError, OSError)):
                self.offline()
            self.assertEqual(self.soul.read_bytes(), b'new')
        self.extra_file.write_bytes(b'unknown')
        refused()
        self.extra_file.unlink()
        self.extra_file.symlink_to(self.soul)
        refused()
        self.extra_file.unlink()
        for bad in [dict(operation_id='a' * 32), dict(paths=['SOUL.md']), dict(before_sha256='0' * 64),
                    dict(previous_sha256={}), dict(installation_id='wrong')]:
            self.marker.write_text(json.dumps(dict(self.mark, **bad)))
            refused()
        self.marker.write_text(json.dumps(self.mark))
        self.journal['activation'] = True
        refused()

    def test_skill_repair_checks_but_never_restores_counters(self):
        skill = self.home / 'skills/example/SKILL.md'
        skill.parent.mkdir(parents=True)
        skill.write_bytes(b'updated')
        usage = self.home / 'skills/.usage.json'
        usage.write_bytes(b'{}')
        self.doc['skills'] = [dict(path='example', source='Custom', files=[ps.file_record('SKILL.md', b'old')],
                                   enabled=True, omissions=[])]
        self.journal.update(snapshot_sha256=digest(ps.encode_snapshot(self.doc)), metadata=True,
                            changes={'skills/example/SKILL.md': dict(old=digest(b'old'), new=digest(b'updated'))})
        paths = ['skills/example/SKILL.md', 'skills/.usage.json']
        self.mark.update(before_sha256=self.journal['snapshot_sha256'], paths=paths,
                         previous_sha256=dict(zip(paths, [digest(b'old'), None])),
                         intended_sha256=dict(zip(paths, [digest(b'updated'), digest(b'{}')])))
        self.marker.write_text(json.dumps(self.mark))
        usage.write_bytes(b'unknown')
        with self.assertRaises(ValueError):
            self.offline()
        self.assertEqual(skill.read_bytes(), b'updated')
        usage.write_bytes(b'{}')
        self.offline()
        self.assertEqual(skill.read_bytes(), b'old')
        self.assertEqual(usage.read_bytes(), b'{}')

    def interrupted(self):
        sidecar = self.saved.with_suffix('.json.test')
        ps._publish(sidecar, json.dumps(dict(result='Passed', sha256=self.journal['snapshot_sha256'])).encode(),
                    store=True)
        self.journal.update(journal.bind(app, self.saved, self.doc))
        ps._publish(journal.location(self.path), json.dumps(self.journal).encode(), store=True)

    def review(self, answer='test'):
        import persona_import
        with patch('builtins.input', return_value=answer):
            return persona_import.review(app, self.root, self.path, self.c, self.doc)

    def interrupted_skill(self, config=False):
        import persona_writer as writer
        self.marker.unlink()
        path = 'skills/example/SKILL.md'
        skill = self.home / path
        skill.parent.mkdir(parents=True)
        skill.write_bytes(b'old')
        self.doc['skills'] = [dict(path='example', source='Custom', files=[ps.file_record('SKILL.md', b'old')],
                                   enabled=True, omissions=[])]
        self.saved = ps.write_snapshot(self.doc, root=self.root, pre_import=True)
        self.journal.update(snapshot_sha256=digest(ps.encode_snapshot(self.doc)), metadata=True, activation=True,
                            changes={path: dict(old=digest(b'old'), new=digest(b'updated'))})
        request = dict(before=self.doc, operation_id=self.journal['operation_id'], activation={'example': True})
        plan = {path: (b'old', b'updated')}
        if config:
            plan['config.yaml'] = (None, b'skills: {}')

        def interrupt(finished=False):
            if finished:
                raise InterruptedError

        with writer.folder_fd(self.home) as root, self.assertRaises(InterruptedError):
            writer.commit(root, self.c['installation_id'], request, plan, interrupt)
        return skill

    def test_requested_activation_with_no_config_write_recovers_offline(self):
        skill = self.interrupted_skill()
        self.controller_recovery()
        self.assertEqual(skill.read_bytes(), b'old')
        self.assertTrue(self.marker.exists())

    def test_requested_activation_refuses_ambiguous_marker(self):
        skill = self.interrupted_skill()
        mark = json.loads(self.marker.read_text())
        for field in ('stage', 'previous_sha256', 'intended_sha256'):
            self.marker.write_text(json.dumps({k: v for k, v in mark.items() if k != field}))
            with self.assertRaises(ValueError):
                self.offline()
        for change in (dict(config_before_sha256=None), dict(config_after_sha256=digest(b'x')),
                       dict(paths=mark['paths'] + ['config.yaml']), dict(unknown_metadata=True),
                       dict(previous_sha256={**mark['previous_sha256'], 'config.yaml': None})):
            self.marker.write_text(json.dumps(dict(mark, **change)))
            with self.assertRaises(ValueError):
                self.offline()
        self.assertEqual(skill.read_bytes(), b'updated')

    def test_actual_config_write_requires_manual_reconciliation(self):
        skill = self.interrupted_skill(config=True)
        with self.assertRaises(ValueError):
            self.offline()
        self.assertEqual(skill.read_bytes(), b'updated')
        self.assertEqual((self.home / 'config.yaml').read_bytes(), b'skills: {}')

    def controller_recovery(self):
        import persona_recover as recovery
        self.interrupted()

        def fake_exec():
            args, _, _ = self.sent
            self.assertNotIn('PRIVATE', str(args))
            self.assertEqual(args[-6:-2], ('-I', '-S', '-B', '-c'))
            result = subprocess.run([sys.executable, *args[-6:]], cwd=self.home, env={},
                                    text=True, input=self.wire, capture_output=True, timeout=10)
            self.answer = result.stdout.strip()
        self.on_exec = fake_exec
        code = recovery._script().replace("'/opt/data'", repr(str(self.home))).replace('os.geteuid() == 10000', 'True')
        with patch.object(recovery, '_script', return_value=code):
            self.assertEqual(self.review(), 0)
        self.assertLess(len(' '.join(self.sent[0])), 1024)
        self.assertEqual(self.events, ['create', 'wait', 'exec', 'delete'])
        self.assertEqual(self.dep['spec']['replicas'], 0)
        self.assertEqual(journal.pending(app, self.path), self.journal)
        self.assertNotIn('PRIVATE', self.output.getvalue())
        self.capture.assert_not_called()

    def test_controller_recovery_with_standalone_helper(self):
        self.controller_recovery()
        self.assertEqual(self.soul.read_bytes(), b'PRIVATE')
        self.assertIn('memories/USER.md', self.output.getvalue())

    def test_cancel_or_changed_target_never_dispatches(self):
        self.interrupted()
        self.review('')
        self.assertFalse(self.events)
        self.dep['spec']['replicas'] = 1
        with self.assertRaises(app.InputError):
            self.review()
        self.dep['spec']['replicas'] = 0
        self.dep['metadata']['generation'] += 1
        with self.assertRaises(app.InputError):
            self.review()
        self.assertFalse(self.events)

    def test_late_restore_lock_blocks_dispatch(self):
        self.interrupted()
        self.on_wait = lambda: setattr(self, 'lock', 'held')
        with self.assertRaises(app.InputError):
            self.review()
        self.assertEqual(self.events, ['create', 'wait', 'delete'])

    def test_unknown_reply_never_restarts(self):
        self.interrupted()
        self.answer = 'PRIVATE'
        with self.assertRaises(app.InputError) as err:
            self.review()
        self.assertNotIn('PRIVATE', str(err.exception))
        self.assertEqual(self.events, ['create', 'wait', 'exec', 'delete'])
        self.assertEqual(journal.pending(app, self.path), self.journal)

    def test_interrupted_writer_marker_and_bytes(self):
        import persona_writer as writer
        self.marker.unlink()
        self.soul.write_bytes(b'PRIVATE')
        self.extra_file.unlink()
        request = dict(before=self.doc, operation_id=self.journal['operation_id'])
        plan = {'SOUL.md': (b'PRIVATE', b'new'), 'memories/USER.md': (None, b'added'),
                'PERSONA_HANDOVER.md': (None, b'note')}
        self.journal['metadata'] = True

        def interrupted(finished=False):
            if finished:
                raise InterruptedError

        with writer.folder_fd(self.home) as root, self.assertRaises(InterruptedError):
            writer.commit(root, self.c['installation_id'], request, plan, interrupted)
        self.assertEqual(self.soul.read_bytes(), b'new')
        self.assertIn('PERSONA_HANDOVER.md', self.offline()['retained'])
        self.assertEqual(self.soul.read_bytes(), b'PRIVATE')
        self.assertEqual((self.home / 'PERSONA_HANDOVER.md').read_bytes(), b'note')

    def test_unbound_reply_is_not_verification(self):
        self.interrupted()
        self.answer = json.dumps(dict(restored=[], retained=[]))
        with self.assertRaises(app.InputError):
            self.review()

    def test_rebound_claim_or_competing_pod_prevents_exec(self):
        self.interrupted()
        self.on_wait = lambda: self.claim['metadata'].update(uid='other')
        with self.assertRaises(app.InputError):
            self.review()
        self.claim['metadata']['uid'] = 'claim'
        self.on_wait = lambda: self.extra.append(self.gateway)
        with self.assertRaises(app.InputError):
            self.review()
        self.assertNotIn('exec', self.events)
        self.assertIsNone(self.helper)
