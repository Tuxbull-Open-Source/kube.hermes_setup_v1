"""Rendered navigation and safety contracts for the interactive planner."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import skill_screen
import skill_live
import skill_runtime
from test_skill_live import LiveFixture, ROOT, app


class SkillLayout(LiveFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.view = skill_live.Inventory(app, ROOT, self.c, self.receipt)
        self.view.consume(skill_runtime.scan(self.home, self.c['installation_id'], self.view.request(),
                                             image=self.home / 'image', disabled=set()))

    def frames(self, keys, width=120, height=28):
        c = SimpleNamespace(KEY_UP=1, KEY_DOWN=2, KEY_NPAGE=3, KEY_PPAGE=4, KEY_ENTER=5,
                            KEY_BACKSPACE=6, KEY_RESIZE=7, A_BOLD=8, A_REVERSE=9, A_DIM=10)
        commands = iter(keys + 'q')
        screens = []

        def draw(lines, cols):
            self.assertLessEqual(len(lines), height)
            screens.append('\n'.join(text[:cols-1] for text, _ in lines))

        win = SimpleNamespace(getmaxyx=lambda: (height, width), get_wch=lambda: next(commands))
        self.assertIsNone(skill_screen.interact(self.view, SimpleNamespace(c=c, win=win, colors={}, draw=draw)))
        return screens

    def test_footer_and_navigation(self):
        screens = self.frames('/workspace-git\n\n\n\x1b')
        self.assertIn('Skill: tbo-workspace-git', screens[-2])
        page = screens[-1]
        for text in ('ACTIONS', 'STATUS', 'Filter: All / workspace-git', 'Order: Name', 'Enter Details', 'LAST USED'):
            self.assertIn(text, page)
        self.assertIn('TARGET', page)
        self.assertIn('INVENTORY', page)

    def test_empty_plan_and_feedback(self):
        self.view.states = {k: 'Original' for k in self.view.states}
        pages = self.frames('us')
        self.assertIn('No eligible updates', pages[-2])
        self.assertIn('Nothing to save', pages[-1])
        self.assertNotIn('Y Clear plan', pages[-1])

    def test_small_and_large(self):
        for width, height in [(62, 13), (80, 24), (120, 35), (240, 60)]:
            with self.subTest(width=width):
                page = self.frames('', width, height)[-1]
                self.assertIn('Q Quit', page)
                self.assertIn('A Unlock all', page)
                self.assertIn('Filter: All', page)

    def test_bulk_review_explains_exclusions_without_saving(self):
        self.view.states[self.name] = 'Modified'
        screens = self.frames('u?')
        self.assertIn('Skipped', screens[-1])
        self.assertIn('Modified', screens[-1])
        self.assertNotIn(self.name, self.view.actions)

    def test_escape_restores_the_original_search(self):
        page = self.frames('/workspace-git\n/no-match\x1b')[-1]
        self.assertIn('Filter: All / workspace-git', page)
        self.assertIn('1/1', page)
