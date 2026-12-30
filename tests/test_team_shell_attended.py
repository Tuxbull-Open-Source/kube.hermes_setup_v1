"""Attended input over a private, single-use OpenSSH connection."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import pty
import select
import socket
import subprocess
import sys
import termios
import threading
import time
import unittest

if __package__:
    from . import test_team_shell as base
else:
    import test_team_shell as base


# Substitute only snapshot storage. Keep the actual curses manager and inspector.
MANAGER = '''
from pathlib import Path
import sys
sys.path.insert(0, {lib!r})
import persona_manager as manager
import persona_snapshot as ps

docs = {{Path(n + '.json'): ps.new_snapshot(n) for n in ('alpha', 'beta')}}
rows = [dict(path=p, identity=p, store='Setup', valid=True, namespace=d['namespace'],
             exported_at=d['exported_at'], skills=0, size=len(ps.encode_snapshot(d)), note='')
        for p, d in docs.items()]
ps.list_snapshots = lambda root: rows
ps.read_snapshot = lambda path, expected: docs[path]
raise SystemExit(manager.manage(None, Path.cwd(), Path({target!r})))
'''


def relay(channel, master, stop):
    while not stop.is_set():
        ready, _, _ = select.select([channel, master], [], [], .05)
        if channel in ready:
            data = channel.recv(4096)
            if not data:
                return
            while data:
                data = data[os.write(master, data):]
        if master in ready:
            data = os.read(master, 8192)
            if data == b'F':  # Delay one echo beyond the normal typing interval.
                time.sleep(.2)
            channel.sendall(data)


@contextmanager
def shell(channel, size, home, env):
    master, slave = pty.openpty()
    try:
        termios.tcsetwinsize(slave, size)
        # Acquire a controlling terminal in the child, not in the test runner.
        child = subprocess.Popen([sys.executable, '-IB', '-c',
            'import fcntl, os, termios; fcntl.ioctl(0, termios.TIOCSCTTY, 0); '
            'os.execl("/bin/bash", "bash", "--noprofile", "--norc", "-i")'],
            stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
            cwd=home, env=env)
    finally:
        os.close(slave)
    try:
        stop = threading.Event()
        channel.settimeout(3)
        with ThreadPoolExecutor(1) as pool:
            task = pool.submit(relay, channel, master, stop)
            try:
                yield
            finally:
                stop.set()
                task.result(timeout=4)
    finally:
        os.close(master)  # SIGHUP the foreground job, including on assertion failure.
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


@unittest.skipUnless(sys.platform == 'linux' and hasattr(termios, 'tcsetwinsize')
                     and base.shutil.which('tmux') and Path('/usr/bin/ssh').is_file(),
                     'requires Linux, Python 3.11+, tmux and OpenSSH')
class AttendedShell(unittest.TestCase):
    manager_lib = Path(__file__).resolve().parents[1] / 'lib'
    dimensions = (120, 24)
    configured = False

    # Reuse the disposable fixture, without collecting the entire suite twice.
    setUp = base.TeamShell.setUp
    invoke = base.TeamShell.invoke
    call = base.TeamShell.call
    mux = base.TeamShell.mux
    start = base.TeamShell.start
    screen = base.TeamShell.screen
    claim = base.TeamShell.claim
    packet = base.TeamShell.packet
    approved = base.TeamShell.approved

    def visible(self, text):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            # Consume the attached client display like a real terminal. Wide
            # repaints otherwise fill the PTY and block the client on shutdown.
            for _ in range(16):
                if not select.select([self.display], [], [], 0)[0]:
                    break
                os.read(self.display, 16384)
            screen = self.screen()
            if text in screen:
                return
            time.sleep(.025)
        self.fail(f'{text!r} missing from pane: {screen!r}')

    def command(self, line, expected):
        packet = dict(self.approved(line), delay=30)
        self.assertTrue(self.call('type', 'logs', data=packet)['pending'])
        self.assertTrue(self.screen().endswith('lab$ ' + line))
        time.sleep(2)
        self.assertTrue(self.call('submit', 'logs', packet['claim'])['submitted'])
        self.visible(expected)
        if expected.endswith('lab$'):  # The filtered view never includes the private login.
            result = self.call('read', 'logs', '50')
            self.assertEqual((result['lines'][0], result['atPrompt']), ('lab$ ' + line, True))
            self.assertNotIn('ssh -F', str(result))

    def key(self, key, expected):
        token = self.call('menu', 'logs', 'driver', key)['claim']
        time.sleep(2)
        self.call('press', 'logs', data={'claim': token})
        self.visible(expected)

    def test_interactive_ssh_persona_manager(self):
        try:
            import paramiko
        except ImportError:
            self.skipTest('optional loopback test requires paramiko')

        host = paramiko.RSAKey.generate(2048)
        client = paramiko.RSAKey.generate(2048)
        client.write_private_key_file(str(self.home / 'client'))
        requested = threading.Event()

        class Lab(paramiko.ServerInterface):
            size = None

            def get_allowed_auths(self, username):
                return 'publickey'

            def check_auth_publickey(self, username, key):
                if username == 'student' and key == client:
                    return paramiko.AUTH_SUCCESSFUL
                return paramiko.AUTH_FAILED

            def check_channel_request(self, kind, chanid):
                if kind == 'session' and chanid == 0:
                    return paramiko.OPEN_SUCCEEDED
                return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

            def check_channel_pty_request(self, channel, term, width, height, *rest):
                self.size = (height, width)
                return True

            def check_channel_shell_request(self, channel):
                if not self.size or requested.is_set():
                    return False
                requested.set()
                return True

        lib = self.manager_lib
        self.env['LC_ALL'] = 'C.UTF-8'
        # A file is sufficient to exercise the configured layout. No live operations.
        target = 'manager.py' if self.configured else 'absent'
        (self.home / 'manager.py').write_text(MANAGER.format(lib=str(lib), target=target))
        (self.home / 'manager').symlink_to(sys.executable)

        # Run after the fixture's kill-server cleanup but before removal of HOME.
        def verify_shutdown():
            for _ in range(80):
                if server_pid is None or not server_pid.exists():
                    return
                time.sleep(.025)
            self.fail('private tmux server survived cleanup')

        server_pid = None
        self.addCleanup(verify_shutdown)
        self.start()
        width, height = self.dimensions
        server_pid = Path('/proc') / self.mux('logs', 'display-message', '-p', '#{pid}')
        self.assertTrue(server_pid.exists())
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            listener.settimeout(5)
            port = listener.getsockname()[1]
            (self.home / 'hosts').write_text(
                f'[127.0.0.1]:{port} {host.get_name()} {host.get_base64()}\n')
            (self.home / 'lab.conf').write_text(
                f'Host lab\n HostName 127.0.0.1\n Port {port}\n User student\n'
                ' BatchMode yes\n StrictHostKeyChecking yes\n UserKnownHostsFile hosts\n'
                ' GlobalKnownHostsFile /dev/null\n IdentityAgent none\n IdentitiesOnly yes\n'
                ' IdentityFile ./client\n PreferredAuthentications publickey\n'
                ' ClearAllForwardings yes\n EscapeChar none\n')
            # A handoff before the login only finds the local shell. The operator then logs in right here.
            early = self.call('handoff', 'logs', 'debug')
            self.assertFalse(early['ssh'])
            self.assertIn('ssh USER@HOST', early['note'])
            self.command(early['first'], '\nLinux\nlab$')
            self.assertIn('Linux', self.call('read', 'logs')['lines'])
            # Only the simulated operator enters the login command.
            login = '/usr/bin/ssh -F lab.conf -tt lab'
            self.mux('logs', 'send-keys', '-t', '%0', login, 'Enter')
            conn, _ = listener.accept()
        with conn, paramiko.Transport(conn) as server:
            self.call('claim', 'logs', 'driver', 'auto', deny=True)
            lab = Lab()
            server.add_server_key(host)
            server.start_server(server=lab)
            channel = server.accept(5)
            self.assertTrue(requested.wait(5), self.screen())
            self.assertEqual(lab.size, (height, width))
            with shell(channel, lab.size, self.home, self.env):
                self.visible(login + '\nlab$')
                self.call('claim', 'logs', 'driver', 'auto', deny=True)
                # Observe over SSH: the login stays private, later rows are readable, input is not possible.
                self.assertTrue(self.call('handoff', 'logs', 'observe')['ssh'])
                self.assertNotIn('ssh -F', '\n'.join(self.call('read', 'logs')['lines']))
                self.mux('logs', 'send-keys', '-t', '%0', 'echo WATCHED', 'Enter')
                self.visible('\nWATCHED\nlab$')
                self.assertIn('WATCHED', self.call('read', 'logs')['lines'])
                self.call('claim', 'logs', 'driver', 'auto', deny='mode_mismatch')
                result = self.call('handoff', 'logs', 'debug')
                self.assertEqual((result['prompt'], result['ssh']), ('lab$ ', True))
                self.assertNotIn('note', result)
                self.call('read', 'logs', deny='nothing_shared')  # never the private login
                self.assertTrue(self.call('status')['sessions']['logs']['attended'])
                self.command(result['first'], '\nLinux\nlab$')
                self.call('type', 'logs', 'driver', 'auto', deny='bad_text',
                          data=dict(prompt='lab$ ', text='~.', delay=30, approved=True))
                self.command('echo FIRST', '\nFIRST\nlab$')
                self.command('echo SECOND', '\nSECOND\nlab$')
                self.command('./manager -IB manager.py', 'Enter Inspect')
                panels = (lib / 'persona_layout.py').exists()
                if panels:
                    self.visible('TBO PERSONA MANAGER')
                    if width >= 105 and height >= 20:
                        self.visible('INVENTORY')
                    self.visible('Filter: All')
                    self.visible('Configured' if self.configured else 'Offline')
                first = '> Setup   alpha' if panels else '> Setup  alpha'
                self.visible(first)
                self.call('menu', 'logs', 'driver', 'C-c', deny=True)
                self.key('Down', first.replace('alpha', 'beta'))
                self.key('Up', first)
                details = '> V Details' if panels and width >= 62 and height >= 13 else '> [V] Inspect'
                self.key('Space', details)
                self.visible('Setup/alpha.json')
                self.key('Escape', first)
                self.key('Space', details)
                self.key('Enter', 'Persona | Read-only export evidence | alpha')
                self.key('Escape', first)
                self.key('Enter', 'Persona | Read-only export evidence | alpha')
                self.key('Escape', first)
                self.key('q', 'manager.py\nlab$')
                # Stop invalidates the login boundary. A fresh chat handback
                # alone cannot reactivate it, even with the same ssh PID.
                self.claim('auto')
                rev = str(self.call('stop', 'logs')['revision'])
                rev = str(self.call('recover', 'logs', rev)['revision'])
                rev = str(self.call('resume', 'logs', rev)['revision'])
                self.assertNotIn('attended', self.call('status')['sessions']['logs'])
                self.call('claim', 'logs', 'driver', 'auto', deny=True)
                self.command(self.call('handoff', 'logs', 'debug')['first'], '\nLinux\nlab$')
                self.command('echo RESUMED', '\nRESUMED\nlab$')
                rev = str(self.call('status')['revision'])
                self.call('release', 'logs', rev)
                self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'stopped')


if __name__ == '__main__':
    unittest.main()
