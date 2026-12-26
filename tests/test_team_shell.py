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
        return json.loads(p.stdout)

    def mux(self, name, *args, check=True):
        return subprocess.run(['tmux', '-S', str(self.root / (name + '.sock')), '-f', '/dev/null', *args],
                              cwd=self.home, env=self.env, capture_output=True, text=True,
                              check=check, timeout=3).stdout.rstrip()

    def start(self, name='logs'):
        self.call('reserve', name, 'audit', 'operator')
        self.mux(name, 'new-session', '-d', '-s', name, '/bin/bash', '--noprofile', '--norc', '-i')
        self.addCleanup(self.mux, name, 'kill-server', check=False)
        self.call('bind', name)
        self.assertEqual(self.call('status')['sessions'][name]['state'], 'detached')
        master, slave = pty.openpty()
        self.display = master
        self.addCleanup(os.close, master)
        try:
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
        return self.call('claim', 'logs', 'driver', mode)['claim']

    def packet(self, claim, text='printf OK'):
        return dict(claim=claim, prompt='lab$ ', text=text, delay=1)

    def test_literal_manual_stop_and_recovery(self):
        self.start()
        token = self.claim()
        self.call('claim', 'logs', 'second', 'auto', deny=True)
        self.call('stop', 'logs')
        self.call('type', 'logs', data=self.packet(token), deny=True)
        self.call('claim', 'logs', 'driver', 'manual', deny=True)
        self.assertEqual(self.screen(), 'lab$')
        status = self.call('status')
        rev = str(status['revision'])
        self.assertNotIn(token, json.dumps(status))
        self.assertTrue(status['sessions']['logs']['hasClaim'])
        proof = self.call('recovery-id', 'logs', rev)
        self.assertEqual(proof, {'claim': token})
        self.call('resume', 'logs', rev, deny=True)
        self.call('recover', 'logs', 'wrong', data=proof, deny=True)
        self.call('recover', 'logs', rev, deny=True)
        self.call('recover', 'logs', rev, data={'claim': '0' * 32}, deny=True)
        current = self.call('recover', 'logs', rev, data=proof)['revision']
        item = self.call('status')['sessions']['logs']
        self.assertEqual(item['guard'], 'stopped')
        self.assertFalse(item['hasClaim'])
        self.call('claim', 'logs', 'driver', 'manual', deny=True)
        self.call('resume', 'logs', rev, deny=True)
        self.call('resume', 'logs', str(current))
        self.call('type', 'logs', data=self.packet(token), deny=True)
        text = "printf '%s' 'a;b'"
        packet = self.packet(self.claim(), text)
        self.call('type', 'logs', data=packet)
        self.call('submit', 'logs', data=packet, deny=True)
        self.assertEqual(self.screen(), 'lab$ ' + text)
        self.assertNotIn(text, (self.root / 'inventory.json').read_text())

    def test_stale_claim_with_current_revision(self):
        self.start()
        old = {'claim': self.claim()}
        rev = str(self.call('status')['revision'])
        self.call('recovery-id', 'logs', rev, deny=True)
        rev = self.call('recover', 'logs', rev, data=old)['revision']
        self.call('resume', 'logs', str(rev))
        current = self.claim()
        rev = str(self.call('stop', 'logs')['revision'])
        self.call('recover', 'logs', rev, data=old, deny=True)
        self.assertEqual(self.call('recovery-id', 'logs', rev), {'claim': current})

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
        self.start()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            result = list(pool.map(lambda n: self.invoke('claim', 'logs', n, 'manual'), ['a', 'b']))
        self.assertEqual(sorted(p.returncode for p in result), [0, 2])

    def test_auto_delay_and_one_use(self):
        self.start()
        data = self.packet(self.claim('auto'), 'echo DONE')
        self.assertFalse(self.call('type', 'logs', data=data)['submitted'])
        self.assertEqual(self.screen(), 'lab$ echo DONE')
        self.assertNotIn('echo DONE', (self.root / 'inventory.json').read_text())
        self.call('submit', 'logs', data=data, deny=True)
        self.call('type', 'logs', data=data, deny=True)
        time.sleep(2)
        self.assertTrue(self.call('submit', 'logs', data=data)['submitted'])
        self.call('submit', 'logs', data=data, deny=True)
        self.assertEqual(self.screen().splitlines(), ['lab$ echo DONE', 'DONE', 'lab$'])

    def test_changed_packet_same_line(self):
        self.start()
        data = self.packet(self.claim('auto'), 'echo NEVER')
        self.call('type', 'logs', data=data)
        time.sleep(2)
        self.call('submit', 'logs', data=dict(data, prompt='lab$', text=' echo NEVER'), deny=True)
        self.assertEqual(self.screen(), 'lab$ echo NEVER')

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
                module['submit'](registry, server, data)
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
            module['submit'](registry, server, data)
        self.call('submit', 'logs', data=data, deny=True)
        self.assertEqual(self.screen().splitlines(), ['lab$ echo ONCE', 'ONCE', 'lab$'])

    def test_impossible_budget(self):
        self.start()
        self.mux('logs', 'resize-window', '-x', '180', '-y', '24')
        data = dict(self.packet(self.claim('auto'), 'x' * 119), delay=1000)
        self.call('type', 'logs', data=data, deny=True)
        self.assertEqual(self.screen(), 'lab$')

    def test_marker_at_new_prompt(self):
        self.start()
        data = self.packet(self.claim('auto'))
        self.mux('logs', 'send-keys', '-t', '%0', '#stop-hermes CANARY728', 'Enter')
        result = self.call('type', 'logs', data=data, deny=True)
        self.assertNotIn('CANARY728', str(result))
        self.assertEqual(self.screen().splitlines()[-1], 'lab$')

    def test_inventory_drift_before_enter(self):
        self.start()
        data = self.packet(self.claim('auto'))
        self.call('type', 'logs', data=data)
        self.call('reserve', 'drift', 'demo', 'agent')
        time.sleep(2)
        self.call('submit', 'logs', data=data, deny=True)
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
            self.call('reserve', 'drift', 'demo', 'agent')
            self.assertEqual(job.result().returncode, 2)
        self.assertEqual(self.screen(), 'lab$ a')

    def test_mismatch_and_controls(self):
        self.start()
        self.call('claim', 'logs', 'a', 'observe', deny=True)
        token = self.claim()
        for text in ['x\n', 'x\r', 'x\t', 'x' * 200]:
            self.call('type', 'logs', data=self.packet(token, text), deny=True)

    def test_wrong_input(self):
        self.start()
        token = self.claim()
        self.mux('logs', 'send-keys', '-t', '%0', 'user-input')
        self.call('type', 'logs', data=self.packet(token), deny=True)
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
        self.call('submit', 'logs', data=data, deny=True)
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
        self.call('claim', 'logs', 'driver', 'manual', deny=True)

    def test_unsafe_registry(self):
        self.root.chmod(0o755)
        self.call('status', deny=True)
        self.root.chmod(0o700)
        (self.root / 'inventory.json').chmod(0o644)
        self.call('status', deny=True)

    def revision(self):
        return str(self.call('status')['revision'])

    def bar(self, name='logs'):
        return self.mux(name, 'show-options', '-qv', '-t', '$0', 'status-format[0]')

    def test_pair_turn_and_restore(self):
        self.start()
        original = self.mux('logs', 'show-options', '-gv', 'status-format[0]')
        self.call('pair', 'logs', 'alex', '30', self.revision())
        self.assertIn('DRIVER: ALEX | 30 ms | 1 session', self.bar())
        self.call('claim', 'logs', 'driver', 'manual', deny=True)
        rev = self.revision()
        token = self.call('give', 'logs', 'driver', 'manual', rev)['claim']
        self.assertIn('DRIVER: HERMES', self.bar())
        self.call('type', 'logs', data=dict(self.packet(token, 'echo ok'), delay=30))
        self.assertIn('DRIVER: ALEX', self.bar())
        self.assertEqual(self.screen(), 'lab$ echo ok')
        self.call('give', 'logs', 'driver', 'manual', rev, deny=True)
        self.call('unpair', 'logs', self.revision())
        self.assertEqual(self.bar(), '')
        self.assertEqual(self.mux('logs', 'show-options', '-gv', 'status-format[0]'), original)

    def test_pair_auto_turn_at_30_ms(self):
        self.start()
        self.call('pair', 'logs', 'alex', '30', self.revision())
        token = self.call('give', 'logs', 'driver', 'auto', self.revision())['claim']
        data = dict(self.packet(token, 'echo READY'), delay=30)
        self.assertFalse(self.call('type', 'logs', data=data)['submitted'])
        self.assertIn('DRIVER: HERMES | 30 ms', self.bar())
        self.assertEqual(self.screen(), 'lab$ echo READY')
        time.sleep(2)
        self.assertTrue(self.call('submit', 'logs', data=data)['submitted'])
        self.assertIn('DRIVER: ALEX | 30 ms', self.bar())
        self.assertFalse(self.call('status')['sessions']['logs']['hasClaim'])
        self.call('submit', 'logs', data=data, deny=True)
        self.assertEqual(self.screen().splitlines(), ['lab$ echo READY', 'READY', 'lab$'])

    def test_pair_auto_rejects_mismatched_speed_before_typing(self):
        self.start()
        self.call('pair', 'logs', 'alex', '30', self.revision())
        token = self.call('give', 'logs', 'driver', 'auto', self.revision())['claim']
        data = dict(self.packet(token, 'echo READY'), delay=31)
        self.call('type', 'logs', data=data, deny=True)
        self.assertEqual(self.screen(), 'lab$')
        self.assertEqual(self.call('status')['sessions']['logs']['delay'], 30)

    def test_pair_take_pending_and_stop(self):
        self.start()
        self.call('pair', 'logs', 'operator', '1', self.revision())
        token = self.call('give', 'logs', 'driver', 'auto', self.revision())['claim']
        data = self.packet(token, 'echo WAIT')
        self.call('type', 'logs', data=data)
        self.call('take', 'logs')
        self.assertIn('DRIVER: OPERATOR', self.bar())
        time.sleep(2)
        self.call('submit', 'logs', data=data, deny=True)
        self.assertEqual(self.screen(), 'lab$ echo WAIT')
        self.call('stop', 'logs')
        self.call('take', 'logs', deny=True)
        self.call('give', 'logs', 'driver', 'auto', self.revision(), deny=True)
        self.assertIn('STOPPED', self.bar())
        self.assertEqual(self.call('status')['sessions']['logs']['guard'], 'stopped')

    def test_pair_scope_and_count(self):
        self.start()
        self.call('pair', 'logs', 'operator', '100', self.revision())
        self.start('review')
        self.assertIn('2 sessions', self.bar())
        self.assertEqual(self.bar('review'), '')
        self.mux('review', 'set-option', '-t', '$0', 'status-format[0]', 'custom')
        self.call('pair', 'review', 'alex', '100', self.revision(), deny=True)
        self.assertEqual(self.bar('review'), 'custom')
        self.call('pair', 'logs', 'hermes', '100', self.revision(), deny=True)
        self.call('pair', 'logs', 'bad#name', '100', self.revision(), deny=True)
        self.call('pair', 'logs', 'alex', '200', self.revision())
        self.assertIn('ALEX | 200 ms', self.bar())
        self.mux('logs', 'set-option', '-t', '$0', 'status-format[0]', 'mine')
        self.call('give', 'logs', 'driver', 'manual', self.revision(), deny=True)
        self.assertEqual(self.bar(), 'mine')

    def test_pair_client_sees_driver_and_take_interrupts_typing(self):
        import select

        def visible(label):
            end = time.monotonic() + 2
            output = b''
            while time.monotonic() < end:
                if select.select([self.display], [], [], .1)[0]:
                    output += os.read(self.display, 16384)
                    if label in output:
                        return
            self.fail('missing driver on attached tmux client')

        self.start()
        self.call('pair', 'logs', 'alex', '500', self.revision())
        visible(b'ALEX')
        token = self.call('give', 'logs', 'driver', 'manual', self.revision())['claim']
        visible(b'HERMES')
        data = dict(self.packet(token, 'abc'), delay=500)
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.invoke, 'type', 'logs', data=data)
            for _ in range(40):
                if self.screen() == 'lab$ a':
                    break
                time.sleep(.025)
            self.call('take', 'logs')
            self.assertEqual(job.result().returncode, 2)
        visible(b'ALEX')
        self.assertEqual(self.screen(), 'lab$ a')
        self.assertFalse(self.call('status')['sessions']['logs']['hasClaim'])
