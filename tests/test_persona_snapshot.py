"""Synthetic offline persona documents and disposable local stores only."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import persona_snapshot as ps


STAMP = '2026-03-04T05:06:07Z'
BODY = 'private-token-ä\r\n\x1b[2Jno newline'


def fixture():
    return ps.new_snapshot('demo', exported_at=STAMP, note='private note',
                           components=[ps.file_record('SOUL.md', BODY.encode())],
                           skills=[{'path': 'a/b/demo', 'source': 'Custom', 'enabled': False,
                                    'files': [ps.file_record('SKILL.md', b'hello'),
                                              ps.file_record('scripts/run', BODY.encode(), STAMP)],
                                    'omissions': [], 'stats': {'use_count': 4, 'last_used': STAMP}}])


class Format(unittest.TestCase):
    def test_round_trip(self):
        data = ps.encode_snapshot(fixture())
        self.assertIn(b'\n  "', data)
        self.assertIn('ä'.encode(), data)
        doc = ps.decode_snapshot(data)
        self.assertEqual(doc, fixture())
        self.assertEqual(doc['skills'][0]['files'][1]['text'], BODY)
        summary = ps.summary(doc)
        self.assertEqual(summary['sources'], {'Custom': 1})
        self.assertEqual(summary['scripts'], 1)
        self.assertEqual(summary['missing_components'], ['memories/USER.md', 'memories/MEMORY.md'])
        self.assertNotIn('private', json.dumps(summary))

    def test_comparison_digest_is_bound_to_complete_source_package(self):
        doc = fixture()
        skill = doc['skills'][0]
        for source in ('Stock', 'TBO'):
            skill['source'] = source
            skill['baseline_sha256'] = ps.package_digest(skill)
            skill['files'].reverse()
            self.assertEqual(ps.decode_snapshot(ps.encode_snapshot(doc)), doc)
            for change in (dict(path='other'), dict(source='Custom'), dict(files=skill['files'][:1]),
                           dict(baseline_sha256='0' * 64), dict(omissions=[dict(path='x', reason='binary')])):
                with patch.dict(skill, change), self.assertRaises(ps.SnapshotError):
                    ps.encode_snapshot(doc)

    def test_strict_envelope(self):
        data = ps.encode_snapshot(fixture())
        for bad in (b'{"schema":1,' + data[1:], b'[]', b'\xff', b'{', b'[' * 5000,
                    data.replace(b'"schema": 1', b'"schema": true'),
                    data.replace(b'"schema": 1', b'"schema": 2'),
                    data.replace(b'"skills"', b'"other"'), data.replace(b'hello', b'hullo'),
                    data.replace(b'2026-', b'202x-'), data.replace(b'"demo"', b'"../demo"')):
            with self.assertRaises(ps.SnapshotError) as error:
                ps.decode_snapshot(bad)
            self.assertNotIn('private', str(error.exception))
        for key in ('MAX_BYTES', 'MAX_FILES', 'MAX_DEPTH', 'MAX_FILE_BYTES'):
            with patch.object(ps, key, 1), self.assertRaises(ps.SnapshotError):
                ps.decode_snapshot(data)

    def test_package_boundaries(self):
        for path in ('', '/etc', 'a//b', './a', '..', 'a/../b', 'C:/x', 'a\\b', 'a\n',
                     'a' * 256, 'SKILL.md', 'SKILL.md/sub', 'nested/SKILL.md', '.git/config',
                     'venv/code', 'key.pem', '.env', 'credentials.json', 'id_rsa', 'projects/p'):
            doc = fixture()
            doc['skills'][0]['files'][1]['path'] = path
            with self.subTest(path=path), self.assertRaises(ps.SnapshotError):
                ps.validate_snapshot(doc)
        for key in ('skills', 'components'):
            doc = fixture()
            doc[key] *= 2
            with self.assertRaises(ps.SnapshotError):
                ps.validate_snapshot(doc)
            doc[key][0]['path'] = 'config.yaml' if key == 'components' else '../demo'
            with self.assertRaises(ps.SnapshotError):
                ps.validate_snapshot(doc)
        with self.assertRaises(ps.SnapshotError):
            ps.file_record('bad', b'\xff')

    def test_readiness(self):
        doc = fixture()
        skill = doc['skills'][0]
        skill['omissions'] = [{'path': '.cache', 'reason': 'cache'}]
        self.assertEqual(ps.package_status(skill), 'complete')
        skill['omissions'].append({'path': 'guide.pdf', 'reason': 'binary'})
        self.assertEqual(ps.summary(doc)['limited'], 1)
        self.assertEqual(ps.summary(doc)['blocked'], 0)
        skill['files'].pop(0)
        self.assertEqual(ps.summary(doc)['blocked'], 1)
        skill['omissions'].append({'path': 'lost', 'reason': 'read_error'})
        self.assertTrue(ps.summary(doc)['read_errors'])
        skill['omissions'][0]['path'] = '../escape'
        with self.assertRaises(ps.SnapshotError):
            ps.validate_snapshot(doc)

    def test_metadata_is_allowlisted(self):
        doc = fixture()
        doc['capabilities'] = {'hermes_version': '0.1', 'installer_version': '0.8',
                               'os': 'Linux', 'arch': 'amd64', 'toolsets': None, 'addons': ['Ansible'],
                               'mcp': [{'name': 'demo', 'transport': 'stdio', 'enabled': True, 'tools': []}]}
        self.assertEqual(ps.summary(doc)['hermes_version'], '0.1')
        for obj, key, bad in [(doc['capabilities']['mcp'][0], 'url', 'private'),
                              (doc, 'note', 'x' * 2048), (doc['skills'][0], 'enabled', 1),
                              (doc['skills'][0], 'stats', {'use_count': -1}),
                              (doc['skills'][0], 'source', 'Unknown')]:
            with self.subTest(key=key), self.assertRaises(ps.SnapshotError), patch.dict(obj, {key: bad}):
                ps.encode_snapshot(doc)


    def test_large_escaped_text_and_summary_size(self):
        doc = fixture()
        doc['components'] = [ps.file_record('SOUL.md', b'\r\n' * 1000000)]
        data = ps.encode_snapshot(doc)
        self.assertEqual(ps.decode_snapshot(data), doc)
        self.assertEqual(ps.summary(doc, size=len(data))['size'], len(data))


class Storage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / 'user'
        self.setup = self.root / 'installer'

    def save(self, **kwargs):
        return ps.write_snapshot(fixture(), root=self.setup, home=self.home, **kwargs)

    def test_private_export(self):
        mask = os.umask(0)
        try:
            path = self.save()
        finally:
            os.umask(mask)
        self.assertEqual(path, self.setup / 'personas/persona-demo-20260304T050607Z.json')
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(ps.read_snapshot(path), fixture())
        with self.assertRaises(FileExistsError):
            self.save()
        self.assertFalse(self.home.exists())
        other = self.save(global_store=True)
        self.assertEqual(other, self.home / '.local/share/hermes-personas' / path.name)
        out = self.root / 'other.json'
        with self.assertRaises(ValueError):
            self.save(output=out, global_store=True)
        self.assertEqual(self.save(output=out), out)
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_no_follow_or_partial_output(self):
        link = self.root / 'link'
        link.symlink_to(self.root)
        file = self.root / 'file.json'
        alias = self.root / 'alias.json'
        alias.symlink_to(file)
        for path in (link / file.name, alias):
            with self.assertRaises(OSError):
                self.save(output=path)
        self.assertFalse(file.exists())
        for failure in (OSError, KeyboardInterrupt):
            with patch('os.fsync', side_effect=failure), self.assertRaises(failure):
                self.save(output=file)
            self.assertFalse(file.exists())
        self.save(output=file)
        for path in (link / file.name, alias):
            with self.assertRaises(OSError):
                ps.read_snapshot(path)
        with patch.object(ps, 'MAX_BYTES', 1), self.assertRaises(ps.SnapshotError):
            ps.read_snapshot(file)
        self.assertEqual(set(self.root.iterdir()), {file, alias, link})

    def test_inventory_and_selection(self):
        def inventory():
            return ps.list_snapshots(root=self.setup, home=self.home)

        self.assertEqual(inventory(), [])
        self.assertFalse(self.setup.exists() or self.home.exists())
        local = self.save()
        other = fixture()
        other['note'] = 'another setup'
        shared = ps.write_snapshot(other, root=self.root / 'elsewhere', home=self.home, global_store=True)
        self.save(output=self.root / 'ignored.json')
        self.save(output=local.parent / 'not-json.txt')
        (local.parent / 'link.json').symlink_to(local)
        sub = local.parent / 'nested'
        sub.mkdir()
        self.save(output=sub / 'nested.json')
        os.mkfifo(local.parent / 'pipe.json')
        rows = inventory()
        self.assertEqual([(x['store'], x['path'], x['note']) for x in rows],
                         [('Setup', local, 'private note'), ('Global', shared, 'another setup')])
        entry = rows[0]
        self.assertEqual(entry['size'], local.stat().st_size)
        self.assertEqual(ps.read_snapshot(local, expected=entry['identity']), fixture())
        local.unlink()
        self.save()
        with self.assertRaises(ps.SnapshotError):
            ps.read_snapshot(local, expected=entry['identity'])
        local.write_bytes(b'private-invalid')
        self.assertFalse(inventory()[0]['valid'])
        self.assertNotIn('private-invalid', str(inventory()))
        fake = self.root / 'fake'
        fake.symlink_to(self.setup)
        self.assertEqual([x['path'] for x in ps.list_snapshots(fake, self.home)], [shared])
