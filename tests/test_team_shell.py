"""Exercise the shared-shell helper only against disposable Linux tmux servers."""
import concurrent.futures
import json
import os
from pathlib import Path
import pty
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SCRIPT = (Path(__file__).resolve().parents[1] / 'post-setup/skills/optional'
          / 'tbo-tmux-team-shell/scripts/team_shell.py')


@unittest.skipUnless(sys.platform == 'linux' and shutil.which('tmux'), 'requires Linux and tmux')
class TeamShell(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='ts-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / 'team'
        self.env = dict(HOME=str(self.home), PATH=os.defpath, TERM='xterm',
                        PS1='lab$ ', HISTFILE='/dev/null', LC_ALL='C')
        self.call('init')

    def invoke(self, *args, data=None):
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), str(self.root), *args],
                              cwd=self.home, env=self.env, input=json.dumps(data),
                              text=True, capture_output=True, timeout=12)

    def call(self, *args, data=None, deny=False):
        p = self.invoke(*args, data=data)
        self.assertEqual(p.returncode, 2 if deny else 0, (args, p.stderr, p.stdout))
        result = json.loads(p.stdout)
        if isinstance(deny, str):
            self.assertEqual(result['code'], deny, args)
        return result

    def mux(self, name, *args, check=True):
        return subprocess.run(['tmux', '-S', str(self.root / (name + '.sock')), '-f', '/dev/null', *args],
                              cwd=self.home, env=self.env, capture_output=True, text=True,
                              check=check, timeout=3).stdout.rstrip()

    def start(self, name='logs', mode='debug'):
        self.call('reserve', name, 'audit', 'operator')
        self.mux(name, 'new-session', '-d', '-s', name, '/bin/bash', '--noprofile', '--norc', '-i')
        self.addCleanup(self.mux, name, 'kill-server', check=False)
        self.call('bind', name)
        if mode:
            self.call('mode', name, mode)
        self.assertEqual(self.call('status')['sessions'][name]['state'], 'detached')
        master, slave = pty.openpty()
        self.display = master
        self.addCleanup(os.close, master)
        try:
            if hasattr(self, 'dimensions'):
                import termios
                width, height = self.dimensions
                termios.tcsetwinsize(slave, (height + 1, width))  # tmux status row
            proc = subprocess.Popen(['tmux', '-S', str(self.root / (name + '.sock')),
                                     'attach-session', '-t', '=' + name], cwd=self.home,
                                    stdin=slave, stdout=slave, stderr=slave, env=self.env)
        finally:
            os.close(slave)
        self.addCleanup(proc.wait, 3)
        self.addCleanup(proc.terminate)
        for _ in range(40):
            if self.mux(name, 'list-clients', '-F', '#{client_pid}') == str(proc.pid):
                break
            time.sleep(.025)
        else:
            self.fail('attachment failed')
        self.assertEqual(self.screen(name), 'lab$')

    def screen(self, name='logs'):
        return self.mux(name, 'capture-pane', '-p', '-t', '%0')

    def claim(self, mode='manual'):
        self.call('mode', 'logs', 'manual' if mode == 'manual' else 'debug')
        return self.call('claim', 'logs', 'driver', mode)['claim']

    def packet(self, claim, text='printf OK'):
        return dict(claim=claim, prompt='lab$ ', text=text, delay=1)

    def test_literal_manual_stop_and_recovery(self):
        self.start()
        token = self.claim()
        self.call('claim', 'logs', 'second', 'manual', deny='not_idle')
        self.call('stop', 'logs')
        self.call('type', 'logs', data=self.packet(token), deny='stopped')
        self.call('claim', 'logs', 'driver', 'manual', deny='stopped')
        self.assertEqual(self.screen(), 'lab$')
        status = self.call('status')
        rev = str(status['revision'])
        self.assertNotIn(token, json.dumps(status))
        self.assertTrue(status['sessions']['logs']['hasClaim'])
        self.call('resume', 'logs', rev, deny='claim_active')
        self.call('recover', 'logs', 'wrong', deny='stale_revision')
        current = self.call('recover', 'logs', rev)['revision']
        item = self.call('status')['sessions']['logs']
        self.assertEqual(item['guard'], 'stopped')
        self.assertFalse(item['hasClaim'])
        self.call('claim', 'logs', 'driver', 'manual', deny='stopped')
        self.call('resume', 'logs', rev, deny='stale_revision')
        self.call('resume', 'logs', str(current))
        self.call('type', 'logs', data=self.packet(token), deny='claim_invalid')
        text = "printf '%s' 'a;b'"
        packet = self.packet(self.claim(), text)
        self.call('type', 'logs', data=packet)
        self.call('submit', 'logs', packet['claim'], deny=True)
        self.assertEqual(self.screen(), 'lab$ ' + text)
        self.assertNotIn(text, (self.root / 'inventory.json').read_text())

    def test_stale_claim_after_recovery(self):
        self.start()
        old = self.claim()
        stale = str(self.call('stop', 'logs')['revision'])
        rev = self.call('recover', 'logs', stale)['revision']
        self.call('resume', 'logs', str(rev))
        current = self.claim()
        self.call('recover', 'logs', stale, deny='stale_revision')
        self.call('type', 'logs', data=self.packet(old), deny='claim_invalid')
        self.call('type', 'logs', data=self.packet(current))

    def test_stopped_reservation(self):
        self.call('reserve', 'logs', 'demo', 'agent')
        self.mux('logs', 'new-session', '-d', '-s', 'logs')
        self.addCleanup(self.mux, 'logs', 'kill-server', check=False)
        rev = self.call('stop', 'logs')['revision']
        self.call('resume', 'logs', str(rev), deny=True)
        rev = self.call('bind', 'logs')['revision']
        self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'stopped')
        self.call('resume', 'logs', str(rev))
        self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'idle')

    def test_parallel_closeout(self):
        initial = self.call('status')
        self.assertEqual(initial['sessions'], {})
        self.assertEqual(initial['untracked'], 0)
        self.start('review')
        pane = self.mux('review', 'display-message', '-p', '#{pane_pid}')
        self.mux('review', 'detach-client', '-s', '=review')
        self.start()
        sessions = self.call('status')['sessions']
        self.assertEqual(sessions['review']['state'], 'detached')
        self.assertEqual(sessions['review']['closer'], 'operator')
        self.assertEqual(sessions['logs']['state'], 'attached')
        self.call('closed', 'review', deny=True)
        self.call('closed', 'logs', deny=True)
        server = Path('/proc') / self.mux('logs', 'display-message', '-p', '#{pid}')
        self.assertTrue(server.exists())
        self.mux('logs', 'send-keys', '-t', '%0', 'exit', 'Enter')
        for _ in range(80):
            if not server.exists():
                break
            time.sleep(.025)
        self.assertFalse(server.exists(), 'logs server still present after logout')
        self.call('closed', 'logs')
        remaining = self.call('status')
        self.assertEqual(remaining['untracked'], 0)
        self.assertEqual(list(remaining['sessions']), ['review'])
        self.assertEqual(remaining['sessions']['review']['state'], 'detached')
        self.assertEqual(self.mux('review', 'display-message', '-p', '#{pane_pid}'), pane)
        self.assertEqual(self.screen('review'), 'lab$')

    def test_racing_claims(self):
        self.start(mode='manual')
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            result = list(pool.map(lambda n: self.invoke('claim', 'logs', n, 'manual'), ['a', 'b']))
        self.assertEqual(sorted(p.returncode for p in result), [0, 2])

    def test_auto_delay_and_one_use(self):
        self.start()
        data = self.packet(self.claim('auto'), 'echo DONE')
        self.assertFalse(self.call('type', 'logs', data=data)['submitted'])
        self.assertEqual(self.screen(), 'lab$ echo DONE')
        self.assertNotIn('echo DONE', (self.root / 'inventory.json').read_text())
        self.call('submit', 'logs', data['claim'], deny=True)
        self.call('type', 'logs', data=data, deny=True)
        time.sleep(2)
        self.assertTrue(self.call('submit', 'logs', data['claim'])['submitted'])
        self.call('submit', 'logs', data['claim'], deny=True)
        self.assertEqual(self.screen().splitlines(), ['lab$ echo DONE', 'DONE', 'lab$'])

    def test_changed_line_is_never_submitted(self):
        self.start()
        data = self.packet(self.claim('auto'), 'echo NEVER')
        self.call('type', 'logs', data=data)
        self.mux('logs', 'send-keys', '-t', '%0', 'BSpace')
        time.sleep(2)
        self.call('submit', 'logs', data['claim'], deny='context_changed')
        self.assertEqual(self.screen(), 'lab$ echo NEVE')

    def test_final_expiry(self):
        self.start()
        data = self.packet(self.claim(), 'x')
        module = runpy.run_path(str(SCRIPT))
        registry = module['Registry'](self.root, False)
        self.addCleanup(os.close, registry.fd)
        server = module['Server'](registry, 'logs')
        original = server.line
        deadline = registry.read()['sessions']['logs']['claim']['expires']
        with mock.patch.object(time, 'monotonic_ns', return_value=deadline - 10**9) as clock:
            def delayed(*args):
                point = original(*args)
                clock.return_value = deadline
                return point
            server.line = delayed
            with self.assertRaises(module['Refused']):
                module['drive'](registry, server, data)
        self.assertEqual(self.screen(), 'lab$')

    def test_expiry_during_submit_check(self):
        self.start()
        data = self.packet(self.claim('auto'), 'echo NEVER')
        self.call('type', 'logs', data=data)
        module = runpy.run_path(str(SCRIPT))
        registry = module['Registry'](self.root, False)
        self.addCleanup(os.close, registry.fd)
        server = module['Server'](registry, 'logs')
        claim = registry.read()['sessions']['logs']['claim']
        original = server.line
        with mock.patch.object(time, 'monotonic_ns', return_value=claim['ready']) as clock:
            def delayed(*args):
                point = original(*args)
                clock.return_value = claim['expires']
                return point
            server.line = delayed
            with self.assertRaises(module['Refused']):
                module['submit'](registry, server, data['claim'])
        self.assertEqual(self.screen(), 'lab$ echo NEVER')
        self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'typing')

    def test_lost_dispatch_reply(self):
        self.start()
        data = self.packet(self.claim('auto'), 'echo ONCE')
        self.call('type', 'logs', data=data)
        module = runpy.run_path(str(SCRIPT))
        registry = module['Registry'](self.root, False)
        self.addCleanup(os.close, registry.fd)
        server = module['Server'](registry, 'logs')
        original = server.run

        def interrupted(*args, **kwargs):
            value = original(*args, **kwargs)
            if args[0] == 'send-keys':
                raise TimeoutError
            return value

        server.run = interrupted
        time.sleep(2)
        with self.assertRaises(TimeoutError):
            module['submit'](registry, server, data['claim'])
        self.call('submit', 'logs', data['claim'], deny=True)
        self.assertEqual(self.screen().splitlines(), ['lab$ echo ONCE', 'ONCE', 'lab$'])

    def approved(self, line):
        """A packet the guard accepts: unfamiliar lines are refused once before approval counts."""
        if not runpy.run_path(str(SCRIPT))['known_read'](line):
            self.call('type', 'logs', data=self.packet(self.claim('auto'), line), deny='needs_approval')
        return dict(self.packet(self.claim('auto'), line), approved=True)

    def test_impossible_budget(self):
        self.start()
        self.mux('logs', 'resize-window', '-x', '180', '-y', '24')
        data = dict(self.approved('x' * 119), delay=1000)
        self.call('type', 'logs', data=data, deny='claim_expired')
        self.assertEqual(self.screen(), 'lab$')

    def test_marker_at_new_prompt(self):
        self.start()
        data = self.packet(self.claim('auto'))
        self.mux('logs', 'send-keys', '-t', '%0', '#stop-hermes CANARY728', 'Enter')
        result = self.call('type', 'logs', data=data, deny='marker_present')
        self.assertNotIn('CANARY728', str(result))
        self.assertEqual(self.screen().splitlines()[-1], 'lab$')

    def drift(self):
        """Another registered terminal opens while a turn is active."""
        self.call('reserve', 'drift', 'demo', 'agent')
        self.mux('drift', 'new-session', '-d', '-s', 'drift')
        self.addCleanup(self.mux, 'drift', 'kill-server', check=False)

    def test_inventory_drift_before_enter(self):
        self.start()
        data = self.packet(self.claim('auto'))
        self.call('type', 'logs', data=data)
        self.drift()
        time.sleep(2)
        self.call('submit', 'logs', data['claim'], deny='inventory_unresolved')
        self.assertEqual(self.screen(), 'lab$ printf OK')

    def test_inventory_drift_during_typing(self):
        self.start()
        data = dict(self.packet(self.claim(), 'abc'), delay=500)
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.invoke, 'type', 'logs', data=data)
            for _ in range(40):
                if self.screen() == 'lab$ a':
                    break
                time.sleep(.025)
            self.drift()
            self.assertEqual(job.result().returncode, 2)
        self.assertEqual(self.screen(), 'lab$ a')

    def test_mismatch_and_controls(self):
        self.start()
        self.call('claim', 'logs', 'a', 'observe', deny='mode_mismatch')
        for text, code in [('x\n', 'bad_text'), ('x\r', 'bad_text'), ('x\t', 'bad_text'),
                           ('x' * 200, 'line_too_long')]:
            self.call('type', 'logs', data=self.packet(self.claim(), text), deny=code)
            self.assertEqual(self.screen(), 'lab$')

    def test_wrong_input(self):
        self.start()
        token = self.claim()
        self.mux('logs', 'send-keys', '-t', '%0', 'user-input')
        self.call('type', 'logs', data=self.packet(token), deny='line_mismatch')
        self.assertEqual(self.screen(), 'lab$ user-input')

    def test_corrupt_store(self):
        self.call('reserve', '../outside', 'task', 'agent', deny=True)
        self.call('init', deny=True)
        path = self.root / 'inventory.json'
        path.write_text('{}')
        self.call('status', deny=True)
        path.unlink()
        path.symlink_to(self.home / 'missing')
        self.call('status', deny=True)
        self.assertFalse((self.home / 'missing').exists())

    def test_stop_before_enter(self):
        self.start()
        data = self.packet(self.claim('auto'), 'echo NEVER')
        self.call('type', 'logs', data=data)
        self.call('stop', 'logs')
        time.sleep(2)
        self.call('submit', 'logs', data['claim'], deny=True)
        self.assertEqual(self.screen(), 'lab$ echo NEVER')
        self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'stopped')

    def test_replaced_server(self):
        self.start()
        data = self.packet(self.claim())
        self.mux('logs', 'kill-server')
        time.sleep(.15)
        self.mux('logs', 'new-session', '-d', '-s', 'logs')
        self.assertEqual(self.call('status')['sessions']['logs']['state'], 'unknown')
        self.call('type', 'logs', data=data, deny=True)
        self.call('closed', 'logs', deny=True)

    def test_sync(self):
        self.start()
        data = self.packet(self.claim())
        self.mux('logs', 'set-window-option', 'synchronize-panes', 'on')
        self.call('type', 'logs', data=data, deny=True)
        self.assertEqual(self.screen(), 'lab$')

    def test_detach(self):
        self.start()
        data = self.packet(self.claim())
        self.mux('logs', 'detach-client', '-s', '=logs')
        self.call('type', 'logs', data=data, deny=True)
        self.call('closed', 'logs', deny=True)

    def test_interrupted_reservation(self):
        rev = self.call('reserve', 'logs', 'demo', 'agent')['revision']
        self.call('cancel', 'logs', str(rev - 1), deny=True)
        self.call('cancel', 'logs', str(rev))
        self.assertFalse(self.call('status')['sessions'])

    def test_untracked_socket(self):
        self.start()
        self.mux('extra', 'new-session', '-d', '-s', 'extra')
        self.addCleanup(self.mux, 'extra', 'kill-server', check=False)
        self.assertEqual(self.call('status')['untracked'], 1)
        self.call('claim', 'logs', 'driver', 'auto', deny='inventory_unresolved')
        self.mux('extra', 'kill-server')
        plain = ['tmux', '-S', str(self.root / 'logs'), '-f', '/dev/null']  # like an entry, but not its socket
        subprocess.run([*plain, 'new-session', '-d'], env=self.env, check=True, timeout=3)
        self.addCleanup(subprocess.run, [*plain, 'kill-server'], capture_output=True)
        self.assertEqual(self.call('status')['untracked'], 1)
        self.call('claim', 'logs', 'driver', 'auto', deny='inventory_unresolved')

    def test_unsafe_registry(self):
        self.root.chmod(0o755)
        self.call('status', deny=True)
        self.root.chmod(0o700)
        (self.root / 'inventory.json').chmod(0o644)
        self.call('status', deny=True)

    def test_retired_handoffs_refused(self):
        self.start()
        rev = str(self.call('status')['revision'])
        self.call('pair', 'logs', 'alex', '30', rev, deny=True)
        self.call('give', 'logs', 'driver', 'auto', rev, deny=True)
        self.call('take', 'logs', deny=True)
        self.assertEqual(self.screen(), 'lab$')
        self.assertFalse(self.call('status')['sessions']['logs']['hasClaim'])

    def test_manual_feedback_after_every_line(self):
        self.start()
        for text in ('echo FIRST', 'echo SECOND'):
            packet = dict(self.packet(self.claim(), text), delay=30)
            result = self.call('type', 'logs', data=packet)
            self.assertEqual(result['feedback'], ['enter_pressed', 'correction'])
            self.assertFalse(result['submitted'] or result['pending'])
            self.assertTrue(self.screen().endswith('lab$ ' + text))
            self.call('submit', 'logs', packet['claim'], deny=True)
            # Simulate the operator editing and running the prepared line.
            self.mux('logs', 'send-keys', '-t', '%0', '_EDITED', 'Enter')
            for _ in range(40):
                if self.screen().endswith('lab$'):
                    break
                time.sleep(.025)
            self.assertEqual(self.screen().splitlines()[-2:], [text.split()[1] + '_EDITED', 'lab$'])

    def test_auto_rejects_nested_bash_with_same_prompt(self):
        self.start()
        self.mux('logs', 'send-keys', '-t', '%0', '/bin/bash --noprofile --norc -i', 'Enter')
        for _ in range(40):
            if len(self.screen().splitlines()) == 2 and self.screen().endswith('lab$'):
                break
            time.sleep(.025)
        self.assertEqual(self.screen().splitlines()[-1], 'lab$')
        self.call('claim', 'logs', 'driver', 'auto', deny='not_ready')

    @unittest.skipUnless(shutil.which('ssh'), 'requires OpenSSH')
    def test_two_visible_ssh_reads_without_operator_enter(self):
        # Optional integration fixture. No external host, credentials or shell
        # interpreter: accept only two exact, read-only exec requests on loopback.
        try:
            import paramiko
        except ImportError:
            self.skipTest('optional loopback test requires paramiko')
        import socket
        import threading

        reads = {'uname -s': '/usr/bin/uname', 'id -un': '/usr/bin/id'}
        seen = []

        class Lab(paramiko.ServerInterface):
            def check_auth_none(self, username):
                return (paramiko.AUTH_SUCCESSFUL if username == 'student'
                        else paramiko.AUTH_FAILED)

            def check_channel_request(self, kind, chanid):
                return (paramiko.OPEN_SUCCEEDED if kind == 'session'
                        else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED)

            def check_channel_exec_request(self, channel, command):
                if command.decode('ascii') not in reads:
                    return False
                seen.append(command.decode('ascii'))
                self.request.set()
                return True

        host_key = paramiko.RSAKey.generate(2048)
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            listener.settimeout(18)
            port = listener.getsockname()[1]
            (self.home / 'hosts').write_text(
                f'[127.0.0.1]:{port} {host_key.get_name()} {host_key.get_base64()}\n')
            (self.home / 'lab.conf').write_text(
                f'Host lab\n HostName 127.0.0.1\n User student\n Port {port}\n'
                ' BatchMode yes\n StrictHostKeyChecking yes\n UserKnownHostsFile hosts\n'
                ' GlobalKnownHostsFile /dev/null\n IdentityAgent none\n IdentitiesOnly yes\n'
                ' IdentityFile none\n PubkeyAuthentication no\n ClearAllForwardings yes\n')

            def serve():
                for _ in reads:
                    conn, _ = listener.accept()
                    with conn, paramiko.Transport(conn) as server:
                        lab = Lab()
                        lab.request = threading.Event()
                        server.add_server_key(host_key)
                        server.start_server(server=lab)
                        channel = server.accept(5)
                        self.assertTrue(lab.request.wait(5))
                        cmd = seen[-1]
                        channel.sendall(subprocess.check_output([reads[cmd], cmd.split()[1]], env=self.env))
                        channel.send_exit_status(0)
                        channel.shutdown_write()
                        channel.settimeout(3)
                        channel.recv(1)
                        channel.close()
                        server.join(timeout=3)

            self.start()
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                task = pool.submit(serve)
                for cmd in reads:
                    line = f"ssh -F lab.conf -naT lab '{cmd}'"
                    packet = dict(self.approved(line), delay=30)
                    self.assertTrue(self.call('type', 'logs', data=packet)['pending'])
                    self.assertTrue(self.screen().endswith('lab$ ' + line))
                    time.sleep(2)
                    self.assertTrue(self.call('submit', 'logs', packet['claim'])['submitted'])
                    for _ in range(120):
                        if self.screen().endswith('lab$'):
                            break
                        time.sleep(.025)
                    expected = subprocess.check_output(cmd.split(), env=self.env, text=True).strip()
                    self.assertEqual(self.screen().splitlines()[-2:], [expected, 'lab$'])
                task.result(timeout=5)
            self.assertEqual(seen, list(reads))

    def test_legacy_inventory_stays_visible_but_cannot_drive(self):
        self.start()
        path = self.root / 'inventory.json'
        db = json.loads(path.read_text())
        db['sessions']['logs']['pair'] = dict(operator='alex', delay=30)
        path.write_text(json.dumps(db))
        self.assertTrue(self.call('status')['sessions']['logs']['legacy'])
        self.call('claim', 'logs', 'driver', 'auto', deny='legacy')
        self.mux('logs', 'set-option', '-t', '$0', 'status-format[0]',
                 'TEAM SHELL | PAIR | DRIVER: HERMES | 30 ms | 1 session')
        self.call('stop', 'logs')
        self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'stopped')
        self.assertEqual(self.mux('logs', 'show-options', '-qv', '-t', '$0', 'status-format'),
                         'TEAM SHELL | STOPPED | Operator logout required')
        self.mux('logs', 'set-option', '-t', '$0', 'status-format[0]', 'Custom')
        self.call('stop', 'logs')
        self.assertEqual(self.mux('logs', 'show-options', '-qv', '-t', '$0', 'status-format'), 'Custom')
        self.assertEqual(self.screen(), 'lab$')

    def test_stop_during_typing_leaves_partial_line(self):
        self.start()
        data = dict(self.packet(self.claim('auto'), 'uptime'), delay=500)
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.invoke, 'type', 'logs', data=data)
            for _ in range(40):
                if self.screen() == 'lab$ u':
                    break
                time.sleep(.025)
            self.call('stop', 'logs')
            self.assertEqual(job.result().returncode, 2)
        self.assertEqual(self.screen(), 'lab$ u')
        self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'stopped')

    def test_attendance_private_boundary(self):
        module = runpy.run_path(str(SCRIPT))
        server = module['Server'](type('Root', (), {'root': self.root})(), 'logs')
        server.cursor = (5, 6, 90, 24, 4)
        server.history_limit = 2000
        server.pane = '%0'
        server.run = mock.Mock(return_value='lab$ ' + '\n' * 17)
        server.line('lab$ ', None, floor=10)
        server.run.assert_called_once_with('capture-pane', '-p', '-N', '-t', '%0', '-S', '6')
        server.cursor = (5, 0, 90, 24, 0)
        with self.assertRaises(module['Refused']):
            server.line('lab$ ', None, floor=10)
        self.assertEqual(server.run.call_count, 1)

    def test_attendance_cannot_pin_local_or_unverified_ssh(self):
        self.start()
        rev = str(self.call('status')['revision'])
        self.call('attend', 'logs', rev, data={'prompt': 'lab$ '}, deny=True)
        self.assertEqual(self.screen(), 'lab$')
        self.assertEqual(str(self.call('status')['revision']), rev)

    def test_attendance_matches_exact_ssh_process_client_and_prompt(self):
        mod = runpy.run_path(str(SCRIPT))
        server = mod['Server'](type('Root', (), {'root': self.root})(), 'logs')
        server.cmd = 'ssh'
        server.client = mock.Mock(return_value='42:77:%0:ssh:18:92')
        server.cursor = (5, 6, 90, 24, 4)
        server.line = mock.Mock()
        row = {}
        with self.assertRaises(mod['Refused']):
            server.route(row)
        for prompt in ('Password: ', 'Token: ', 'admin# ', 'lab$ \n'):
            with self.assertRaises(mod['Refused']):
                server.attend(row, prompt)
        server.attend(row, 'lab$ ')
        self.assertNotIn('lab$', json.dumps(row))
        self.assertEqual(server.route(row, 'lab$ '), server.client())
        server.cursor = (5, 6, 65, 24, 4)
        with self.assertRaises(mod['Refused']):
            server.route(row, 'lab$ ')
        server.cursor = (5, 6, 90, 24, 4)
        with self.assertRaises(mod['Refused']):
            server.route(row, 'different$ ')
        server.client.return_value = '42:77:%0:ssh:19:92'
        with self.assertRaises(mod['Refused']):
            server.route(row)
        server.cmd = 'bash'
        with self.assertRaises(mod['Refused']):
            server.route(row)

    def test_persona_navigation_rejects_dialogs_and_mutations(self):
        mod = runpy.run_path(str(SCRIPT))
        main = ('Persona Manager | 1 snapshots | Offline\n> Setup lab  1 skills  8 B  demo.json\n'
                'Enter Inspect | Space Actions | Up/Down | / Search | F Filter | Q Quit  1/1 | Filter: All')
        actions = ('Persona > Actions > Setup/demo.json\n> [V] Inspect\n  [X] Delete\n'
                   'Esc back | Enter selects | Up/Down  1/2')
        permit = mod['persona_key']
        for key in ('Up', 'Down', 'Space', 'Enter', 'q'):
            self.assertEqual(permit(main, key), key)
        self.assertEqual(permit(actions, 'Escape'), 'Escape')
        for note in ('password policy', 'confirmed', 'my-hermes'):
            self.assertEqual(permit(main.replace('demo.json', note), 'Down'), 'Down')
        self.assertEqual(permit(actions, 'Enter'), 'Enter')
        for screen, key in [(main, 'x'), (actions, 'Tab'), (actions, 'Space'),
                            (main + '\nPassword: ', 'Enter'), (main + '\n#stop-hermes', 'Down'),
                            (actions.replace('[V] Inspect', '[X] Delete'), 'Enter'),
                            (actions.replace('[V] Inspect', '[C] Copy to Setup'), 'Enter'),
                            (main.replace('> Setup', '> Invalid:'), 'Enter'),
                            ('Enter to confirm', 'Enter'), (main, 'Enter; Escape')]:
            with self.assertRaises(mod['Refused']):
                permit(screen, key)

    def test_persona_panel_layouts(self):
        mod = runpy.run_path(str(SCRIPT))
        permit = mod['persona_key']
        wide = """ TBO PERSONA MANAGER     | TARGET       | INVENTORY
 LOCAL / SNAPSHOTS       | Configured   | 2 snapshots | 2 shown
 Invalid: 0              | Not queried  | Setup: 2  Global: 0
  STORE   NAMESPACE   EXPORTED UTC         SKILLS  SIZE        NOTE
> Setup   alpha       2026-01-01 10:30:00  0       189 B
  Setup   beta        2026-01-01 10:30:00  0       189 B
 Selected: Setup/alpha.json
 ACTIONS                               │ STATUS  1/2
 ↑↓ Move  / Search  F Filter  O Sort   │ Filter: All
 Enter Inspect  Space Actions          │ Order: Newest
 E Export   Esc Clear  Q Quit          │ Valid"""
        narrow = """ TBO PERSONA MANAGER
 Offline | 2 snapshots | 2 shown
 Setup: 2  Global: 0  Invalid: 0
  STORE   NAMESPACE      DATE UTC
> Setup   alpha          2026-01-01
 Selected: Setup/alpha.json
 1/2  Filter: All
 Order: Newest  Valid
 Enter Inspect  Space Actions
 ↑↓ / Search F Filter O Sort Q Quit"""
        actions = """ TBO PERSONA MANAGER / ACTIONS
       Inspection       | Setup/alpha.json
       > V Details      |
         O File diff    | Inspect:
       Storage          | Inspect memory, skills and capabilities offline.
         C Copy         |
         X Delete       |
         B Back         |
       Enter Select   Esc/B/Q Back   Up/Down or J/K"""
        inspect = """ TBO PERSONA MANAGER / INSPECT
Persona | Read-only export evidence | alpha
> hermes-persona schema 1 | alpha | 189 B
 ACTIONS                                         │ STATUS  1/6
 Esc back | S skills M memory D dependencies     │
 Q quit | J/K PgUp/Dn                            │
                                                 │
                                                 │"""
        for screen in (wide, narrow):
            for key in ('Down', 'Space', 'Enter', 'q'):
                self.assertEqual(permit(screen, key), key)
        back = actions.replace('> V Details', '> B Back').replace('Inspect:', 'Back:')
        for screen in (actions, back):
            for key in ('Up', 'Down', 'Enter', 'Escape'):
                self.assertEqual(permit(screen, key), key)
        self.assertEqual(permit(inspect, 'Escape'), 'Escape')
        for bad in (wide.replace('│ Valid', '│ Invalid'), wide.replace('> Setup', '> Global'),
                    narrow.replace('Space Actions', 'E Export'), wide + '\nPassword:',
                    wide.replace('  Setup   beta', '> Setup   beta'), actions.replace('Inspect:', 'Delete:'),
                    actions.replace('Enter Select', 'X Delete'), inspect,
                    *(actions.replace('> V Details', '> ' + name) for name in
                      ('X Delete', 'C Copy', 'I Import preview', 'D Live diff', 'O File diff'))):
            with self.assertRaises(mod['Refused']):
                permit(bad, 'Enter')
        for bad in (wide.splitlines()[0], wide.replace('STATUS', 'unknown'),
                    inspect.replace('/ INSPECT', '/ DIFF'), actions + '\nDo you confirm?'):
            with self.assertRaises(mod['Refused']):
                permit(bad, 'Down')

    def start_manager(self):
        self.env['LC_ALL'] = 'C.UTF-8'
        self.start()
        entry = self.home / 'lab.py'
        lib = Path(__file__).resolve().parents[1] / 'lib'
        entry.write_text(f"import sys, pathlib; sys.path.insert(0, {str(lib)!r})\n"
                         "import persona_manager as pm\n"
                         "pm.ps.list_snapshots = lambda **kw: [dict(store='Setup', namespace='lab', "
                         "path=pathlib.Path('lab.json'), valid=True, note='', exported_at='today', "
                         "skills=1, size=6)]\n"
                         "pm.manage(None, pathlib.Path('.'), pathlib.Path('absent'))\n")
        self.mux('logs', 'send-keys', '-t', '%0', sys.executable + ' -IB lab.py', 'Enter')
        for _ in range(120):
            if 'Space Actions' in self.screen():
                break
            time.sleep(.025)
        self.assertIn('Space Actions', self.screen())

    def test_manager_menu_is_bound_and_one_use(self):
        self.start_manager()
        self.call('claim', 'logs', 'driver', 'auto', deny=True)
        self.call('menu', 'logs', 'driver', 'x', deny=True)
        turn = self.call('menu', 'logs', 'driver', 'Space')
        proof = {'claim': turn['claim']}
        self.call('press', 'logs', data=proof, deny=True)
        self.assertNotIn('lab.json', (self.root / 'inventory.json').read_text())
        time.sleep(2)
        self.call('press', 'logs', data=proof)
        self.call('press', 'logs', data=proof, deny=True)
        self.assertRegex(self.screen(), r'^(?:Persona > Actions > | TBO PERSONA MANAGER / ACTIONS)')
        turn = self.call('menu', 'logs', 'driver', 'Enter')
        self.mux('logs', 'send-keys', '-t', '%0', 'Down')
        time.sleep(2)
        self.call('press', 'logs', data={'claim': turn['claim']}, deny=True)
        self.assertRegex(self.screen(), r'^(?:Persona > Actions > | TBO PERSONA MANAGER / ACTIONS)')

    def test_manager_stop_and_recovery(self):
        self.start_manager()
        turn = self.call('menu', 'logs', 'driver', 'Space')
        rev = str(self.call('stop', 'logs')['revision'])
        time.sleep(2)
        self.call('press', 'logs', data={'claim': turn['claim']}, deny=True)
        self.assertIn('Space Actions', self.screen())
        self.call('recover', 'logs', rev)
        self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'stopped')
