"""Offline transaction tests: synthetic homes only, no gateway or native profile."""
import fcntl
import hashlib
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import native_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import persona_snapshot as ps
import persona_writer as writer


class Transaction(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.put('.hermes-setup-id', b'id')
        self.old = ps.new_snapshot('destination')
        self.new = ps.new_snapshot('source')
        self.request = dict(before=self.old, incoming=self.new, components=[], skills=[], activation={})

    def put(self, path, body):
        dest = self.home / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return dest

    def apply(self):
        if self.request['skills'] or self.request['activation']:
            with patch.object(writer, 'qualify_modules', return_value=writer._NATIVE_MODULES['1.1.1']):
                return writer.apply(self.home, 'id', self.request)
        writer.apply(self.home, 'id', self.request)

    def component(self, path='SOUL.md', body=b'new\r\n'):
        self.new['components'].append(ps.file_record(path, body))
        self.request['components'].append(path)

    def test_selective_whole_file(self):
        user = self.put('memories/USER.md', b'old')
        self.old['components'].append(ps.file_record('memories/USER.md', b'old'))
        self.component('memories/USER.md')
        self.component()
        memory = self.put('memories/MEMORY.md', b'keep')
        self.request['handover'] = 'reference only'
        self.apply()
        self.assertEqual(user.read_bytes(), b'new\r\n')
        self.assertEqual(memory.read_bytes(), b'keep')
        self.assertEqual((self.home / 'SOUL.md').stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.home / 'PERSONA_HANDOVER.md').read_text(), 'reference only')
        self.assertEqual(list(self.home.glob('.*')), [self.home / '.hermes-setup-id'])

    def skill(self, path='category/demo', existing=True):
        native = patch.object(writer, 'disabled_names', return_value=set(), create=True)
        native.start()
        self.addCleanup(native.stop)
        def package(body):
            return dict(path=path, enabled=True, source='Custom', omissions=[],
                        files=[ps.file_record('SKILL.md', body)])
        if existing:
            self.old['skills'].append(package(b'old'))
            self.put('skills/' + path + '/SKILL.md', b'old')
        self.new['skills'].append(package(b'new'))
        self.request['skills'].append(path)

    def test_overlay_and_reset_only_changed(self):
        self.skill()
        self.skill('another', False)
        self.new['skills'][0]['files'].append(ps.file_record('scripts/test', b'never run'))
        self.old['skills'][0]['omissions'].append(dict(path='asset', reason='binary'))
        asset = self.put('skills/category/demo/asset', b'\0')
        self.old['skills'][0]['files'].append(ps.file_record('local', b'keep'))
        local = self.put('skills/category/demo/local', b'keep')
        ledger = self.put('skills/.usage.json', b'{"demo":{"locked":false,"pinned":true,"use_count":7,"last_used_at":"then"},"other":{"view_count":5}}')
        self.apply()
        self.assertEqual(asset.read_bytes(), b'\0')
        self.assertEqual(local.read_bytes(), b'keep')
        self.assertEqual((self.home / 'skills/category/demo/scripts/test').stat().st_mode & 0o777, 0o600)
        rows = json.loads(ledger.read_bytes())
        self.assertEqual(rows['other'], {'view_count': 5})
        self.assertTrue(rows['demo']['pinned'])
        self.assertFalse(rows['demo']['locked'])
        for key in ('demo', 'another'):
            self.assertIsNone(rows[key].get('last_used_at'))
            for event in ('use', 'view', 'patch'):
                self.assertEqual(rows[key][event + '_count'], 0)

    def rejected(self):
        with self.assertRaises((ValueError, OSError)):
            self.apply()
        self.assertFalse((self.home / 'SOUL.md').exists())
        self.assertFalse((self.home / writer.MARKER).exists())

    def invoke(self, inject='', module_root=None, **env):
        code = Path(writer.__file__).read_text().replace("'/opt/data'", repr(str(self.home)))
        if module_root is not None:
            code = code.replace("'/opt/hermes'", repr(str(module_root)))
        else:
            code = native_fixture.native_source(code)
        code = code.replace("if __name__ == '__main__':\n    try:", inject + "\nif __name__ == '__main__':\n    try:")
        code = code.replace("'/opt/webapp-policy'", repr(str(self.home / 'policy')))
        code = 'import os; os.geteuid = lambda: 10000\n' + code
        settings = dict(HOME=str(self.home), HERMES_HOME=str(self.home), TMPDIR=str(self.home),
                        HERMES_MANAGED_DIR=str(self.home / 'managed'))
        return subprocess.run([sys.executable, '-I', '-S', '-B', '-c', code, 'id'],
                              input=json.dumps(self.request), capture_output=True, text=True,
                              cwd=self.home, env={**settings, **env}, timeout=20)

    def assert_native_refused(self, modules=None):
        inject = """
def guard(event, args):
    if event == 'os.mkdir' or (event == 'open' and args[2] & (os.O_CREAT | os.O_WRONLY | os.O_RDWR)):
        raise AssertionError('unexpected write')
    if event == 'import' and args[0] in ('agent', 'hermes_cli'):
        raise AssertionError('premature import')
sys.addaudithook(guard)
def skills(*args):
    raise AssertionError('native qualification bypassed')
"""
        if modules is not None:
            inject += f'_NATIVE_MODULES = {modules!r}\n'
        result = self.invoke(inject, module_root=self.home / 'image')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, 'NOT_STARTED\n', ''))
        self.assertFalse((self.home / 'SOUL.md').exists())
        self.assertFalse((self.home / writer.MARKER).exists())

    def test_imported_apply_refuses_unqualified_native_operations(self):
        self.component()
        self.skill()
        for activation in (False, True):
            if activation:
                self.request['skills'] = []
                self.request['activation'] = {'category/demo': False}
                self.new['skills'][0]['enabled'] = False
            # The fixture runner can itself be isolated. Model an unqualified caller explicitly.
            with self.subTest(activation=activation), patch.object(writer, 'sys') as runtime, \
                    patch.object(writer, 'skills') as skills, \
                    patch.object(writer, 'commit') as commit:
                runtime.flags.isolated = False
                with self.assertRaises(writer.ValidationError):
                    writer.apply(self.home, 'id', self.request)
                skills.assert_not_called()
                commit.assert_not_called()
                self.assertFalse((self.home / 'SOUL.md').exists())
                self.assertFalse((self.home / writer.MARKER).exists())
                self.assertEqual((self.home / 'skills/category/demo/SKILL.md').read_bytes(), b'old')

    def test_components_without_native_modules(self):
        self.component()
        result = self.invoke(module_root=self.home / 'image')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, 'OK\n', ''))
        self.assertEqual((self.home / 'SOUL.md').read_bytes(), b'new\r\n')

    def test_missing_native_modules_refused_before_writes(self):
        self.component()
        self.skill()
        self.assert_native_refused()
        self.request['skills'] = []
        self.new['skills'][0]['enabled'] = False
        self.request['activation'] = {'category/demo': False}
        self.assert_native_refused()

    def test_unknown_and_mixed_modules_refused_before_writes(self):
        self.component()
        self.skill()
        paths = ('agent/skill_utils.py', 'hermes_cli/config.py')
        modules = {version: {path: hashlib.sha256(body).hexdigest() for path in paths}
                   for version, body in [('1.0.8', b'# old'), ('1.1.1', b'# new')]}
        self.put('image/' + paths[0], b'# old')
        for body in (b'# new', b'# unknown'):
            with self.subTest(body=body):
                self.put('image/' + paths[1], body)
                self.assert_native_refused(modules)

    def test_adjacent_releases_never_mix(self):
        flags = SimpleNamespace(isolated=True, no_site=True)
        runtime = SimpleNamespace(flags=flags, dont_write_bytecode=True)
        modules = writer._NATIVE_MODULES
        changed = [path for path, digest in modules['1.1.2'].items() if digest != modules['1.1.1'][path]]
        self.assertIn('hermes_cli/config_effective.py', changed)
        for mixed in (None, *changed):
            observed = dict(modules['1.1.2'])
            if mixed:
                observed[mixed] = modules['1.1.1'][mixed]
            with self.subTest(mixed=mixed), patch.object(writer, 'sys', runtime), \
                    patch.object(Path, 'read_bytes', lambda p: observed[str(p.relative_to('/opt/hermes'))]), \
                    patch.object(writer, 'hashlib', SimpleNamespace(sha256=lambda d: SimpleNamespace(hexdigest=lambda: d))):
                if mixed:
                    with self.assertRaises(writer.ValidationError):
                        writer.qualify_modules()
                else:
                    self.assertEqual(writer.qualify_modules(), observed)

    def test_isolated_program(self):
        self.component()
        self.assertEqual(self.invoke().stdout, 'OK\n')
        failed = self.invoke()
        self.assertEqual((failed.returncode, failed.stdout, failed.stderr), (0, 'NOT_STARTED\n', ''))

    def test_uncertain_never_not_started(self):
        self.component()
        for path in (writer.MARKER, '.skill-stage-native-old', '.skill-stage-persona-old', '.hermes-setup-id'):
            self.put(path, b'wrong')
            result = self.invoke()
            self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', ''))
            (self.home / path).unlink()
        self.put('.hermes-setup-id', b'id')
        for path in (writer.MARKER, '.skill-stage-native-new', '.hermes-setup-id'):
            result = self.invoke('''
def components(root, request):
    (Path(os.environ['HERMES_HOME']) / %r).write_bytes(b'wrong')
    require(False)
''' % path)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', ''))
            (self.home / path).unlink()
        self.put('.hermes-setup-id', b'id')
        result = self.invoke('''
original = publish
def publish(*args):
    original(*args)
    (Path(os.environ['HERMES_HOME']) / MARKER).unlink()
    require(False)
''')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', ''))
        self.assertEqual((self.home / 'SOUL.md').read_bytes(), b'new\r\n')

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_activation_only(self):
        self._activation_only(extra=False)

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_activation_retains_destination_only_files(self):
        self._activation_only(extra=True)

    def _activation_only(self, *, extra):
        import yaml
        self.skill()
        self.request['skills'] = []
        self.new['skills'][0]['files'] = list(self.old['skills'][0]['files'])
        if extra:
            self.old['skills'][0]['files'].append(ps.file_record('notes.md', b'local only'))
            self.put('skills/category/demo/notes.md', b'local only')
        config = self.put('config.yaml', b'# keep\nskills: {disabled: [keep], platform_disabled: {cli: [other]}}\ncustom: ${PRIVATE}\n')
        self.put('skills/.usage.json', b'{"demo":{"use_count":7}}')
        self.put('.env', b'PRIVATE=not-for-expansion')
        self.put('agent.py', b'raise AssertionError()')
        def untouched():
            return {p: (p.stat().st_ino, p.read_bytes() if p.is_file() else None)
                    for p in self.home.rglob('*') if p != config}
        original = untouched()
        for enabled in (False, True):
            self.old['skills'][0]['enabled'] = not enabled
            self.new['skills'][0]['enabled'] = enabled
            self.request['activation'] = {'category/demo': enabled}
            result = self.invoke()
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, 'OK\n', ''))
            self.assertEqual(untouched(), original)
            self.assertEqual(yaml.safe_load(config.read_bytes()), {
                'custom': '${PRIVATE}', 'skills': {'disabled': ['keep'] if enabled else ['demo', 'keep'],
                                                  'platform_disabled': {'cli': ['other']}}})

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_policy_refusals_before_any_writes(self):
        self.skill()
        self.component()
        self.request['activation'] = {'category/demo': True}
        self.old['skills'][0]['enabled'] = False
        raw = b'skills: {disabled: [demo, keep]}\n'
        for env, extra, config in [
                ({'HERMES_HOME': str(self.home / 'profiles/x')}, None, raw),
                ({'HERMES_PROFILE': 'x'}, None, raw),
                ({'HERMES_PLATFORM': 'cli'}, None, raw),
                ({'HERMES_MANAGED': '1'}, None, raw),
                ({}, ('active_profile', b'x'), raw),
                ({}, ('.managed', b''), raw),
                ({}, ('.env', b'HERMES_MANAGED=1'), raw),
                ({}, ('.env', b'HERMES_CONFIG_BACKEND=remote'), raw),
                ({}, ('managed/config.yaml', raw), raw),
                ({}, None, b'skills: {disabled: [demo], platform_disabled: {cli: [demo]}}'),
                ({}, None, b'skills: {disabled: [keep], disabled: [demo]}'),
                ({}, None, b'skills: {disabled: [demo, hermes-agent]}'),
                ({}, None, b'skills: {disabled: [demo, null]}'),
                ({}, None, raw + b'_config_version: 999999\n'),
                ({}, None, b'skills: {disabled: [demo], external_dirs: [/external]}'),
                ({}, None, raw + b'max_turns: 5\n')]:
            with self.subTest(env=env, extra=extra, config=config):
                if extra:
                    self.put(*extra)
                self.put('config.yaml', config)
                def tree():
                    return {p: p.read_bytes() if p.is_file() else None for p in self.home.rglob('*')}
                start = tree()
                result = self.invoke(**env)
                expected = (1, '', '') if env.keys() & {'HERMES_HOME', 'HERMES_PROFILE'} else (0, 'NOT_STARTED\n', '')
                self.assertEqual((result.returncode, result.stdout, result.stderr), expected)
                self.assertEqual(tree(), start)
                if extra:
                    (self.home / extra[0]).unlink()
                    if extra[0] == 'managed/config.yaml':
                        (self.home / 'managed').rmdir()

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_projected_policy(self):
        self.skill()
        self.new['skills'][0]['enabled'] = False
        self.request['activation'] = {'category/demo': False}
        directory = self.home / 'policy'
        env = {'HERMES_MANAGED_DIR': str(directory)}
        # Simulate the read-only mount flag only; exercise real ConfigMap links.
        readonly = '''
from types import SimpleNamespace
real_stat = os.fstatvfs
def stat_mount(fd):
    if os.path.samestat(os.fstat(fd), Path(os.environ['HERMES_MANAGED_DIR']).stat()):
        return SimpleNamespace(f_flag=os.ST_RDONLY)
    return real_stat(fd)
os.fstatvfs = stat_mount
'''
        valid = b'webapp: {enabled: true}\nplugins: {disabled: []}\nskills: {write_approval: true}\n'
        policy = self.put('policy/..revision/config.yaml', valid)
        (directory / '..data').symlink_to('..revision')
        (directory / 'config.yaml').symlink_to('..data/config.yaml')
        self.assertEqual(self.invoke(**env).stdout, 'NOT_STARTED\n')
        for raw in (valid + b'skills: {write_approval: true}', b'skills: {write_approval: 1}',
                    b'skills: {write_approval: true, disabled: []}', b'skills: {platform_disabled: {}}',
                    b'skills: {write_approval: true, external_dirs: []}', b'skills.disabled: []'):
            policy.write_bytes(raw)
            self.assertEqual(self.invoke(readonly, **env).stdout, 'NOT_STARTED\n')
            self.assertFalse((self.home / 'config.yaml').exists())
        policy.write_bytes(valid)
        result = self.invoke(readonly, **env)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, 'OK\n', ''))
        self.assertEqual(policy.read_bytes(), valid)
        self.assertIn('demo', (self.home / 'config.yaml').read_text())

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_new_disabled_and_reset(self):
        import yaml
        self.skill('demo', False)
        self.skill('category/other')
        self.new['skills'][0]['enabled'] = False
        self.old['skills'][0]['enabled'] = False
        self.request['activation'] = {'demo': False, 'category/other': True}
        config = self.put('config.yaml', b'skills: {disabled: [keep, other, category/other]}')
        usage = self.put('skills/.usage.json', b'{"other":{"view_count":4,"pinned":true}}')
        self.assertEqual(self.invoke().stdout, 'OK\n')
        self.assertEqual(yaml.safe_load(config.read_bytes()), {'skills': {'disabled': ['demo', 'keep']}})
        rows = json.loads(usage.read_bytes())
        self.assertTrue(rows['other']['pinned'])
        for key in ('demo', 'other'):
            self.assertEqual(rows[key]['view_count'], 0)
        self.assertEqual((self.home / 'skills/demo/SKILL.md').read_bytes(), b'new')

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_interrupted_config(self):
        self.skill()
        self.request['activation'] = {'category/demo': False}
        self.new['skills'][0]['enabled'] = False
        result = self.invoke('''
original = publish
def publish(*args):
    original(*args)
    if args[3] == 'config.yaml':
        raise OSError('injected')
''')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', ''))
        marker = json.loads((self.home / writer.MARKER).read_bytes())
        self.assertIn('config.yaml', marker['paths'])
        self.assertIsNone(marker['config_before_sha256'])
        config = (self.home / 'config.yaml').read_bytes()
        self.assertEqual(marker['config_after_sha256'], writer.hashlib.sha256(config).hexdigest())
        self.assertEqual(self.invoke().returncode, 1)

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_ambiguous_activation_identity(self):
        self.skill()
        self.request['activation'] = {'category/demo': False}
        self.new['skills'][0]['enabled'] = False
        self.put('skills/other/SKILL.md', b'---\nname: demo\n---\nother')
        self.assertEqual(self.invoke().stdout, 'NOT_STARTED\n')
        self.assertFalse((self.home / 'config.yaml').exists())

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_final_readback_failure_retains_marker(self):
        self.skill()
        self.request['activation'] = {'category/demo': False}
        self.new['skills'][0]['enabled'] = False
        result = self.invoke('''
original = disabled_names
def disabled_names():
    result = original()
    return set() if (Path(os.environ['HERMES_HOME']) / MARKER).exists() else result
''')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', ''))
        self.assertTrue((self.home / writer.MARKER).exists())
        self.assertTrue((self.home / 'config.yaml').exists())

    def test_helper_blocks_network_and_process_events(self):
        self.component()
        for event in ('socket.connect', 'subprocess.Popen'):
            result = self.invoke('''
original = apply
def apply(*args):
    sys.audit(%r)
    original(*args)
''' % event)
            self.assertEqual(result.returncode, 1)
            self.assertFalse((self.home / 'SOUL.md').exists())

    def test_disk_ownership_handover_lock(self):
        self.component()
        with patch.object(writer.os, 'fstatvfs', return_value=os.statvfs_result((0,) * 10)):
            self.rejected()
        with self.assertRaises(ValueError):
            writer.apply(self.home, 'wrong', self.request)
        fd = os.open(self.home, os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.rejected()
        finally:
            os.close(fd)
        self.request['handover'] = 'overwrite'
        existing = self.put('PERSONA_HANDOVER.md', b'keep')
        self.rejected()
        self.assertEqual(existing.read_bytes(), b'keep')

    def test_operation_id_must_be_controller_token(self):
        self.component()
        for value in ('private value', {'text': 'private'}):
            self.request['operation_id'] = value
            self.rejected()

    def test_partial_write_keeps_bound_marker_no_resume(self):
        self.component()
        prior = 'privaté'.encode()
        self.put('SOUL.md', prior)
        self.old['components'].append(ps.file_record('SOUL.md', prior))
        self.request['operation_id'] = 'a' * 32
        self.request['handover'] = 'private'
        publish = writer.publish
        def fail(*args):
            publish(*args)
            raise OSError('injected')
        with patch.object(writer, 'publish', fail), self.assertRaises(OSError):
            self.apply()
        marker = (self.home / writer.MARKER).read_text()
        self.assertNotIn('private', marker)
        record = json.loads(marker)
        def digest(data):
            return writer.hashlib.sha256(data).hexdigest()
        self.assertEqual(record['before_sha256'], digest(ps.encode_snapshot(self.old)))
        self.assertEqual(record['operation_id'], self.request['operation_id'])
        self.assertEqual(record['previous_sha256'], {'SOUL.md': digest(prior), 'PERSONA_HANDOVER.md': None})
        self.assertEqual(record['intended_sha256'], {'SOUL.md': digest(b'new\r\n'),
                                                     'PERSONA_HANDOVER.md': digest(b'private')})
        self.assertFalse(list(self.home.glob('.skill-stage-*')))
        with self.assertRaises(ValueError):
            writer.apply(self.home, 'id', dict(self.request, components=[]))

    def test_skill_drift_and_locks(self):
        self.component()
        self.skill()
        lock = self.put('skills/.usage.json.lock', b'')
        with lock.open() as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            self.rejected()
        for data in (b'{"demo":{"locked":true}}', b'{"demo":{"locked":null}}', b'{"demo":{},"demo":{}}'):
            self.put('skills/.usage.json', data)
            self.rejected()
        self.put('skills/.usage.json', b'{}')
        for file in ('category/demo/.unseen', 'other/demo/SKILL.md', '.hub/lock.json'):
            extra = self.put('skills/' + file, b'{"installed":{"demo":{"install_path":"other"}}}')
            self.rejected()
            extra.unlink()
        self.put('skills/category/demo/SKILL.md', b'changed')
        self.rejected()

    def test_existing_source_lock_evidence_and_ownership(self):
        self.component()
        self.skill()
        self.old['skills'][0]['locked'] = True
        self.rejected()
        self.old['skills'][0]['locked'] = False
        self.new['skills'][0]['source'] = 'Hub'
        self.rejected()

    def test_activation_fail_closed_and_noop(self):
        self.skill()
        self.new['skills'][0]['files'] = self.old['skills'][0]['files']
        ledger = self.put('skills/.usage.json', b'{"demo":{"use_count":7}}')
        self.request['skills'] = []
        self.request['activation'] = {'category/demo': True}
        self.apply()
        with patch.object(writer, 'disabled_names', return_value={'demo'}):
            self.rejected()
        self.request['activation']['category/demo'] = False
        self.new['skills'][0]['enabled'] = False
        self.rejected()
        self.assertEqual(ledger.read_bytes(), b'{"demo":{"use_count":7}}')

    def test_symlinks_hardlinks_and_omissions(self):
        self.component()
        self.skill()
        pkg = self.home / 'skills/category/demo'
        self.new['skills'][0]['files'].append(ps.file_record('sub/file', b'replace'))
        self.old['skills'][0]['omissions'].append(dict(path='sub', reason='symlink'))
        (pkg / 'sub').symlink_to(self.home)
        self.rejected()
        (pkg / 'sub').unlink()
        self.old['skills'][0]['omissions'].clear()
        os.link(pkg / 'SKILL.md', self.home / 'alias')
        self.rejected()
        (self.home / 'alias').unlink()
        self.new['skills'][0]['files'].append(ps.file_record('../file', b'escape'))
        self.rejected()

    def test_memory_limit_drift(self):
        self.component()
        self.component('memories/USER.md', b'1234')
        self.old['capabilities'] = {'user_char_limit': 4}
        self.put('config.yaml', b'memory:\n  user_char_limit: 5\n')
        self.rejected()

    def test_corrupt_incoming(self):
        self.component()
        self.new['components'][0]['text'] = 'tampered'
        self.rejected()

    def test_usage_drift_before_reset(self):
        self.component()
        self.skill()
        self.old['skills'][0]['stats'] = {'use_count': 4}
        self.put('skills/.usage.json', b'{"demo":{"use_count":5}}')
        self.rejected()

    def test_stage_failure_removes_private_partial_file(self):
        self.component()
        def partial(fd, name, data):
            raw = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
            os.write(raw, data[:2])
            os.close(raw)
            raise OSError('disk error')
        with patch.object(writer, 'create', partial):
            self.rejected()
        self.assertFalse(list(self.home.glob('.skill-stage-*')))

    def test_config_changed_during_staging(self):
        self.component()
        self.component('memories/USER.md')
        create = writer.create
        def drift(fd, name, data):
            create(fd, name, data)
            self.put('config.yaml', b'memory:\n  user_char_limit: 2\n')
        with patch.object(writer, 'create', drift):
            self.rejected()

    def test_post_write_inventory_drift_retains_marker(self):
        self.skill()
        publish = writer.publish
        def drift(*args):
            publish(*args)
            self.put('skills/category/demo/extra', b'unexpected')
        with patch.object(writer, 'publish', drift), self.assertRaises(ValueError):
            self.apply()
        self.assertTrue((self.home / writer.MARKER).exists())
