"""Exercise the actual isolated gateway payload against disposable Hermes homes."""
import json
import fcntl
from pathlib import Path
import subprocess
import tempfile
import unittest

import native_fixture

from test_ms1 import CONFIG, app
from test_skill_transport import unpack
from skill_transport import frame
import skill_stock

PYTHON = '/opt/hermes/.venv/bin/python'
PACKAGE = 'category/example'


@unittest.skipUnless(Path(PYTHON).is_file(), 'requires the Hermes qualification image')
class Stock(unittest.TestCase):
    InputError = app.InputError
    require = staticmethod(app.require)
    inject = ''

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.image = self.home / 'image'
        self.source = self.image / PACKAGE
        self.store = self.home / 'skills'
        self.local = self.store / PACKAGE
        (self.home / '.hermes-setup-id').write_text(CONFIG['installation_id'])
        (self.source / 'references').mkdir(parents=True)
        (self.source / 'SKILL.md').write_text('---\nname: example\n---\nprivate body')
        (self.source / 'references/old').write_text('old')
        self.sync()
        (self.source / 'references/old').unlink()
        (self.source / 'references/new').write_text('new')
        (self.source / 'SKILL.md').write_text('---\nname: example\n---\nchanged body')
        (self.local / 'references/local').write_bytes(b'local secret')

    def run_python(self, code, *args, data=None):
        env = dict(HOME=str(self.home), HERMES_HOME=str(self.home),
                   HERMES_BUNDLED_SKILLS=str(self.image), HERMES_OPTIONAL_SKILLS=str(self.home / 'optional'))
        return subprocess.run([PYTHON, '-ISB', '-c', native_fixture.native_source(code), *args], env=env, cwd=self.home,
                              input=data, text=True, capture_output=True, check=True, timeout=20).stdout

    def sync(self):
        self.run_python("import sys; sys.path.extend(['/opt/hermes', "
                        "'/opt/hermes/.venv/lib/python%d.%d/site-packages' % sys.version_info[:2]]); "
                        "from tools import skills_sync as s; s.sync_skills(quiet=True)")

    def kube(self, config, *args, data, timeout):
        code, argv, body = unpack(self, args, data)
        code = code.replace("'/opt/data'", repr(str(self.home))).replace("'/opt/hermes/skills'", repr(str(self.image)))
        anchor = 'version = get_version_info()'
        code = code.replace(anchor, anchor + '\n    ' + self.inject)
        raw = self.run_python(args[-1], data=frame(code, argv, body))
        for secret in ('private body', 'changed body', 'local secret'):
            self.assertNotIn(secret, raw)
        return raw

    def inspect(self):
        return skill_stock.inspect_stock(self, CONFIG, PACKAGE)

    def apply(self, action, expected):
        return skill_stock.apply_stock(self, CONFIG, PACKAGE, action, expected)

    def exercise(self, action):
        (self.store / '.hub').mkdir()
        (self.store / 'other').mkdir()
        unrelated = {'.usage.json': '{"example":{"use_count":7}}',
                     '.hub/lock.json': '{"installed":{"other":{"install_path":"other"}}}',
                     'other/SKILL.md': 'other package'}
        for path, data in unrelated.items():
            (self.store / path).write_text(data)
        expected = self.inspect()
        self.inject = 'native.sync_skills = lambda **kw: sys.exit(99)'
        after = self.apply(action, expected)
        self.assertEqual(after, self.inspect())
        self.assertEqual(after['baseline'], expected['image_hash'])
        self.assertEqual(after['inventory'], {'hash': expected['image_hash'], 'paths': ['references/new']})
        wanted = dict(expected['reference'])
        if action == 'Update':
            wanted.update({p: expected['installed'][p] for p in expected['local_only']})
        self.assertEqual(after['installed'], wanted)
        self.assertFalse(list(self.home.glob('.skill-stage-*')))
        for path, data in unrelated.items():
            self.assertEqual((self.store / path).read_text(), data)
        (self.source / 'references/new').write_text('next version')
        self.sync()
        self.assertEqual((self.local / 'references/new').read_text(), 'next version')
        for path in expected['local_only']:
            self.assertEqual((self.local / path).exists(), action == 'Update')

    def test_update_then_sync(self):
        self.exercise('Update')

    def test_nonreference_addition_prevents_later_native_update(self):
        script = self.local / 'local.sh'
        script.write_text('local secret')
        script.chmod(0o750)
        (self.local / 'empty').mkdir()
        before = self.inspect()
        after = self.apply('Update', before)
        self.assertEqual(after['installed_modes']['local.sh'], 0o750)
        self.assertIn('empty/', after['installed_modes'])
        (self.source / 'references/new').write_text('next version')
        self.sync()
        self.assertEqual((self.local / 'references/new').read_text(), 'new')
        self.assertEqual(script.read_text(), 'local secret')

    def test_contention(self):
        before = self.inspect()
        with (self.store / '.usage.json.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaises(app.InputError):
                self.apply('Reset', before)
        self.assertEqual(self.inspect(), before)

    def test_incompatible_signature(self):
        self.inject = 'native._write_manifest = lambda: None'
        self.assertFalse(self.inspect()['verified'])

    def test_collision(self):
        (self.local / 'references/new').mkdir()
        self.assertFalse(self.inspect()['verified'])

    def test_reset_then_sync(self):
        self.exercise('Reset')

    def test_stale(self):
        expected = self.inspect()
        before = (self.local / 'SKILL.md').read_bytes()
        for action in ('Remove', 'Install', 'U'):
            with self.assertRaises(app.InputError):
                self.apply(action, expected)
        self.inject = 'version = __import__("dataclasses").replace(version, base_version="1.0.9")'
        with self.assertRaises(app.InputError):
            self.apply('Reset', expected)
        self.inject = ''
        for path in (self.source / 'references/new', self.local / 'references/local'):
            original = path.read_bytes()
            path.write_bytes(b'drift')
            with self.assertRaises(app.InputError):
                self.apply('Reset', expected)
            path.write_bytes(original)
        self.assertEqual((self.local / 'SKILL.md').read_bytes(), before)
        self.assertFalse(list(self.home.glob('.skill-stage-*')))

    def test_partial_tracking_blocks_retry(self):
        expected = self.inspect()
        self.inject = 'native._write_manifest = lambda data: None'
        with self.assertRaisesRegex(app.InputError, 'uncertain'):
            self.apply('Reset', expected)
        self.assertEqual((self.local / 'SKILL.md').read_bytes(), (self.source / 'SKILL.md').read_bytes())
        self.assertTrue(list(self.home.glob('.skill-stage-*')))
        self.assertFalse(self.inspect()['verified'])
        with self.assertRaises(app.InputError):
            self.apply('Reset', expected)

    def test_native_inspection(self):
        info = self.inspect()
        self.assertTrue(info['verified'], info)
        actual = self.run_python(
            "import sys; sys.path.append('/opt/hermes'); "
            "from hermes_cli.version_info import get_version_info; print(get_version_info().display_version)")
        self.assertIn(actual.strip(), ('1.0.8', '1.1.1', '1.1.2'))
        self.assertEqual(info['version'], actual.strip())
        self.assertEqual(info['local_only'], ['references/local', 'references/old'])
        self.assertEqual(info['effects']['Update']['Overwritten'], ['SKILL.md'])
        self.assertEqual(info['effects']['Reset']['Deleted'], info['local_only'])
        self.assertEqual(info['effects']['Reset']['Added'], ['references/new'])
        self.assertEqual(set(info['installed']), {'SKILL.md', *info['local_only']})
        self.assertEqual(set(info['reference']), {'SKILL.md', 'references/new'})

    def test_different_qualified_version_cannot_reuse_plan(self):
        preview = self.inspect()
        self.assertTrue(preview['verified'])
        other = '1.0.8' if preview['version'] == '1.1.1' else '1.1.1'
        with self.assertRaises(app.InputError):
            self.apply('Reset', dict(preview, version=other))
        self.assertEqual(self.inspect(), preview)
        self.assertFalse(list(self.home.glob('.skill-stage-*')))

    def test_incompatible(self):
        for self.inject in ('version = __import__("dataclasses").replace(version, base_version="1.0.9")',
                            'del native.write_reference_inventory'):
            self.assertFalse(self.inspect()['verified'])
        self.inject = ''
        for file in ('.bundled_manifest', '.bundled_references.json'):
            tracking = self.store / file
            data = tracking.read_bytes()
            tracking.write_bytes(data + data)
            self.assertFalse(self.inspect()['verified'])
            tracking.write_bytes(data)

    def test_ownership(self):
        hub = self.store / '.hub'
        hub.mkdir()
        lock = hub / 'lock.json'
        for path in (PACKAGE, 'category', PACKAGE + '/references'):
            lock.write_text(json.dumps({'installed': {'alias': {'install_path': path}}}))
            self.assertFalse(self.inspect()['verified'])
        lock.unlink()
        for folder in (self.store / 'alias', self.local / 'child', self.image / 'alias'):
            folder.mkdir()
            marker = folder / 'SKILL.md'
            marker.write_text('---\nname: example\n---\n')
            self.assertFalse(self.inspect()['verified'])
            marker.unlink()
        (self.home / 'config.yaml').write_text('skills:\n  external_dirs: [image]\n')
        self.assertFalse(self.inspect()['verified'])

    def test_paths_and_lock(self):
        for path in ('category//example', '../image/' + PACKAGE, str(self.local)):
            self.assertFalse(skill_stock.inspect_stock(self, CONFIG, path)['verified'])
        link = self.local / 'link'
        link.symlink_to(self.source)
        self.assertFalse(self.inspect()['verified'])
        link.unlink()
        (self.store / '.usage.json').write_text('{"example":{"locked":true}}')
        self.assertFalse(self.inspect()['verified'])
