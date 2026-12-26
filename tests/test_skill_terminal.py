"""Exercise the real curses loop; no terminal required on the test runner."""
import shutil
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which('tmux'), 'requires tmux for a real PTY and screen capture')
class SkillTerminal(unittest.TestCase):
    def setUp(self):
        from tui_driver import Terminal
        self.ui = Terminal(Path(__file__).with_name('skill_fixture.py'))
        self.addCleanup(self.ui.close)
        self.ui.start()
        self.ui.wait('TBO SKILL MANAGER', 'offline-demo', '0 pending')

    def select(self, text):
        self.ui.keys('/', text, 'Enter')
        self.ui.wait('1/1', text)

    def test_resize_and_filter(self):
        ui = self.ui
        self.select('installer-testing')
        ui.resize(60, 12)
        ui.wait('Resize to 62 x 13')
        for cols, rows in [(62, 20), (80, 24), (100, 30), (120, 35), (160, 40), (200, 50), (240, 60)]:
            with self.subTest(cols=cols):
                ui.resize(cols, rows)
                # tmux can resize its grid before curses handles SIGWINCH.
                # Wait for the footer in the last row, not just the new grid size.
                screen = ui.wait('TBO SKILL MANAGER', 'Filter: All', 'tbo-installer-testing',
                                 footer='Q Quit', rows=rows)
                self.assertIn('Available', screen)
        ui.keys('Escape')
        ui.wait('locked-demo')
        ui.keys('ffffff')
        ui.wait('Filter: Modified', 'tbo-workspace-git')
        ui.keys('ooo')
        ui.wait('Most used', 'Filter: Modified')
        ui.keys('Escape')
        ui.wait('Filter: All')

    def test_details_files_diff(self):
        self.select('workspace-git')
        ui = self.ui
        ui.keys('Enter')
        ui.wait('Skill: tbo-workspace-git', 'Modified')
        ui.keys('PageDown')
        ui.wait('Installed vs reference: Different', 'Reference vs baseline: Identical')
        ui.keys('f')
        ui.wait('Differences only', 'handover.md', 'SKILL.md')
        ui.keys('Enter')
        ui.wait('For preview handovers')
        ui.keys('b')
        ui.wait('Differences only')
        ui.keys('Down')
        ui.wait('Update: Keep', 'Reset: Delete')

    def test_install_and_discard(self):
        self.select('installer-testing')
        ui = self.ui
        ui.keys('Space')
        ui.wait('I Install', 'Missing:4')
        ui.keys('i', 's')
        ui.wait('PLAN PREVIEW', 'Add:4', 'Delete:0', '1 pending', 'Y Save selection')
        ui.keys('q')
        ui.exited('discard')

    def test_save_is_only_a_preview(self):
        self.select('workspace-git')
        ui = self.ui
        ui.keys('Space', 'u', 's')
        ui.wait('Overwrite:1', 'Delete:0', 'Preserve local: references/handover.md')
        ui.keys('b', 'Space', 'r', 's')
        ui.wait('Delete:1', 'Delete: references/handover.md')
        ui.keys('y')
        ui.exited('save requested')

    def test_locks(self):
        self.select('locked-demo')
        ui = self.ui
        ui.keys('Space')
        menu = ui.wait('Curator: Locked', 'L Unlock')
        self.assertNotIn('Remove ', menu)
        ui.keys('l', 's')
        ui.wait('Unlock selected', '1 pending')
        ui.keys('b', 'r', 'l', 's')
        ui.wait('Lock all installed', 'No package edits')
        ui.keys('PageDown')
        ui.wait('Excluded: locked-demo')
        ui.keys('PageUp', 'Enter')
        ui.wait('[+] Stock', 'Enter Toggle')
        ui.keys('Right', 'Enter')
        ui.wait('[+] TBO', 'Group: TBO')

    def test_bulk_update(self):
        ui = self.ui
        ui.keys('u', 's')
        screen = ui.wait('1 pending', 'Update  tbo-document-publishing', 'Overwrite:1')
        self.assertNotIn('tbo-workspace-git', screen)
