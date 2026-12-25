"""Disposable persona fixtures; no real target, configuration or backup access."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import persona_browser as browser
import persona_probe as probe
import persona_snapshot as ps


class App:
    class InputError(Exception):
        pass

    @staticmethod
    def kube(c, *args, **kwargs):
        if args[0] != 'get':
            raise AssertionError('unexpected write')
        raise App.InputError('private-diagnostic')


CONFIG = dict(namespace='test', installation_id='id', context='fixture')


class Protection(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = io.StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.before = ps.new_snapshot('test', components=[ps.file_record('SOUL.md', b'private')], skills=[
            dict(path='cat/sample', enabled=True, source='Custom', files=[ps.file_record('SKILL.md', b'hello'),
                 ps.file_record('scripts/task.py', b'raise SystemExit()')], omissions=[dict(path='a.pdf', reason='binary')])])
        self.incoming = ps.new_snapshot('source')

    def test_live_direction(self):
        browser.compare_snapshots(self.incoming, self.before, live=True, json_output=True)
        self.assertIn('First snapshot (source) -> Live agent (test)', json.loads(self.output.getvalue())['direction'])

    def protect(self, *answers):
        import persona_protection as pp
        with patch('builtins.input', side_effect=answers):
            return pp.protect(App, self.root, CONFIG, self.before, self.incoming)

    def test_setup_only_after_proceed(self):
        path = self.protect('n')
        self.assertEqual(path.parent, self.root / 'personas')
        self.assertTrue(path.name.endswith('-pre-import.json'))
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(ps.read_snapshot(path), self.before)
        self.assertNotEqual(path, self.protect('n'))
        self.assertEqual(self.result(path), 'Not performed')
        self.assertIn(ps.WARNING, self.output.getvalue())
        self.assertNotIn('private-diagnostic', self.output.getvalue())

    def result(self, path):
        record = path.with_suffix('.json.test')
        self.assertEqual(record.stat().st_mode & 0o777, 0o600)
        return json.loads(record.read_text())['result']

    def test_isolated_default_and_cleanup(self):
        path = self.protect('')
        self.assertEqual(self.result(path), 'Passed')
        self.assertIn('a.pdf (binary)', self.output.getvalue())
        self.assertEqual(len(list(path.parent.iterdir())), 2)
        self.assertIn('Velero unavailable', self.output.getvalue())

    def test_velero_age_and_eligibility(self):
        import maintenance_backup as backup
        import persona_protection as pp
        now = datetime(2026, 1, 2, tzinfo=timezone.utc)
        point = backup.backup_manifest(CONFIG, 'v', 'store', 'sample', 'online',
                                       [{'pod_uid': 'pod', 'volume': 'home'}], 1, {})
        point['metadata']['uid'] = 'one'
        point['status'] = dict(phase='Completed', expiration='2026-03-01T00:00:00Z')
        volume = dict(metadata={'labels': {'velero.io/backup-uid': 'one'}},
                      spec=dict(pod=dict(uid='pod'), volume='home'), status=dict(phase='Completed', snapshotID='id'))
        recent = dict(point, status=dict(point['status'], startTimestamp=now.isoformat()))
        failed = dict(recent, status=dict(recent['status'], phase='Failed'))
        foreign = dict(recent, metadata=dict(point['metadata'], labels={backup.OWNER: 'other'}))
        expired = dict(recent, status=dict(recent['status'], expiration=now.isoformat()))
        with patch.object(backup, 'discover') as discover:
            client = discover.return_value = (unittest.mock.Mock(), 'store')
            def advice():
                client[0].get.side_effect = [{'items': [failed, foreign, expired, point]}, {'items': [volume]}]
                return pp.velero_summary(App, CONFIG, now=now)

            self.assertIn('age unknown', advice())
            for delta in (-1, 0, 1):
                point['status']['startTimestamp'] = (now - timedelta(hours=24, seconds=delta)).isoformat()
                result = advice()
                self.assertEqual('older than 24 hours' in result, delta > 0)
                self.assertIn('online', result)
                self.assertIn('Completed', result)
            point['status']['phase'] = 'Failed'
            self.assertIn('no suitable', advice())

    def test_retry_explicit_continue_and_cancel(self):
        import persona_writer as writer
        original = writer.create
        attempts = []

        def fail_once(*args):
            original(*args)
            attempts.append(True)
            if len(attempts) == 1:
                raise OSError('private-diagnostic')

        with patch.object(writer, 'create', fail_once):
            self.assertEqual(self.result(self.protect('', 'r')), 'Passed')
        with patch.object(writer, 'create', side_effect=ValueError('private-diagnostic')):
            self.assertIsNone(self.protect('', ''))
            self.assertEqual(self.result(self.protect('', 'continue')), 'Failed')
        self.assertEqual(len(list((self.root / 'personas').iterdir())), 6)
        self.assertNotIn('private-diagnostic', self.output.getvalue())

    def test_changed_during_prompt_is_not_overridable(self):
        def change(prompt):
            next((self.root / 'personas').glob('*.json')).write_bytes(b'{}')
            return 'n'

        import persona_protection as pp
        with patch('builtins.input', change), self.assertRaises(App.InputError):
            pp.protect(App, self.root, CONFIG, self.before, self.incoming)

    def test_substitution_same_content_rejected(self):
        def substitute(prompt):
            path = next((self.root / 'personas').glob('*.json'))
            other = path.with_suffix('.other')
            other.write_bytes(path.read_bytes())
            other.replace(path)
            return 'n'

        import persona_protection as pp
        with patch('builtins.input', substitute), self.assertRaises(App.InputError):
            pp.protect(App, self.root, CONFIG, self.before, self.incoming)

    def test_full_disk_and_interrupted_reconstruction(self):
        with patch.object(ps.os, 'fsync', side_effect=OSError(28, 'private-diagnostic')), self.assertRaisesRegex(
                App.InputError, 'retry'):
            self.protect()
        self.assertFalse(list((self.root / 'personas').iterdir()))
        trees = []

        def interrupt(tree, doc):
            trees.append(tree)
            (tree / 'partial').write_text('private')
            raise KeyboardInterrupt

        with patch('persona_protection._reconstruct', interrupt):
            self.assertIsNone(self.protect(''))
        self.assertFalse(trees[0].exists())
        self.assertEqual(self.result(next((self.root / 'personas').glob('*.json'))), 'Failed')

    def test_readback_and_incomplete_hard_abort(self):
        with patch.object(ps, 'read_snapshot', return_value=self.incoming), self.assertRaisesRegex(App.InputError, 'retry'):
            self.protect('y')
        for reason in ('read_error', 'too_large'):
            self.before['skills'][0]['omissions'][0]['reason'] = reason
            with self.assertRaisesRegex(App.InputError, 'retry'):
                self.protect('y')

    def test_native_evidence_only(self):
        (self.root / '.hermes-setup-id').write_text('id')
        folder = self.root / 'skills'
        for name in ('a', 'b', 'c', 'd/x', 'e/x'):
            (folder / name).mkdir(parents=True)
            (folder / name / 'SKILL.md').write_text('body')
        ledger = folder / '.usage.json'
        data = b'{"a":{"locked":true},"b":{"locked":false},"c":{"locked":1},"x":{"locked":true}}'
        ledger.write_bytes(data)
        config = self.root / 'config.yaml'
        config.write_text('memory:\n  user_char_limit: 123\n  memory_char_limit: 456\n  token: private\n')
        doc = probe.acquire(self.root, 'id', 'test', [])
        self.assertEqual([s.get('locked') for s in doc['skills']], [True, False, None, None, None])
        self.assertEqual(ledger.read_bytes(), data)
        caps = doc['capabilities']
        self.assertEqual((caps['user_char_limit'], caps['memory_char_limit']), (123, 456))
        self.assertNotIn('private', str(doc))
        for invalid in (True, '123', 0, -1, 1.5, None):
            config.write_text(json.dumps({'memory': {'user_char_limit': invalid}}))
            self.assertNotIn('user_char_limit', probe.acquire(self.root, 'id', 'test', [])['capabilities'])
            caps['user_char_limit'] = invalid
            with self.assertRaises(ps.SnapshotError):
                ps.validate_snapshot(doc)
        del caps['user_char_limit']
        doc['skills'][0]['locked'] = 1
        with self.assertRaises(ps.SnapshotError):
            ps.validate_snapshot(doc)
