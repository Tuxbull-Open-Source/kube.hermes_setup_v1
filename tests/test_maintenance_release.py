import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
import installer


class Releases(unittest.TestCase):
    def test_grouped_commands_and_legacy_aliases_dispatch_without_config(self):
        import maintenance

        for check, switch in ((['release', 'check'], ['release', 'switch']),
                              (['check-release'], ['switch-release'])):
            with self.subTest(check=check), patch('maintenance_release.check_release', return_value=0) as run:
                self.assertEqual(maintenance.main([*check, '--config', '/missing/config']), 0)
                run.assert_called_once_with(installer, maintenance.ROOT)
            for options, tag in (([], None), (['--release', 'v0.4.2'], 'v0.4.2')):
                with self.subTest(switch=switch, tag=tag), patch('maintenance_release.switch_release', return_value=0) as run:
                    self.assertEqual(maintenance.main(['--config', '/missing/config', *switch, *options]), 0)
                    run.assert_called_once_with(installer, maintenance.ROOT, tag)

    def test_all_newer_notes_numeric_order_and_verified_remote(self):
        import maintenance_release as m
        def git(root, *args):
            return {('rev-parse','HEAD'): 'a'*40, ('describe','--tags','--exact-match'): 'v0.2.0',
                    ('status','--porcelain'): ' M README.md', ('remote',): 'upstream',
                    ('remote','get-url','upstream'): 'https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1.git'}[args]
        releases = [{'tag_name': t, 'body': t+' notes', 'draft': False, 'prerelease': False} for t in ['v0.10.0','v0.3.0','v0.1.0']]
        out = io.StringIO()
        with patch.object(m, 'git', git), patch.object(m, 'releases', return_value=releases), contextlib.redirect_stdout(out):
            self.assertEqual(m.check_release(installer, Path('.')), 0)
        text = out.getvalue()
        self.assertLess(text.index('v0.3.0 notes'), text.index('v0.10.0 notes'))
        self.assertIn('bash maintenance.sh release switch', text)
        self.assertIn('Preserve', text)
        self.assertNotIn('v0.1.0 notes', text)

    def test_switch_published_exact_tag_and_preserve_local_work(self):
        import subprocess
        import tempfile

        import maintenance_release as m
        with tempfile.TemporaryDirectory() as d:
            repo, target = Path(d)/'repo', Path(d)/'checkout'
            def run(*cmd):
                return subprocess.check_output(['git', *map(str,cmd)],text=True,stderr=subprocess.DEVNULL).strip()
            run('init',repo)
            def source(*args): return run('-C',repo,*args)
            tags = ['v0.3.6','v0.4.0-rc.1','v0.4.0-rc.2']
            for tag in tags:
                source('-c','user.name=Test','-c','user.email=test@example.org','commit','--allow-empty','-m',tag)
                source('tag',tag)
            run('clone',repo,target)
            run('-C',target,'switch','--detach',tags[0])
            listing = [{'tag_name':t,'draft':False,'prerelease':'-rc.' in t} for t in tags]
            with patch.object(m,'verified_remote',return_value='origin'), patch.object(m,'releases',return_value=listing):
                m.switch_release(installer,target,tags[1])
                self.assertEqual(run('-C',target,'rev-parse','HEAD'),source('rev-parse',tags[1]))
                (target/'operator-file').touch()
                with self.assertRaises(installer.InputError): m.switch_release(installer,target,tags[2])
                with self.assertRaises(installer.InputError): m.switch_release(installer,target,'main')
                self.assertEqual(run('-C',target,'rev-parse','HEAD'),source('rev-parse',tags[1]))
                with contextlib.redirect_stdout(io.StringIO()) as out: m.check_release(installer,target)
                self.assertIn(tags[2],out.getvalue())

    def test_git_inspection_disables_optional_index_writes(self):
        import maintenance_release as m
        with patch.object(m.subprocess, 'run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = ''
            m.git(Path('.'), 'status', '--porcelain')
        self.assertIn('--no-optional-locks', run.call_args.args[0])

    def test_release_pages_are_complete_and_closed(self):
        import json
        from unittest.mock import Mock

        import maintenance_release as m
        batches = [[{'tag_name': 'v0.3.0'}]*100, [{'tag_name': 'v0.4.0'}]]
        connections = []
        for batch in batches:
            conn = Mock()
            conn.getresponse.return_value.status = 200
            conn.getresponse.return_value.read.return_value = json.dumps(batch).encode()
            connections.append(conn)
        with patch.object(m.http.client, 'HTTPSConnection', side_effect=connections):
            result = m.releases(installer)
        self.assertEqual(len(result), 101)
        self.assertIn('page=2', connections[1].request.call_args.args[1])
        for conn in connections:
            conn.close.assert_called_once()

    def test_malformed_release_entry_fails_closed(self):
        from unittest.mock import Mock

        import maintenance_release as m
        conn = Mock()
        conn.getresponse.return_value.status = 200
        conn.getresponse.return_value.read.return_value = b'[null]'
        with patch.object(m.http.client, 'HTTPSConnection', return_value=conn), self.assertRaises(installer.InputError):
            m.releases(installer)
        conn.close.assert_called_once()

    def test_unverified_remote_blocks_release_hints(self):
        import maintenance_release as m
        def git(root, *args):
            return {('rev-parse', 'HEAD'): 'a'*40, ('describe', '--tags', '--exact-match'): 'v0.2.0',
                    ('status', '--porcelain'): '', ('remote',): 'origin',
                    ('remote', 'get-url', 'origin'): 'https://github.com.evil.example/'+m.REPO+'.git'}[args]
        with patch.object(m, 'git', git), patch.object(m, 'releases') as releases, contextlib.redirect_stdout(io.StringIO()), self.assertRaises(installer.InputError):
            m.check_release(installer, Path('.'))
        releases.assert_not_called()

    def test_unknown_version_cannot_claim_current(self):
        import maintenance_release as m
        with patch.object(m, 'git', return_value='unknown'), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.check_release(installer, Path('.')), 1)
        self.assertNotIn('up to date', out.getvalue())
