"""The hardware cursor must be at the actual insertion point, never the footer."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from setup_screen import Screen


class Window:
    def __init__(self, keys):
        self.keys = iter(keys)
        self.frames = []

    def getmaxyx(self): return (16, 60)
    def clear(self): pass
    def erase(self): self.rows = {}
    def refresh(self): self.frames.append((dict(self.rows), self.cursor))
    def move(self, y, x): self.cursor = (y, x)
    def get_wch(self): return next(self.keys)
    def getyx(self): return self.cursor

    def addnstr(self, y, x, text, n, style):
        self.rows[y] = self.rows.get(y, '')[:x] + text[:n]
        self.cursor = (y, x + len(text[:n]))


class CursorTest(unittest.TestCase):
    def test_input_line_insertion_point(self):
        w = Window(['x', 'y', '\x7f', '\n'])
        c = SimpleNamespace(A_BOLD=1, KEY_ENTER=343, KEY_BACKSPACE=263, KEY_PPAGE=339, KEY_NPAGE=338)
        self.assertEqual(Screen(w, c).input('Context [local]: '), 'x')
        for (rows, (y,x)), value in zip(w.frames, ['', 'x', 'xy', 'x'], strict=True):
            self.assertEqual(rows[y-1], 'Context [local]:')
            self.assertEqual(rows[y], '> ' + value)
            self.assertEqual(x, len(rows[y]))
            self.assertTrue(any('Esc back' in line for line in rows.values()))
