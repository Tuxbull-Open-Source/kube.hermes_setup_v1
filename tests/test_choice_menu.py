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

    def test_real_section_menu_back_review_and_save(self):
        import fcntl
        import json
        import tempfile

        from test_cli import BASE
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / 'answers.json'
            source.write_text(json.dumps({k:v for k,v in BASE.items() if k not in ('ansible_bootstrap','ssh_keygen')}))
            dst = Path(d) / 'private/config.json'
            master, slave = pty.openpty()
            try:
                fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 100, 0, 0))
                env = {'TERM': 'xterm', 'PATH': os.environ['PATH'], 'HOME': d}
                with subprocess.Popen([sys.executable, '-I', '-B', str(ROOT/'lib/installer.py'), 'configure',
                                       '--config', str(dst), '--from', str(source)], stdin=slave, stdout=slave,
                                      stderr=slave, env=env) as proc:
                    try:
                        buf = b''
                        transcript = bytearray()
                        steps = [(b'Profile: Stock Hermes', None), (b'Enter selects', b'1\r'), (b'Enter selects', b'2\r'),
                                 (b'Profile: Systems Architect', None), (b'Enter selects', b'2\r'),
                                 (b'kubectl run', b'\x1b'),
                                 (b'Enter selects', b'5\r'), (b'Optional Ansible bootstrap', b'\x1b'),
                                 (b'Enter selects', b'5\r'), (b'Optional Ansible bootstrap', b'1\r'),
                                 (b'Optional SSH key generation', b'\r'), (b'Require approval for skill_manage', b'\r'),
                                 (b'Enter selects', b'6\r'), (b'OpenID Connect', b'\x1bOB\r'),
                                 (b'SSO provider URL', b'https://login.example.org\n'),
                                 (b'SSO application ID', b'qa-webapp\n'), ('Not yet — I’ll register it before installing'.encode(), None),
                                 ('Yes — continue with SSO setup'.encode(), b'\r'),
                                 (b'Enter selects', b'6\x1bOB\x1bOB\x1bOB\r'),
                                 (b'SSO application ID', b'qa-webapp-edited\n'),
                                 (b'Enter selects', b'6\x1bOB\r'), (b'OpenID Connect', b'1\r'),
                                 (b'*Username:', None), (b'Enter selects', b'6\x1bOB\r'),
                                 (b'OpenID Connect', b'2\r'), (b'*Issuer:', None),
                                 (b'Enter selects', b'7\r'), (b'Save configuration', b'\r'),
                                 (b'Enter selects', b'7\r'), (b'Save configuration', b'2\r'), (b'S save', b's'),
                                 (b'Saved configuration', None)]
                        for needle, keys in steps:
                            end = time.monotonic() + 8
                            while needle not in buf:
                                self.assertLess(time.monotonic(), end, buf)
                                if select.select([master], [], [], 0.1)[0]:
                                    chunk = os.read(master, 8192)
                                    transcript.extend(chunk)
                                    buf += chunk
                            buf = buf.split(needle, 1)[1]
                            if keys:
                                os.write(master, keys)
                        self.assertEqual(proc.wait(timeout=5), 0)
                        self.assertEqual(transcript.count(b'\x1b[?1049h'), 1)
                        self.assertEqual(transcript.count(b'\x1b[?1049l'), 1)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
            finally:
                os.close(master)
                os.close(slave)
            saved = json.loads(dst.read_text())
            self.assertEqual(saved['mode'], 'oidc')
            self.assertEqual(saved['client_id'], 'qa-webapp-edited')
            self.assertNotIn('oidc_registration', saved)
            self.assertNotIn('username', saved)
            self.assertEqual((saved['starter_role'], saved['ansible_bootstrap'], saved['ssh_keygen']),
                             ('universal-system-architect', 'disabled', 'enabled'))

    def test_line_mode_retries_and_preserves_default(self):
        for data, want in [('bad\n2\n', 'a'), ('\n', 'none'), ('admin\n', 's')]:
            p = subprocess.run([sys.executable, '-c', DEMO], cwd=ROOT / 'lib', input=data,
                               text=True, capture_output=True, check=True)
            self.assertIn('picked=' + want, p.stdout)
