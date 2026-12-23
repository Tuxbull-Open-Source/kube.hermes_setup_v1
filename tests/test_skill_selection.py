"""Exercise offline selection and delivery into a disposable home."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_ms1 import CONFIG, app
import starter
import starter_copy
import starter_install as seed

ROOT = Path(__file__).resolve().parents[1]


class Selection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / 'instance.json'
        self.side = self.config.with_suffix('.skills.json')
        self.c = dict(CONFIG, starter_role=starter.ADMINISTRATOR)
        self.configure()

    def configure(self):
        self.config.write_text(json.dumps(self.c))
        self.config.chmod(0o600)

    def manage(self, keys, ok=True):
        result = subprocess.run(['bash', 'maintenance.sh', '--config', str(self.config), 'skill', 'manage', '--initial'],
                                cwd=ROOT, input=keys, text=True, capture_output=True, timeout=15,
                                env=dict(PATH=os.environ['PATH'], HOME=str(self.config.parent), TERM='dumb'))
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout

    def plan(self, exists=False, gateway=False):
        return seed.plan(app, self.c, app.render(self.c), exists, gateway, config=self.config)

    def test_select_deliver_resume_and_preserve(self):
        original = self.config.read_bytes()
        self.manage('/installer-testing\nx\nq\n')
        self.assertFalse(self.side.exists())
        self.assertEqual(self.plan()[1], starter.resolve(ROOT, starter.ADMINISTRATOR))
        self.manage('/installer-testing\nx\n/git-publication\nx\ns\ny\n')
        self.assertEqual(self.side.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.config.read_bytes(), original)
        self.assertIn('13 selected', self.manage('q\n'))
        token, files = self.plan()
        self.assertEqual(sum(p.endswith('/SKILL.md') for p in files), 13)
        self.assertNotIn('skills/tbo-ansible/SKILL.md', files)
        self.assertEqual(files['SOUL.md'], starter.resolve(ROOT, starter.ADMINISTRATOR)['SOUL.md'])
        home = self.config.parent / 'home'
        home.mkdir()
        starter_copy.deliver(home, self.c['installation_id'], token.split(':')[1], self.c['starter_role'], files)
        self.assertTrue((home / 'skills/tbo-installer-testing/references/scenario-matrix.md').is_file())
        self.assertTrue((home / 'skills/tbo-git-publication-safety/references/asset-verification.md').is_file())
        with patch.object(app, 'lookup', side_effect=[token, '']):
            self.assertEqual(self.plan(True), (token, files))
        self.manage('r\ns\ny\n')
        with patch.object(app, 'lookup', side_effect=[token, '']), self.assertRaises(app.InputError):
            self.plan(True)

    def test_stale_digest_stops_install_before_confirmation(self):
        from types import SimpleNamespace
        self.manage('/installer-testing\nx\ns\ny\n')
        data = json.loads(self.side.read_text())
        data['digest'] = '0'*64
        self.side.write_text(json.dumps(data))
        args = SimpleNamespace(config=str(self.config), password_stdin=False, confirm=None)
        with (patch('reconcile.handle', return_value=False), patch.object(app, 'require_single_layout'),
              patch.object(app, 'namespace_state', return_value=False),
              patch.object(app, 'select_install_image', return_value=self.c),
              patch.object(app, 'lookup', side_effect=lambda c,k,n,*a,**kw:n),
              patch.object(app, 'kube') as kube, patch.object(app, 'approve') as approve,
              self.assertRaisesRegex(app.InputError, 'Selected files changed')):
            app.install(self.c, args, app.render(self.c))
        approve.assert_not_called()
        kube.assert_not_called()
        self.assertIn('Catalog changed', self.manage('s\ny\n'))
        self.assertIn('skills/tbo-installer-testing/SKILL.md', self.plan()[1])

    def test_stock_extra_and_pending_empty(self):
        self.c['starter_role'] = 'none'
        self.configure()
        self.manage('/installer-testing\nx\ns\ny\n')
        token, files = self.plan()
        self.assertTrue(files and all(p.startswith('skills/tbo-installer-testing/') for p in files))
        self.manage('r\ns\ny\n')
        self.assertIsNone(self.plan())
        with patch.object(app, 'lookup', side_effect=[token, '']), self.assertRaises(app.InputError):
            self.plan(True)

    def test_remove_default_and_add_architect_skill(self):
        self.manage('/hetzner\nx\n/architecture-decision\nx\ns\ny\n')
        files = self.plan()[1]
        self.assertNotIn('skills/tbo-hetzner-ansible-lab/SKILL.md', files)
        self.assertIn('skills/tbo-architecture-decision/SKILL.md', files)
        self.assertIn('workspace/AGENTS.md', files)

    def test_wrong_instance_bad_plan_and_completed_install(self):
        self.manage('s\ny\n')
        self.c['installation_id'] = 'b' * 32
        with self.assertRaises(app.InputError):
            self.plan()
        self.side.write_text('{}')
        with self.assertRaises(app.InputError):
            self.plan()
        self.assertIsNone(self.plan(True, True))
        with patch.object(app, 'lookup', return_value='complete:none'):
            self.assertIsNone(self.plan(True))

    def test_symlink_and_invalid_selection_rejected(self):
        self.side.symlink_to(self.config)
        self.manage('s\ny\n', ok=False)
        self.side.unlink()
        self.manage('s\ny\n')
        data = json.loads(self.side.read_text())
        for name in ('tbo-ansible', '../outside', 'tbo-unknown'):
            self.side.write_text(json.dumps(dict(data, skills=[name])))
            with self.assertRaises(app.InputError):
                self.plan()
