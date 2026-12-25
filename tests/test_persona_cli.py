"""Exercise the installed shell entry point without real agent or user state."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_persona_snapshot import fixture, ps

ROOT = Path(__file__).resolve().parents[1]


class PersonaCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home/'installer'
        (self.root/'lib').mkdir(parents=True)
        shutil.copy(ROOT/'maintenance.sh', self.root)
        for item in (ROOT/'lib').iterdir():
            if item.suffix in ('.sh', '.py'):
                shutil.copy(item, self.root/'lib')

    def cli(self, *args, keys='', code=0):
        result = subprocess.run(['bash', str(self.root/'maintenance.sh'), '--config', 'absent', 'persona', *args],
                                cwd=self.home, env={'HOME': str(self.home), 'PATH': os.environ['PATH'], 'TERM': 'dumb'},
                                capture_output=True, input=keys, text=True, timeout=10)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn('private-token', result.stdout + result.stderr)
        return result.stdout

    def test_commands(self):
        overview = self.cli('--help')
        for name in ('manage', 'inspect', 'diff', 'export', 'import'):
            self.assertIn(name, overview)
            self.assertIn('usage:', self.cli(name, '--help'))
        self.cli('list', code=2)
        self.cli('export', '--global', '--output', 'conflict', code=2)
        self.cli('export', '--note', 'example', code=1)
        self.assertEqual(list(self.home.iterdir()), [self.root])

    def test_summary_offline_real_cli(self):
        left = ps.write_snapshot(fixture(), root=self.root)
        right = ps.write_snapshot(fixture(), home=self.home, global_store=True)
        info = json.loads(self.cli('inspect', str(left), '--json'))
        self.assertTrue(info['valid'])
        self.assertEqual(info['skills'], 1)
        self.assertNotIn('private note', str(info))
        diff = json.loads(self.cli('diff', str(left), str(right), '--json'))
        self.assertEqual(diff['differences'], 0)
        self.assertNotIn('private note', str(diff))

    def test_invalid_json_never_needs_config(self):
        (self.home/'input.json').write_text('private-token')
        for args in (('inspect', 'input.json'), ('diff', 'input.json', 'input.json')):
            self.assertFalse(json.loads(self.cli(*args, '--json', code=1))['valid'])

    def test_manager_offline_no_writes(self):
        output = self.cli('manage', keys='q\n')
        self.assertIn('Persona Manager', output)
        self.assertEqual(list(self.home.iterdir()), [self.root])

    def test_manager_binds_rehearsal_result_to_selected_bytes(self):
        import hashlib
        doc = fixture()
        first = ps.write_snapshot(doc, root=self.root, pre_import=True)
        proof = first.with_suffix('.json.test')
        proof.write_text(json.dumps({'result': 'Passed', 'sha256': hashlib.sha256(ps.encode_snapshot(doc)).hexdigest()}))
        proof.chmod(0o600)
        self.assertIn('Pre-import | Test: Passed', self.cli('manage', keys='q\n'))
        doc['note'] = 'changed'
        first.write_bytes(ps.encode_snapshot(doc))
        self.assertIn('Pre-import | Test: Unknown', self.cli('manage', keys='q\n'))

    def test_manager_copy_delete_only_selected(self):
        first = ps.write_snapshot(fixture(), root=self.root)
        self.cli('manage', keys=' \nc\nq\n')
        second = ps.stores(home=self.home)['Global']/first.name
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.cli('manage', keys=' \nx\nn\nq\n')
        self.assertTrue(first.exists())
        self.cli('manage', keys=' \nx\nSetup/'+first.name+'\nq\n')
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())
