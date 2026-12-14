"""Exercise the starter picker in a real terminal and in line-mode transcripts."""
import curses
import os
import pty
import select
import struct
import subprocess
import sys
import termios
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = "from choice_menu import choose;print('picked='+choose('Starter choice',[('none','stock','Stock Hermes'),('a','architect','Systems Architect'),('s','admin','Systems Administrator')],'none'))"


class ChoiceMenu(unittest.TestCase):
    def test_arrow_and_enter(self):
        import fcntl
        master, slave = pty.openpty()
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
            env = dict(os.environ, TERM='xterm', PYTHONPATH=str(ROOT / 'lib'))
            curses.setupterm('xterm', slave)
            down = curses.tigetstr('kcud1')
            with subprocess.Popen([sys.executable, '-c', DEMO], env=env, stdin=slave, stdout=slave, stderr=slave) as proc:
                output = b''
                try:
                    for needle, keys in [(b'Enter selects', down + b'\r'), (b'picked=a', None)]:
                        end = time.monotonic() + 5
                        while needle not in output:
                            self.assertLess(time.monotonic(), end, output)
                            if select.select([master], [], [], 0.1)[0]:
                                output += os.read(master, 8192)
                        if keys:
                            os.write(master, keys)
                    self.assertEqual(proc.wait(timeout=5), 0)
                finally:
                    if proc.poll() is None:
                        proc.kill()
        finally:
            os.close(master)
            os.close(slave)

    def test_line_mode_retries_and_preserves_default(self):
        for data, want in [('bad\n2\n', 'a'), ('\n', 'none'), ('admin\n', 's')]:
            p = subprocess.run([sys.executable, '-c', DEMO], cwd=ROOT / 'lib', input=data,
                               text=True, capture_output=True, check=True)
            self.assertIn('picked=' + want, p.stdout)
