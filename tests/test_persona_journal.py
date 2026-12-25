"""Exercise durable bindings and interruption without a live installation."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from test_ms1 import CONFIG, app
import persona_journal as pj
import persona_snapshot as ps


class Journal(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root/'instance.json'
        self.before = ps.new_snapshot('test', components=[ps.file_record('SOUL.md', b'old persona')])
        self.dest = ps.write_snapshot(self.before, root=self.root, pre_import=True)
        digest = hashlib.sha256(ps.encode_snapshot(self.before)).hexdigest()
        ps._publish(self.dest.with_suffix('.json.test'), json.dumps({'result': 'Passed', 'sha256': digest}).encode(), store=True)
        self.request = dict(before=self.before, incoming=ps.new_snapshot('source', components=[ps.file_record('SOUL.md', b'replacement')]),
                            components=['SOUL.md'], skills=[], activation={})
        pj.prepare(app, self.request, self.dest)

    def operation(self):
        return pj.operation(app, self.config, CONFIG, (['namespace'], ['deployment'], 'pvc'), self.request)

    def test_manager_cannot_delete_active_bound_snapshot_even_from_other_config(self):
        from unittest.mock import patch
        import persona_manager as manager
        row, = ps.list_snapshots(root=self.root, home=self.root)
        with self.operation(), patch('builtins.input', return_value=manager.label(row)):
            with self.assertRaises(ps.SnapshotError):
                manager.delete(row)
        self.assertEqual(ps.read_snapshot(self.dest), self.before)
        self.assertFalse(self.dest.with_suffix('.json.active').exists())

    def test_removed_only_on_success(self):
        with self.operation():
            record = pj.pending(app, self.config)
            self.assertEqual(record['operation_id'], self.request['operation_id'])
            self.assertNotIn('old persona', str(record))
        self.assertIsNone(pj.pending(app, self.config))

    def test_unacknowledged_write_blocks_another(self):
        with self.assertRaises(KeyboardInterrupt), self.operation():
            raise KeyboardInterrupt()
        self.assertEqual(pj.pending(app, self.config)['test'], 'Passed')
        with self.assertRaises(FileExistsError), self.operation():
            self.fail('unexpected second operation')

    def test_same_bytes_different_inode(self):
        replacement = self.root/'moved'
        self.dest.rename(replacement)
        self.dest.write_bytes(replacement.read_bytes())
        self.dest.chmod(0o600)
        with self.assertRaises(app.InputError), self.operation():
            self.fail('snapshot replaced')
