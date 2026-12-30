"""Synthetic default-profile evidence; no kubectl, live homes or services."""
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

import native_fixture

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))
import persona_snapshot as ps
import persona_probe as probe


class Capture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.put('.hermes-setup-id', b'id')

    def put(self, path, data=b'private'):
        target = self.home / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def acquire(self):
        return probe.acquire(self.home, 'id', 'demo', ['tbo-one', 'absent'], disabled={'x'})

    def test_existing_handover_exposes_only_presence(self):
        self.assertFalse(self.acquire()['capabilities']['handover_present'])
        self.put('PERSONA_HANDOVER.md', b'private reference')
        doc = self.acquire()
        self.assertTrue(doc['capabilities']['handover_present'])
        self.assertNotIn('private reference', str(doc))

    def test_interrupted_persona_not_exportable(self):
        self.put('.persona-import.json', b'{}')
        with self.assertRaises(ValueError):
            self.acquire()

    def test_installed_only(self):
        body = 'ä\r\nembedded-token'.encode()
        self.put('memories/USER.md', body)
        self.put('profiles/other/SOUL.md')
        self.put('skills/.bundled_manifest', b'stock:hash')
        self.put('skills/.hub/lock.json', b'{"installed":{"remote":{"install_path":"remote","url":"private"}}}')
        for path in ('remote', 'cat/stock', 'tbo-one', 'cat/sub/x'):
            self.put('skills/' + path + '/SKILL.md', b'installed')
        self.put('skills/cat/sub/x/scripts/local', body)
        doc = ps.decode_snapshot(ps.encode_snapshot(self.acquire()))
        self.assertNotIn('private', str(doc))
        self.assertEqual([f['text'].encode() for f in doc['components']], [body])
        rows = {s['path']: s for s in doc['skills']}
        self.assertEqual({p: s['source'] for p, s in rows.items()},
                         {'remote': 'Hub', 'cat/stock': 'Stock', 'tbo-one': 'TBO', 'cat/sub/x': 'Custom'})
        self.assertIs(rows['cat/sub/x']['enabled'], False)
        self.assertEqual(rows['cat/sub/x']['files'][1]['text'].encode(), body)

    def test_omissions(self):
        folder = self.put('skills/x/SKILL.md', b'hello').parent
        for path in ('auth.json', 'credentials', '.env', 'project/a', '.git/a', '.venv/a', '__pycache__/a'):
            self.put('skills/x/' + path)
        self.put('skills/x/asset', b'%PDF-1.6\nprivate')
        self.put('skills/x/local.pdf', b'plain text')
        (folder / 'link').symlink_to(self.home)
        os.link(folder / '.env', folder / 'alias')
        os.mkfifo(folder / 'pipe')
        row, = self.acquire()['skills']
        self.assertNotIn('private', str(row))
        self.assertEqual([f['path'] for f in row['files']], ['SKILL.md', 'local.pdf'])
        self.assertEqual({o['reason'] for o in row['omissions']},
                         {'special', 'symlink', 'binary', 'cache', 'credentials', 'venv', 'git', 'project'})
        self.assertEqual(ps.package_status(row), 'limited')

    def test_drift(self):
        target = self.put('SOUL.md', b'old')
        original = probe.Reader.components
        calls = []

        def mutate(reader, root):
            data = original(reader, root)
            calls.append(None)
            if len(calls) == 1:
                target.write_bytes(b'new')
            return data

        with patch.object(probe.Reader, 'components', mutate):
            self.assertEqual(self.acquire()['components'][0]['text'], 'new')
        with patch.object(probe.Reader, 'components', side_effect=PermissionError('private')) as read:
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                self.acquire()
            self.assertEqual(read.call_count, 3)

    def test_no_component_links_or_oversize(self):
        (self.home / 'memories').symlink_to(self.home)
        with self.assertRaises(ValueError):
            self.acquire()
        (self.home / 'memories').unlink()
        with self.put('SOUL.md').open('wb') as stream:
            stream.truncate(ps.MAX_FILE_BYTES + 1)
        with self.assertRaises(ValueError):
            self.acquire()

    def test_capabilities(self):
        self.put('config.yaml', json.dumps({'toolsets': ['web'], 'mcp_servers': {
            'sample': {'command': 'private', 'args': ['private'], 'enabled': False, 'tools': ['read']},
            'remote': {'url': 'https://private', 'headers': {'Authorization': 'private'}},
        }}).encode())
        self.put('skills/.usage.json', b'bad')
        self.put('skills/x/SKILL.md', b'hello')
        doc = self.acquire()
        caps = doc['capabilities']
        self.assertNotIn('private', str(doc))
        self.assertEqual(caps['os'], os.uname().sysname)
        self.assertEqual(caps['arch'], os.uname().machine)
        self.assertIsNone(caps['addons'])
        self.assertEqual(caps['toolsets'], ['web'])
        self.assertEqual(caps['mcp'], [dict(name='remote', transport='http', enabled=None, tools=None),
                                       dict(name='sample', transport='stdio', enabled=False, tools=['read'])])
        self.put('config.yaml', b'mcp_servers:\n  sample:\n    command: private\n    enabled: false\n')
        self.assertIs(self.acquire()['capabilities']['mcp'][0]['enabled'], False)
        self.put('config.yaml', b'toolsets:\n- web\n- terminal\nmcp_servers:\n  sample:\n    command: private\n'
                 b'    args:\n    - private\n    tools:\n      - read\n    enabled: false\n')
        self.put('ansible/bin/ansible').chmod(0o700)
        caps = self.acquire()['capabilities']
        self.assertEqual(caps['toolsets'], ['terminal', 'web'])
        self.assertEqual(caps['addons'], ['ansible'])
        self.assertEqual(caps['mcp'][0]['tools'], ['read'])
        self.assertNotIn('private', str(caps))
        for data in (b'mcp_servers: &bad', b'{"mcp_servers":{"https://private":{}}}', b'{}'):
            self.put('config.yaml', data)
            self.assertIsNone(self.acquire()['capabilities']['mcp'])

    def test_gateway_reads_qualified_effective_settings_each_pass(self):
        self.put('skills/x/SKILL.md', b'hello')
        path = self.put('config.yaml', b"model: 'example'\nmemory:\n  user_char_limit: 99\n")
        effective = dict(memory=dict(user_char_limit=99, memory_char_limit=2200), toolsets=['web'])
        config = SimpleNamespace(get_config_path=lambda: path,
                                 managed_scope=SimpleNamespace(load_managed_config=lambda *, strict: {}))
        def capture():
            return probe.acquire(self.home, 'id', 'demo', [], gateway='1.0.8')
        with patch.object(probe, '_native_config', return_value=config, create=True), \
                patch.object(config, '_load_config_impl', return_value=effective, create=True) as load, \
                patch.object(probe.rt, 'disabled_names', side_effect=[{'x'}, set(), set()]) as policy:
            doc = capture()
            self.assertEqual(policy.call_count, 3)
            load.assert_called_with(config_path=path, backup=False, fail_closed=True, want_deepcopy=True)
            self.assertIs(doc['skills'][0]['enabled'], True)
            caps = doc['capabilities']
            self.assertEqual([caps[key] for key in ps.MEMORY_LIMITS], [99, 2200])
            self.assertEqual(caps['toolsets'], ['web'])
            path.unlink()
            effective['memory']['user_char_limit'] = 1375
            policy.side_effect = None
            policy.return_value = set()
            self.assertEqual(capture()['capabilities']['user_char_limit'], 1375)
            effective['skills'] = {'disabled': ['x']}
            self.assertIsNone(capture()['skills'][0]['enabled'])
            del effective['skills']
            for bad in (b'memory: [', b'memory: null', b'memory: {}\nmemory: {}', b'skills: {disabled: 1}'):
                self.put('config.yaml', bad)
                doc = capture()
                self.assertIsNone(doc['skills'][0]['enabled'])
                self.assertNotIn('memory_char_limit', doc['capabilities'])
            path.unlink()
            load.side_effect = OSError('private')
            self.assertNotIn('user_char_limit', capture()['capabilities'])
        with patch.object(probe, '_native_config', return_value=None, create=True):
            doc = capture()
            self.assertNotIn('user_char_limit', doc['capabilities'])
            self.assertIsNone(doc['skills'][0]['enabled'])

    def test_stock_baseline_requires_matching_image_manifest_and_files(self):
        image = self.put('image/cat/x/SKILL.md', b'hello').parent
        self.put('skills/cat/x/SKILL.md', b'hello')
        with probe.rt.directory(None, image) as folder:
            digest = probe.rt.stock_digest(folder)
        manifest = self.put('skills/.bundled_manifest', f'x:{digest}'.encode())
        def capture():
            return probe.acquire(self.home, 'id', 'demo', {}, gateway='1.0.8')['skills'][0]
        with patch.object(probe, 'IMAGE_SKILLS', image.parent.parent, create=True), \
                patch.object(probe, '_effective', return_value=({'memory': {}}, set())):
            row = capture()
            self.assertEqual(row.get('baseline_sha256'), ps.package_digest(row))
            manifest.write_bytes(b'x:unknown')
            self.assertNotIn('baseline_sha256', capture())
            manifest.write_text(f'x:{digest}')
            self.put('skills/cat/x/extra', b'local')
            self.assertNotIn('baseline_sha256', capture())

    def test_tbo_requires_verified_delivery_and_full_content(self):
        import persona_capture as pc
        import starter
        import starter_copy
        role = 'universal-system-architect'
        files = starter.resolve(ROOT, role)
        receipt = 'complete:' + '1' * 32 + ':' + role + ':' + starter_copy.bundle_digest(files)
        name = 'tbo-workspace-manager'
        for path, text in files.items():
            if path.startswith('skills/' + name + '/'):
                self.put(path, text.encode())
        config = dict(namespace='demo', installation_id='id', starter_role=role,
                      image='docker.io/nousresearch/hermes-agent:v1.0.8@sha256:' + 'a' * 64)
        def kube(c, *args, data, timeout):
            self.assertNotIn('tbo-', ' '.join(args))
            self.assertLess(len(' '.join(args)), 1024)
            _, argv, _ = json.loads(data[8:])
            self.assertEqual(argv[-1], '1.0.8')
            doc = probe.acquire(self.home, 'id', 'demo', json.loads(argv[-2]), gateway=argv[-1])
            return ps.encode_snapshot(doc).decode()
        app = SimpleNamespace(kube=kube, InputError=ValueError, require=self.assertTrue)
        ns = ['uid', 'id', 'Active', receipt]
        with patch.object(pc.skill_live, 'identity', return_value=(ns, [], 'uid')), \
                patch.object(probe, '_effective', return_value=({'memory': {}}, set())):
            row, = pc.capture(app, ROOT, config)['skills']
            self.assertEqual(row.get('baseline_sha256'), ps.package_digest(row))
            ns[3] = 'complete:none'
            self.assertNotIn('baseline_sha256', pc.capture(app, ROOT, config)['skills'][0])
            ns[3] = receipt
            self.put('skills/' + name + '/SKILL.md', b'edited')
            self.assertNotIn('baseline_sha256', pc.capture(app, ROOT, config)['skills'][0])

    def test_usage_projection(self):
        self.put('skills/x/SKILL.md', b'body')
        self.put('skills/.usage.json', b'{"x":{"use_count":2,"view_count":3,"patch_count":1,"secret":"private",'
                 b'"last_viewed_at":"2024-01-02T03:04:05+01:00"}}')
        row, = self.acquire()['skills']
        self.assertEqual(row['stats'], dict(use_count=2, view_count=3, patch_count=1,
                                            last_viewed='2024-01-02T02:04:05Z'))

    def test_incomplete_catalog_directory_is_not_treated_as_a_backup(self):
        self.put('skills/tbo-one/support')
        row, = self.acquire()['skills']
        self.assertEqual(row['path'], 'tbo-one')
        self.assertEqual(ps.package_status(row), 'blocked')
        self.assertNotIn('private', str(row))

    def test_unsafe_policy_input_skips_native_reader(self):
        (self.home / 'config.yaml').symlink_to(self.put('profiles/other/config.yaml'))
        with patch.object(probe.rt, 'disabled_names', side_effect=AssertionError), probe.rt.directory(None, self.home) as root:
            self.assertIsNone(probe._policy(root))

    def test_mixed_profiles_module_refused_before_native_imports(self):
        import persona_writer as writer
        path = 'hermes_cli/profiles_run_elsewhere.py'
        for build, other in (('1.0.8', '1.1.1'), ('1.1.1', '1.0.8'), ('1.1.2', '1.0.8')):
            observed = dict(writer._NATIVE_MODULES[build])
            observed[path] = writer._NATIVE_MODULES[other][path]
            flags = SimpleNamespace(isolated=True, no_site=True)
            runtime = SimpleNamespace(flags=flags, dont_write_bytecode=True, path=[], version_info=sys.version_info)
            with self.subTest(build=build), patch.object(probe, 'sys', runtime), \
                    patch.object(Path, 'read_bytes', lambda p: observed[str(p.relative_to('/opt/hermes'))]), \
                    patch.object(probe, 'hashlib', SimpleNamespace(sha256=lambda digest: SimpleNamespace(hexdigest=lambda: digest))), \
                    patch('builtins.__import__', side_effect=AssertionError('premature import')):
                self.assertIsNone(probe._native_config(self.home, build))
                self.assertEqual(runtime.path, [])
                self.assertEqual(probe._NATIVE_HASHES[build][path], writer._NATIVE_MODULES[build][path])

    @unittest.skipUnless((native_fixture.ROOT / 'install-stamp.json').exists(), 'requires trusted Hermes image')
    def test_native_gateway_in_isolated_home(self):
        import persona_capture as pc
        import persona_import as planning
        self.put('policy/config.yaml', b'{"skills":{"write_approval":true}}')
        self.put('skills/example/SKILL.md', b'hello')
        env = dict(HOME=str(self.home), HERMES_HOME=str(self.home), TMPDIR=str(self.home),
                   HERMES_MANAGED_DIR=str(self.home / 'policy'), FIXTURE='privatevalue', PATH='/usr/bin:/bin')
        code = native_fixture.native_source(pc._program())
        code = code.replace("'/opt/data'", repr(str(self.home))).replace('rt.drop_privileges()', 'pass')
        stamp = json.loads((native_fixture.ROOT / 'install-stamp.json').read_text())
        build = stamp['displayVersion']
        self.assertIn(build, ('1.0.8', '1.1.1', '1.1.2'))
        def capture(source=code, requested=build):
            return subprocess.run([sys.executable, '-I', '-S', '-B', '-', 'id', 'demo', '{}', requested],
                                  input=source.encode(), env=env, cwd=self.home, capture_output=True, timeout=15)
        doc = ps.decode_snapshot(capture().stdout)
        self.assertTrue(set(ps.MEMORY_LIMITS) <= doc['capabilities'].keys(),
                        'Native settings unavailable: check Hermes build and policy qualification')
        self.assertEqual([doc['capabilities'][k] for k in ps.MEMORY_LIMITS], [1375, 2200])
        self.assertIs(doc['skills'][0]['enabled'], True)
        other = '1.0.8' if build == '1.1.1' else '1.1.1'
        def reported(version, dirty=False):
            record = SimpleNamespace(display_version=version, dirty=dirty, commit=stamp['commit'])
            return code.replace('version = get_version_info()', f'version = types.SimpleNamespace(**{vars(record)!r})')
        for reason, source, requested in (
                ('wrong request', code, other),
                ('wrong version', reported(other), build),
                ('dirty build', reported(build, dirty=True), build),
                ('unknown cleanliness', reported(build, dirty=None), build),
                ('wrong commit', code.replace(stamp['commit'], '0' * 40), build),
                ('wrong hash', code.replace(probe._NATIVE_HASHES[build]['hermes_cli/config.py'], '0' * 64), build)):
            with self.subTest(reason=reason):
                untrusted = ps.decode_snapshot(capture(source, requested).stdout)
                self.assertIsNone(untrusted['skills'][0]['enabled'])
                self.assertTrue(set(ps.MEMORY_LIMITS).isdisjoint(untrusted['capabilities']))
        incoming = ps.new_snapshot('source', components=[ps.file_record(p, b'hello') for p in ps.COMPONENTS])
        choices = planning.proposals(incoming, doc, SimpleNamespace(states={}), clone=False)
        self.assertEqual([row.action for row in choices], ['Import', 'Import', 'Import'])
        self.put('policy/config.yaml', b'memory: {memory_char_limit: 123}\nskills: {disabled: [example]}')
        doc = ps.decode_snapshot(capture().stdout)
        self.assertEqual(doc['capabilities']['memory_char_limit'], 123)
        self.assertIs(doc['skills'][0]['enabled'], False)
        self.put('policy/config.yaml', b'{}')
        self.put('config.yaml', b'toolsets: ["${FIXTURE}"]\nskills: {disabled: [example]}\n'
                 b'mcp_servers: {demo: {tools: ["${FIXTURE}"], command: test}}\n')
        doc = ps.decode_snapshot(capture().stdout)
        self.assertIs(doc['skills'][0]['enabled'], False)
        self.assertNotIn('privatevalue', str(doc))
        self.assertFalse((self.home / 'backups').exists())
        for event in ('socket.connect', 'subprocess.Popen', 'os.mkdir'):
            self.assertNotEqual(capture(code.replace('response = ps.encode_snapshot(doc)',
                                                     f'sys.audit({event!r}); response = ps.encode_snapshot(doc)')).returncode, 0)

    def test_only_exact_native_image_pins_forward_a_build(self):
        import persona_capture as pc
        image = 'docker.io/nousresearch/hermes-agent:v1.1.1@sha256:' + 'b' * 64
        app = SimpleNamespace(InputError=ValueError)
        response = ps.encode_snapshot(ps.new_snapshot('demo')).decode()
        with patch.object(pc.skill_live, 'identity', return_value='same'), \
                patch.object(pc, 'gateway', return_value=response) as send:
            for candidate, expected in (
                    (image, '1.1.1'), (image.replace('1.1.1', '1.0.8'), '1.0.8'),
                    (image.replace('1.1.1', '1.1.2'), '1.1.2'),
                    (image.replace('1.1.1', '1.1.3'), 'unsupported'),
                    (image.replace('docker.io', 'registry'), 'unsupported'),
                    (image.replace(':v', ':'), 'unsupported'), (image[:-1], 'unsupported'),
                    (image.split('@')[0], 'unsupported'), (image + '\n', 'unsupported')):
                with self.subTest(candidate=candidate):
                    pc.capture(app, ROOT, dict(namespace='demo', installation_id='id', image=candidate))
                    self.assertEqual(send.call_args.args[-1], expected)

    def test_isolated_transport(self):
        import persona_capture as pc
        self.put('SOUL.md', b'private')
        self.put('skills/x/SKILL.md', b'hello')
        config = dict(namespace='demo', installation_id='id', image='registry/foo:v1.2.3@sha256:' + 'a' * 64)
        fixture = self.home

        class Fake:
            class InputError(Exception):
                pass

            def kube(app, c, *args, data, timeout):
                self.assertEqual(args[:6], ('exec', '-i', 'deployment/gateway', '-c', 'gateway', '--'))
                self.assertFalse('sentinel-note-123' in str(args) + data)
                self.assertIn('rt.drop_privileges()', data)
                # Only test the bundled code against a disposable directory.
                from skill_transport import frame
                source, argv, body = json.loads(data[8:])
                source = source.replace("'/opt/data'", repr(str(fixture))).replace('rt.drop_privileges()', 'pass')
                data = frame(source, argv, body)
                self.assertEqual(argv[-1], 'unsupported')
                self.assertNotIn("'/opt/data'", data)
                return subprocess.run([sys.executable, *args[7:]], input=data, text=True, capture_output=True,
                                      cwd=fixture, env=dict(HOME=str(fixture), HERMES_HOME=str(fixture)),
                                      timeout=timeout, check=True).stdout

        with patch.object(pc.skill_live, 'identity', return_value='same') as identity:
            doc = pc.capture(Fake(), ROOT, config, note='sentinel-note-123')
            self.assertEqual(identity.call_count, 2)
            self.assertEqual(doc['components'][0]['text'], 'private')
            self.assertIsNone(doc['skills'][0]['enabled'])
            self.assertEqual(doc['note'], 'sentinel-note-123')
            self.assertEqual(doc['capabilities']['hermes_version'], '1.2.3')
            with patch.object(Fake, 'kube', return_value='private broken response'):
                with self.assertRaises(Fake.InputError) as caught:
                    pc.capture(Fake(), ROOT, config)
                self.assertNotIn('private', str(caught.exception))
            identity.side_effect = ['same', 'changed']
            with patch.object(Fake, 'kube', return_value=ps.encode_snapshot(doc).decode()):
                with self.assertRaises(Fake.InputError):
                    pc.capture(Fake(), ROOT, config)
