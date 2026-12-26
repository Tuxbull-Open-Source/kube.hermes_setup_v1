"""MS7-29 / MS8-01: real curses interaction with disposable local stores."""
import shutil
import stat
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which('tmux'), 'requires tmux for a real PTY and screen capture')
class PersonaSession(unittest.TestCase):
    line = False

    def setUp(self):
        from tui_driver import Terminal
        self.ui = Terminal(Path(__file__).with_name('persona_fixture.py'))
        self.addCleanup(self.ui.close)
        if self.line:
            self.ui.env['PERSONA_FIXTURE_LINE'] = '1'
        self.ui.start(cols=200 if self.line else 120)
        screen = self.ui.wait('TBO PERSONA MANAGER', '16 snapshots', 'Offline', '> Setup   lab-01', 'Filter: All')
        self.assertNotIn('E Export', screen)
        self.assertNotIn('synthetic body', screen)
        self.home, = self.ui.root.glob('persona-*')
        self.setup = self.home / 'installer/personas'
        self.other = self.home / '.local/share/hermes-personas'
        self.before = self.inventory()

    def inventory(self):
        files = {}
        for folder in (self.setup, self.other):
            self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
            for path in folder.iterdir():
                info = path.lstat()
                self.assertTrue(stat.S_ISREG(info.st_mode))
                self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
                files[path] = (path.read_bytes(), info.st_ino, info.st_ctime_ns)
        return files

    def quit(self):
        self.ui.keys('q')
        self.ui.exited('closed')


class PersonaLine(PersonaSession):
    line = True

    def test_line_inspect_filter_and_cancel(self):
        ui = self.ui
        ui.keys('f', 'Enter', 'j', 'Enter', 'Enter')
        ui.wait('Read-only export evidence | lab-02', 'Filter: Setup')
        ui.keys('b', 'Enter', 'Space', 'Enter')
        ui.wait('Actions > Setup/persona-lab-02', '> [V] Inspect')
        ui.keys('Space', 'Enter', 'Space', 'Enter', 'x', 'Enter')
        ui.wait('Permanently delete? Type Setup/persona-lab-02')
        ui.keys('Enter')
        ui.wait('Cancelled.', '> Setup   lab-02', 'Filter: Setup')
        self.assertEqual(self.before, self.inventory())
        ui.keys('q', 'Enter')
        ui.exited('closed')


class PersonaTerminal(PersonaSession):
    def test_matching_order_key_and_action_panel(self):
        ui = self.ui
        ui.resize(114, 21)
        ui.wait('O Sort', 'TARGET', 'INVENTORY', 'EXPORTED UTC', 'ACTIONS', 'STATUS', rows=21)
        ui.keys('Down', 'o')
        ui.wait('Order: Namespace', '> Setup   lab-02')
        ui.keys('Space')
        ui.wait('Inspection', 'Storage', '> V Details', 'Setup/persona-lab-02')
        ui.keys('Escape')
        ui.wait('Order: Namespace', '> Setup   lab-02')
        self.assertEqual(self.before, self.inventory())
        self.quit()

    def test_resize_preserves_filtered_selection(self):
        ui = self.ui
        ui.keys('f')
        ui.wait('Filter: Setup')
        ui.keys('/', 'LAB', 'Enter')
        ui.wait('Search: lab')
        ui.keys('End')
        ui.wait('> Setup   lab-15', '15/15')
        ui.resize(22, 5)
        ui.wait('Resize', rows=5)
        ui.resize(80, 12)
        ui.wait('> Setup   lab-15', '15/15', 'Filter: Setup', 'Search: lab', rows=12)
        ui.keys('Home')
        page = ui.wait('> Setup   lab-01', '1/15')
        room = page.count('Setup   lab-')
        self.assertLess(room, 15)
        ui.keys('PageDown')
        ui.wait(f'> Setup   lab-{room+1:02}', f'{room+1}/15')
        ui.keys('PageUp')
        ui.wait('> Setup   lab-01', '1/15')
        ui.keys('f')
        ui.wait('Filter: Global', '> Global  lab-16', '1/1')
        ui.keys('/', 'absent', 'Enter')
        ui.wait('No snapshots in this view', '0/0')
        ui.keys('Escape')
        ui.wait('Filter: All', '1/16')
        self.assertEqual(self.before, self.inventory())
        self.quit()

    def test_copy_from_search_keeps_source_selected(self):
        ui = self.ui
        ui.keys('/', 'lab-16', 'Enter')
        ui.wait('1/1', '> Global  lab-16')
        ui.keys('Space')
        ui.wait('TBO PERSONA MANAGER / ACTIONS', 'Global/', 'C Copy to Setup')
        ui.keys('C')
        ui.wait('17 snapshots', '> Global  lab-16', 'Search: lab-16', '2/2')
        source, = self.other.iterdir()
        after = self.inventory()
        copy, inode, _ = after.pop(self.setup / source.name)
        self.assertEqual(self.before, after)
        self.assertEqual(copy, source.read_bytes())
        self.assertNotEqual(inode, source.stat().st_ino)
        self.quit()

    def test_inspect_and_return_to_search(self):
        ui = self.ui
        ui.keys('f')
        ui.wait('Filter: Setup')
        ui.keys('/', 'training', 'Enter')
        ui.wait('Search: training')
        ui.keys('Down', 'Enter')
        summary = ui.wait('Read-only export evidence | lab-02', 'SHA-256 OK', 'Skills: 1')
        self.assertNotIn('synthetic body', summary)
        ui.keys('s')
        ui.wait('Exported skills', 'tools/example', 'Order: Name')
        ui.keys('f')
        ui.wait('Filter: Stock', 'No matches')
        ui.keys('fffo')
        ui.wait('Filter: Custom', 'Order: Source', '> tools/example')
        ui.keys('Enter')
        ui.wait('Skills > tools/example', '> SKILL.md', 'Enabled: True')
        ui.keys('Enter')
        ui.wait('Private |', 'synthetic skill text')
        ui.keys('b', 'b')
        ui.wait('Filter: Custom', 'Order: Source', '> tools/example')
        ui.keys('b', 'm')
        ui.wait('Personality, profile and memory', '> SOUL.md', 'USER.md Missing')
        ui.keys('Enter')
        ui.wait('Private | Persona > Memory > SOUL.md', 'synthetic body lab-02')
        ui.resize(28, 8)
        ui.wait('Resize to 32 x 6')
        ui.resize(100, 24)
        ui.wait('synthetic body lab-02', rows=24)
        ui.keys('b', 'b', 'd')
        ui.wait('Source capabilities at export', 'mcp: Unknown', 'Not requirements')
        ui.keys('q')
        ui.wait('> Setup   lab-02', 'Filter: Setup', 'Search: training', '2/15')
        ui.keys('Escape')
        ui.wait('Filter: All', '2/16', '> Setup   lab-02')
        self.assertEqual(self.before, self.inventory())
        self.quit()

    def test_actions_require_explicit_keys_and_can_be_dismissed(self):
        ui = self.ui
        for back in ('Escape', 'B', 'Q'):
            ui.keys('Space')
            menu = ui.wait('TBO PERSONA MANAGER / ACTIONS', 'Setup/', '> V Details', 'C Copy to Global')
            self.assertNotIn('Import preview', menu)
            self.assertNotIn('current agent', menu)
            ui.keys('Down', 'Down')
            ui.wait('> C Copy', 'C Copy to Global')
            ui.keys('Space', 'Space', 'Enter', 'Down')
            ui.wait('> X Delete', 'X Delete')
            ui.keys('Space', 'Space', 'Enter', back)
            ui.wait('TBO PERSONA MANAGER', '> Setup   lab-01')
            self.assertEqual(self.before, self.inventory())
        ui.keys('Space')
        ui.wait('> V Details')
        ui.keys('Enter')
        ui.wait('Read-only export evidence | lab-01')
        ui.keys('q')
        ui.wait('TBO PERSONA MANAGER')
        self.assertEqual(self.before, self.inventory())
        self.quit()

    def test_diff_navigation_and_cancel(self):
        ui = self.ui
        ui.keys('Space')
        ui.wait('> V Details')
        ui.keys('Down', 'Enter')
        ui.wait('Compare Setup/', '> Setup/persona-lab-02')
        ui.keys('End')
        ui.wait('> Global/persona-lab-16')
        ui.keys('Enter')
        ui.wait('First snapshot (lab-01) -> Second snapshot (lab-16)', '> Modified SOUL.md')
        ui.keys('f')
        ui.wait('Filter: All', 'Identical skills/tools/example/SKILL.md')
        ui.keys('Enter')
        ui.wait('Private |', '--- First/SOUL.md', '+++ Second/SOUL.md',
                '-synthetic body lab-01', '+synthetic body lab-16')
        ui.keys('Escape')
        ui.wait('Filter: All', '> Modified SOUL.md')
        ui.keys('b')
        ui.wait('TBO PERSONA MANAGER', '> Setup   lab-01')
        ui.keys('Space')
        ui.wait('TBO PERSONA MANAGER / ACTIONS', 'Setup/')
        ui.keys('o')
        ui.wait('Compare Setup/')
        ui.keys('q')
        ui.wait('TBO PERSONA MANAGER', '> Setup   lab-01')
        self.assertEqual(self.before, self.inventory())
        self.quit()

    def test_copy_collision_and_store_specific_deletion(self):
        ui = self.ui
        source = min(self.setup.iterdir())
        dest = self.other / source.name
        ui.keys('Space')
        ui.wait('TBO PERSONA MANAGER / ACTIONS', 'Setup/' + source.name)
        ui.keys('C')
        ui.wait('17 snapshots', '> Setup   lab-01', 'Global  lab-01')
        copied = self.inventory()
        original = copied.copy()
        self.assertEqual(original.pop(dest)[0], source.read_bytes())
        self.assertEqual(original, self.before)
        ui.keys('Space')
        ui.wait('TBO PERSONA MANAGER / ACTIONS', 'Setup/')
        ui.keys('C')
        ui.wait('17 snapshots', '> Setup   lab-01')
        self.assertEqual(copied, self.inventory())
        for store in ('Global', 'Setup'):
            ui.keys('Space')
            ui.wait('TBO PERSONA MANAGER / ACTIONS', 'Setup/')
            ui.keys('X')
            ui.wait('Permanently delete? Type Setup/' + source.name)
            ui.keys(store + '/' + source.name, 'Enter')
            if store == 'Global':
                ui.wait('17 snapshots', '> Setup   lab-01')
                self.assertEqual(copied, self.inventory())
        screen = ui.wait('16 snapshots', '> Setup   lab-02', 'Global  lab-01')
        self.assertNotIn('Setup   lab-01', screen)
        del copied[source]
        self.assertEqual(copied, self.inventory())
        self.quit()

    def test_changed_selection_refused_at_delete_confirmation(self):
        ui = self.ui
        source = min(self.setup.iterdir())
        ui.keys('Space')
        ui.wait('TBO PERSONA MANAGER / ACTIONS', 'Setup/' + source.name)
        ui.keys('X')
        ui.wait('Permanently delete? Type Setup/' + source.name)
        source.write_bytes(max(self.setup.iterdir()).read_bytes())
        changed = self.inventory()
        ui.keys('Setup/' + source.name, 'Enter')
        ui.wait('16 snapshots', '> Setup   lab-15')
        self.assertEqual(changed, self.inventory())
        self.quit()
