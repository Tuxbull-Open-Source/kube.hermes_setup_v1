"""Exercise the full local import chain, substituting only the cluster and HTTPS."""
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_persona_transport as cluster
import persona_import as pi
import persona_snapshot as ps
import persona_writer


class Roundtrip(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = cluster.Transport()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.home = fixture.root/'synthetic-home'
        self.home.mkdir()
        (self.home/'.hermes-setup-id').write_text(fixture.c['installation_id'])
        self.soul = self.home/'SOUL.md'
        self.soul.write_bytes(b'previous')
        self.before = ps.new_snapshot('test', components=[ps.file_record('SOUL.md', b'previous')])
        self.incoming = ps.new_snapshot('source', components=[ps.file_record('SOUL.md', b'new\r\n')])
        fixture.capture.return_value = self.before
        fixture.on_exec = self.execute

    def execute(self):
        _, data, _ = self.fixture.sent
        persona_writer.apply(self.home, self.fixture.c['installation_id'], json.loads(data))

    def run_flow(self, confirm):
        fixture = self.fixture
        view = SimpleNamespace(target=fixture.target, staged=False, states={}, entries={})
        with patch.object(pi, 'inventory', return_value=view), patch.object(pi, 'capture', return_value=self.before), \
             patch.object(pi, 'identity', return_value=fixture.target), \
             patch('persona_protection.velero_summary', return_value='Velero unavailable'), \
             patch('sys.stdin', io.StringIO('m\n1\ny\np\n\n' + confirm + '\n')):
            pi.review(cluster.app, fixture.root, fixture.path, fixture.c, self.incoming)
        snapshots = list((fixture.root/'personas').glob('*-pre-import.json'))
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(ps.read_snapshot(snapshots[0]), self.before)
        self.assertEqual(json.loads(snapshots[0].with_suffix('.json.test').read_text())['result'], 'Passed')
        self.assertNotIn('new\r\n', fixture.output.getvalue())

    def test_selected_file_replaced_after_rehearsal(self):
        self.run_flow('test')
        self.assertEqual(self.soul.read_bytes(), b'new\r\n')
        self.assertEqual(self.fixture.events, [0, 'create', 'wait', 'exec', 'delete', 1, 'rollout', 'HTTPS'])

    def test_cancel_keeps_verified_snapshot_without_stopping(self):
        self.run_flow('')
        self.assertEqual(self.soul.read_bytes(), b'previous')
        self.assertEqual(self.fixture.events, [])

    def test_verified_prewrite_refusal_does_not_strand_journal(self):
        self.fixture.answer = 'NOT_STARTED'
        self.fixture.on_exec = lambda: None
        with self.assertRaisesRegex(cluster.app.InputError, 'no persona files changed'):
            self.run_flow('test')
        self.assertEqual(self.soul.read_bytes(), b'previous')
        self.assertEqual(self.fixture.events[-1], 'HTTPS')
        self.assertFalse((self.fixture.root/'instance.persona-operation.json').exists())

    def test_lost_reply_retains_private_recovery_evidence(self):
        self.fixture.answer = ''
        with self.assertRaises(cluster.app.InputError):
            self.run_flow('test')
        self.assertEqual(self.soul.read_bytes(), b'new\r\n')
        self.assertEqual(self.fixture.dep['spec']['replicas'], 0)
        record = self.fixture.root/'instance.persona-operation.json'
        self.assertTrue(record.is_file())
        self.assertEqual(record.stat().st_mode & 0o777, 0o600)
        data = json.loads(record.read_text())
        self.assertEqual(data['test'], 'Passed')
        self.assertNotIn('previous', record.read_text())
        self.assertEqual(data['changes']['SOUL.md']['old'], self.before['components'][0]['sha256'])
        self.assertEqual(data['changes']['SOUL.md']['new'], self.incoming['components'][0]['sha256'])
        with patch.object(pi, 'inventory') as inventory, self.assertRaises(cluster.app.InputError):
            pi.review(cluster.app, self.fixture.root, self.fixture.path, self.fixture.c, self.incoming)
        inventory.assert_not_called()
