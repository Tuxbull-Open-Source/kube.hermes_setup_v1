"""Import selection and confirmation with synthetic personas only."""
import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from test_persona_snapshot import ps
import installer
import persona_import as pi


def package(path='demo', text='example', source='Custom', enabled=True):
    marker = '---\nname: ' + path.split('/')[-1] + '\n---\n' + text
    return dict(path=path, source=source, enabled=enabled, files=[ps.file_record('SKILL.md', marker.encode())], omissions=[])


def snapshot(*packages, soul=None):
    files = [ps.file_record('SOUL.md', soul.encode())] if soul is not None else []
    return ps.new_snapshot('demo', components=files, skills=packages)


def view(*packages):
    return SimpleNamespace(entries={}, states={s['path']: 'Installed' for s in packages},
                           locks={s['path']: False for s in packages}, staged=False,
                           target=('ns', 'deployment', 'volume'))


class Selection(unittest.TestCase):
    def test_registered_hub_only_allows_noop(self):
        for clone in (False, True):
            for enabled in (False, True):
                with self.subTest(clone=clone, enabled=enabled):
                    old = dict(package('tools/hub', source='Hub', enabled=enabled), origin='example/hub')
                    before = snapshot(old)
                    same, = pi.proposals(snapshot(old), before, view(old), clone=clone)
                    self.assertEqual((same.action, same.default), ('Skip', 'Skip'))
                    incoming = snapshot(dict(old, enabled=not enabled), package('eligible'))
                    rows = pi.proposals(incoming, before, view(old), clone=clone)
                    self.assertEqual((rows[0].action, rows[0].default), ('Blocked', 'Blocked'))
                    request = pi.request_for(incoming, before, rows, handover=False)
                    self.assertEqual(request['skills'], ['eligible'])
                    self.assertEqual(request['activation'], {'eligible': True})

    def test_hidden_package_files_block_writes_but_not_eligible_siblings(self):
        for clone in (False, True):
            for side, path in [('new', '.gitignore'), ('incoming', 'docs/.note'),
                               ('destination', 'docs/.private/info'), ('activation', '.gitignore')]:
                with self.subTest(clone=clone, side=side):
                    item, old = package(), package(enabled=False)
                    hidden = ps.file_record(path, b'example')
                    if side != 'destination':
                        item['files'].append(hidden)
                    if side in ('destination', 'activation'):
                        old['files'].append(hidden)
                    existing = [] if side == 'new' else [old]
                    eligible = package('eligible')
                    eligible['files'].append(ps.file_record('docs/file.v1.md', b'safe'))
                    eligible['omissions'].append(dict(path='.cache', reason='cache'))
                    incoming, before = snapshot(item, eligible), snapshot(*existing)
                    rows = pi.proposals(incoming, before, view(*existing), clone=clone)
                    self.assertEqual((rows[0].action, rows[0].default), ('Blocked', 'Blocked'))
                    request = pi.request_for(incoming, before, rows, handover=False)
                    self.assertEqual(request['skills'], ['eligible'])
                    self.assertEqual(request['activation'], {'eligible': True})

    def test_select_only_eligible_skills(self):
        previous = package('demo', 'original')
        src = snapshot(package(), package('other'), package('unknown', enabled=None),
                       package('third/hub', source='Hub'), package('old', source='Stock'))
        dest = snapshot(previous, package('target-only'))
        inventory = view(previous)
        plan = pi.proposals(src, dest, inventory, clone=False)
        self.assertEqual([(r.path, r.action) for r in plan], [('demo', 'Review'), ('other', 'Import'),
                          ('unknown', 'Blocked'), ('third/hub', 'As Custom?'), ('old', 'Blocked')])
        inventory.locks['demo'] = True
        self.assertEqual(pi.proposals(src, dest, inventory, clone=True)[0].action, 'Blocked')

    def test_unmodified_reference_does_not_replace_destination(self):
        item = package('tbo-one', source='TBO')
        item['baseline_sha256'] = ps.package_digest(item)
        old = package('tbo-one', 'newer', source='TBO')
        model = view(old)
        model.entries['tbo-one'] = True
        row, = pi.proposals(snapshot(item), snapshot(old), model, clone=False)
        self.assertEqual(row.action, 'Keep')
        self.assertEqual(row.default, 'Review')

    def test_path_shape_collision_blocked_before_shutdown(self):
        for first, second in [('docs', 'docs/manual.md'), ('docs/manual.md', 'docs')]:
            source, old = package(), package()
            source['files'].append(ps.file_record(first, b'new'))
            old['files'].append(ps.file_record(second, b'old'))
            row, = pi.proposals(snapshot(source), snapshot(old), view(old), clone=False)
            self.assertEqual(row.action, 'Blocked')

    def test_collision_and_activation_only(self):
        previous = package(enabled=False)
        dest = snapshot(previous)
        row, = pi.proposals(snapshot(package()), dest, view(previous), clone=False)
        self.assertEqual(row.action, 'Activate')
        req = pi.request_for(snapshot(package()), dest, [row], handover=False)
        self.assertEqual(req['activation'], {'demo': True})
        self.assertEqual(req['skills'], [])
        for p in (package('tools/demo'), package('demo/sub'), package('demo', source='Hub')):
            with self.subTest(path=p['path']):
                row, = pi.proposals(snapshot(p), dest, view(previous), clone=False)
                self.assertEqual(row.action, 'Blocked')

    def test_memory_user_limit_and_clone(self):
        user = ps.file_record('memories/USER.md', b'abc')
        incoming = ps.new_snapshot('demo', components=[user])
        before = snapshot()
        before['capabilities'] = {'user_char_limit': 2}
        self.assertEqual(pi.proposals(incoming, before, view(), clone=False)[0].action, 'Blocked')
        before['capabilities']['user_char_limit'] = 3
        self.assertEqual(pi.proposals(incoming, before, view(), clone=True)[0].action, 'Skip')
        self.assertEqual(pi.proposals(incoming, before, view(), clone=False)[0].action, 'Import')

    def test_import_never_proceeds_on_stale_snapshot_or_changed_target(self):
        for scenario in ('snapshot', 'identity', 'cancel', 'verified'):
            with self.subTest(scenario=scenario):
                previous = snapshot(soul='baseline')
                incoming = snapshot(package())
                v = view()
                target = v.target if scenario != 'identity' else ('replaced', 'deployment', 'volume')
                config = {'context': 'default', 'namespace': 'demo'}
                keys = 'm\np\n' + ('wrong' if scenario == 'cancel' else 'demo') + '\n'
                with patch.object(pi.journal, 'pending', return_value=None), \
                     patch.object(pi, 'inventory', return_value=v), \
                     patch.object(pi, 'identity', side_effect=[v.target, target]), \
                     patch.object(pi, 'capture', return_value=previous), \
                     patch.object(pi, 'protect', return_value='saved.json'), \
                     patch.object(pi.journal, 'bind', side_effect=[{'id': 1}, {'id': 2 if scenario == 'snapshot' else 1}]), \
                     patch.object(pi, 'apply') as apply, patch('sys.stdin', io.StringIO(keys)), \
                     contextlib.redirect_stdout(io.StringIO()):
                    if scenario in ('snapshot', 'identity'):
                        with self.assertRaises(installer.InputError):
                            pi.review(installer, None, None, config, incoming)
                    else:
                        pi.review(installer, None, None, config, incoming)
                    self.assertEqual(apply.call_count, int(scenario == 'verified'))

    def test_existing_handover_not_selected_for_overwrite(self):
        before = snapshot()
        before['capabilities'] = {'handover_present': True}
        with patch('sys.stdin', io.StringIO('h\np\n')), contextlib.redirect_stdout(io.StringIO()) as out:
            request = pi._select([], snapshot(), before)
        self.assertIsNone(request['handover'])
        self.assertIn('already exists', out.getvalue())

    def test_no_write_on_cancel(self):
        output = io.StringIO()
        with patch.object(pi.journal, 'pending', return_value=None), \
             patch.object(pi, 'inventory', return_value=view()), patch.object(pi, 'capture', return_value=snapshot()), \
             patch.object(pi, 'identity', return_value=view().target), \
             patch.object(pi, 'protect') as protect, patch.object(pi, 'apply') as apply, \
             patch('sys.stdin', io.StringIO('m\nq\n')), contextlib.redirect_stdout(output):
            pi.review(installer, None, None, {'namespace': 'demo', 'context': 'default'}, snapshot(soul='secret-sentinel'))
        self.assertNotIn('secret-sentinel', output.getvalue())
        protect.assert_not_called()
        apply.assert_not_called()
