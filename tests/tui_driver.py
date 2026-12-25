"""Private tmux PTY for trusted, self-contained Python UI fixtures, not a sandbox."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


class Terminal:
    def __init__(self, fixture):
        self.fixture = Path(fixture).resolve(strict=True)
        self.tmux = shutil.which('tmux')
        if not self.tmux:
            raise RuntimeError('Install tmux to run terminal previews')
        self.tmp = tempfile.TemporaryDirectory(prefix='tui-')
        self.root = Path(self.tmp.name)
        self.env = dict(HOME=self.tmp.name, TMPDIR=self.tmp.name, PATH=os.defpath,
                        TERM='xterm-256color', LC_ALL='C.UTF-8', SHELL='/bin/sh')
        self.socket = self.root / 'tmux.sock'

    def command(self, *args, check=True):
        result = subprocess.run([self.tmux, '-S', str(self.socket), '-f', '/dev/null', *args],
                                cwd=self.root, env=self.env, capture_output=True,
                                text=True, timeout=5, check=check)
        return result.stdout

    def start(self, cols=120, rows=35):
        self.command('new-session', '-d', '-x', str(cols), '-y', str(rows), '-s', 'preview',
                     sys.executable, '-I', '-B', str(self.fixture), ';',
                     'set-option', '-w', 'remain-on-exit', 'on')

    def close(self):
        try:
            if self.socket.exists():
                self.command('kill-server', check=False)
        finally:
            self.tmp.cleanup()

    def keys(self, *keys):
        self.command('send-keys', '-t', 'preview', '--', *keys)

    def resize(self, cols, rows):
        self.command('resize-window', '-t', 'preview', '-x', str(cols), '-y', str(rows))

    def capture(self, *, colors=False):
        return self.command('capture-pane', '-p', '-t', 'preview', *(['-e'] if colors else []))

    def wait(self, *labels, rows=None, footer=None, timeout=4):
        deadline = time.monotonic() + timeout
        while True:
            screen = self.capture()
            if (all(label in screen for label in labels)
                    and (rows is None or screen.count('\n') == rows)
                    and (footer is None or footer in screen.splitlines()[-1])):
                return screen
            if time.monotonic() >= deadline:
                raise AssertionError(f'Expected {labels!r}, rows={rows}:\n{screen[-4000:]}')
            time.sleep(0.04)

    def exited(self, outcome):
        self.wait('OFFLINE: ' + outcome)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if self.command('display-message', '-p', '#{pane_dead}:#{pane_dead_status}').strip() == '1:0':
                return
            time.sleep(0.04)
        raise AssertionError('Fixture did not exit cleanly')
