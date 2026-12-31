"""Mode, content, output and recovery rules of the Team Shell guard."""
import concurrent.futures
import contextlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

if __package__:
    from . import test_team_shell as base
else:
    import test_team_shell as base

READS = r'''
hostname && id -un && uname -s
systemctl --failed --no-legend --plain --no-pager | awk 'NR<=8 {print $1,$3,$4} END {print "total",NR}'
systemctl show nginx.service -p ActiveState,SubState,Result,NRestarts,ExecMainStartTimestamp
systemctl is-system-running
systemctl list-jobs --no-legend --no-pager | head -8
journalctl -u nginx --since '24 hours ago' -p warning -n 100 -o short-iso --no-pager | awk '/^[0-9]/{print $1}' | tail -6
journalctl --list-boots --no-pager | tail -3
df -hP / /var
date -Is
free -h
swapon --show=SIZE,USED
dmesg --level=err,warn | tail -200 | grep -Eio 'out of memory|oom-kill|I/O error' | sort | uniq -c
cat /proc/pressure/{cpu,memory,io}
ip -br link | head -8
ss -Hlnt 'sport = :443'
timedatectl show -p NTPSynchronized
stat -c '%y %a %U:%G' /etc/hosts
rpm -qa --last | head
dpkg-query -W bash
tail -500 /var/log/dpkg.log | awk '$3=="upgrade" {print $1,$2,$4}' | tail -6
aa-status --enabled; echo $?
ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head -6
findmnt -rn -O ro -o TARGET,FSTYPE | head -8
iostat -xz 1 3
firewall-cmd --state
find /var/log -maxdepth 1 -name '*.log' 2>/dev/null | wc -l
kubectl -n web get pods
postqueue -p | tail -1
sed -n 1,20p /etc/hosts
/usr/bin/uptime
lvs --noheadings
apt list --installed
sudo id
sudo -n journalctl -u nginx -n 30 --no-pager
sudo journalctl -u nginx --no-pager | grep -i 'failed password' | tail -5
sudo tail -50 /var/log/nginx/error.log
sudo tail -n 5 /var/log/nginx/*.log
sudo ss -tlnp
sudo grep -rn listen /etc/nginx
sudo ls -la /root/.ssh /etc/ssl/private
sudo stat /etc/shadow
sudo cat /etc/passwd /etc/ssh/ssh_host_rsa_key.pub
sudo postqueue -p
sudo nginx -t
nginx -t
'''.strip().splitlines()

REVIEW = r'''
rm -rf /srv/example
systemctl restart nginx
systemctl -q restart nginx
systemctl -p ActiveState restart nginx
systemctl --type service restart
systemctl -H other status nginx
sudo
sudo -i
sudo -s
sudo -u postgres id
sudo -nu postgres id
sudo sudo id
sudo X=1 id
sudo bash -c id
sudo sed -i s/a/b/ /etc/hosts
sudo systemctl restart nginx
sudo cp a b
sudo journalctl --rotate
sudo find / -delete
sudo tail /var/log/x | sudo tee /etc/hosts
sudo dnf --setopt=pluginpath=/tmp/x list
sudo dnf --config=/tmp/x list
sudo nginx
sudo nginx -s reload
sudo nginx -t -c /tmp/x
sudo nginx -T
sudo cat /etc/shadow
sudo cat /etc//shadow-
sudo cat /etc/{hosts,shadow}
sudo cat /etc/sh*
sudo cat /etc/s?adow
sudo cat /etc/[s]hadow
sudo getent shadow
cd /etc && sudo cat gshadow
sudo cat /root/.ssh/id_ed25519
sudo cat /root/.ssh/*
sudo cat /etc/ssh/ssh_host_rsa_key
sudo cat /etc/ssl/private/site.pem
sudo head /etc/letsencrypt/live/x/privkey.pem
sudo cat /srv/app/.env
sudo cat /srv/app/.env.production
sudo cat /srv/app/.e*
sudo cat /proc/1/environ
sudo cat /run/secrets/db
sudo grep -r password /etc
sudo grep -R x /
sudo grep -rn x
sudo grep --recursive x .
sudo grep --dereference-r x /root
sudo grep -d recurse x /etc
sudo cat /dev/sda
cd /etc && sudo cat sh*
sudo grep -r x /home/bob
sudo grep -r x /etc/nginx/..
sudo grep -r x /etc/nginx ssl
sudo du --files0-from=/etc/shadow
sudo find -files0-from /etc/shadow
cat /etc/shadow
cat ~/.ssh/id_rsa
cat .env
bash -c id
echo x > /tmp/f
echo x >>/tmp/f
cat < /etc/hosts
echo $(id)
echo "$(id)"
echo `id`
echo $HOME
uptime & id
find /tmp -delete
find /tmp -exec rm {} +
find /tmp -{delete,name}
sort -o /etc/hosts /etc/hosts
sort -ro /etc/hosts /etc/hosts
sort --outp=/etc/hosts /etc/hosts
uniq a b
awk 'BEGIN {system("id")}'
awk '{print > "/tmp/f"}'
awk '{print | "sh"}'
awk '{print "}" > "/tmp/f"}'
awk '{print ";" >> "/tmp/f"}'
apt list -o Dir::Log=/tmp/x
apt-cache -c=/tmp/x show bash
lvs --config 'log{file="/tmp/x"}'
pvs --conf x
rpm -qa --pipe sh
rpm -q --eval x
sysctl --system
dpkg -l x -r y
/bin/../tmp/cat x
{touch,x}
cat a |& sh
docker exec x sh
kubectl --server=https://x get pods
awk -f prog.awk
sed -i s/a/b/ f
sed -n 'w /tmp/f' f
journalctl --rotate
journalctl --vacuum-time=1d
journalctl --rot
dmesg -c
dmesg -Tc
date -s 2020-01-01
date 010101012020
hostname other
hostnamectl hostname other
timedatectl set-ntp true
swapon -a
swapon --show -a
ip link set eth0 down
ip l s eth0 down
ip addr flush dev eth0
ip -b /tmp/f
ss -K dst 192.0.2.1
rpm -e bash
rpm -i x.rpm
rpm --import key
kubectl delete pod x
kubectl -n web delete pod x
kubectl get secret x
kubectl get --raw /x
postqueue -f
postconf a=b
postconf -e a=b
sysctl -w vm.swappiness=1
sysctl vm.swappiness=1
crontab -r
firewall-cmd --reload
printf -v 'a[$(id)]' x
X=1 id
/tmp/id
xargs rm
curl https://example.org
ssh lab id
{ id; }
(id)
id # note
echo 'open
id |
| id
'''.strip().splitlines()


class Pure(unittest.TestCase):
    def setUp(self):
        self.mod = runpy.run_path(str(base.SCRIPT))

    def test_documented_diagnostics_are_known_reads(self):
        for line in READS:
            with self.subTest(line=line):
                self.assertTrue(self.mod['known_read'](line))

    def test_everything_else_needs_review(self):
        for line in REVIEW:
            with self.subTest(line=line):
                self.assertFalse(self.mod['known_read'](line))

    def test_text_that_bash_or_ssh_would_rewrite_is_refused(self):
        check = self.mod['check_text']
        for line in ('echo !!', 'echo "hi!$"', 'ls !ls', '^a^b', "awk '!seen[$0]++' f", 'x !-1',
                     'echo #stop-hermes'):
            with self.subTest(line=line), self.assertRaises(self.mod['Refused']):
                check(line, False)
        with self.assertRaises(self.mod['Refused']):
            check('~.', True)
        for line in ('[ a != b ]', 'echo hi !', 'ls ~', 'kubectl -n my-hermes get pods'):
            check(line, True)
        check('~/bin/tool', False)

    def test_only_a_bash_user_prompt_can_be_pinned(self):
        server = self.mod['Server'](type('Root', (), {'root': Path('/x')})(), 'logs')
        server.cmd = 'ssh'
        server.client = mock.Mock(return_value='42:77:%0:ssh:18:92')
        server.cursor = (5, 6, 90, 24, 4)
        server.line = mock.Mock()
        for prompt, code in (('mysql> ', 'unsafe_prompt'), ('>>> ', 'unsafe_prompt'),
                             ('root@h:~# ', 'root_prompt'), ('Password$ ', 'unsafe_prompt')):
            with self.assertRaises(self.mod['Refused']) as caught:
                server.attend({}, prompt)
            self.assertEqual(caught.exception.code, code)
        row = {}
        server.attend(row, 'me@h:~$ ')
        self.assertEqual(row['seen'], [10, 90, 24])


@unittest.skipUnless(sys.platform == 'linux' and shutil.which('tmux'), 'requires Linux and tmux')
class Policy(unittest.TestCase):
    setUp = base.TeamShell.setUp
    invoke = base.TeamShell.invoke
    call = base.TeamShell.call
    mux = base.TeamShell.mux
    screen = base.TeamShell.screen
    claim = base.TeamShell.claim
    packet = base.TeamShell.packet

    def start(self, name='logs', mode='debug'):
        base.TeamShell.start(self, name, mode)

        def drain(display=self.display):
            # Consume the client display like a real terminal.
            with contextlib.suppress(OSError):
                while os.read(display, 65536):
                    pass

        threading.Thread(target=drain, daemon=True).start()

    def keys(self, *keys, until='lab$'):
        self.mux('logs', 'send-keys', '-t', '%0', *keys)
        time.sleep(.1)
        for _ in range(80):
            if self.screen().endswith(until):
                return
            time.sleep(.025)
        self.fail(self.screen())

    def turn(self, text, mode='auto', **extra):
        return dict(prompt='lab$ ', text=text, delay=1, **extra)

    def run_line(self, text, **extra):
        data = self.turn(text, **extra)
        data['claim'] = self.call('type', 'logs', 'driver', 'auto', data=data)['claim']
        time.sleep(2)
        self.call('submit', 'logs', data['claim'])
        time.sleep(.2)
        return data

    def guard(self, name='logs'):
        return self.call('status')['sessions'][name]

    # Modes ------------------------------------------------------------
    def test_mode_limits_the_claim(self):
        self.start()
        for mode, allowed in (('observe', ()), ('debug', ('auto',)), ('teaching', ('auto',))):
            self.call('mode', 'logs', mode)
            self.assertEqual(self.guard()['mode'], mode)
            self.call('type', 'logs', 'driver', 'manual', data=self.turn('id'), deny='usage')
            for value in ('manual', 'auto'):
                if value in allowed:
                    self.call('claim', 'logs', 'driver', value)
                    rev = str(self.call('stop', 'logs')['revision'])
                    rev = str(self.call('recover', 'logs', rev)['revision'])
                    self.call('resume', 'logs', rev)
                else:
                    self.call('claim', 'logs', 'driver', value, deny='mode_mismatch')
        for mode in ('pair', 'manual'):
            self.call('mode', 'logs', mode, deny='usage')
            self.call('handoff', 'logs', mode, deny='usage')
        self.assertEqual(self.guard()['mode'], 'teaching')

    def test_mode_is_required_and_fixed_during_a_claim(self):
        self.call('reserve', 'logs', 'audit', 'operator')
        self.call('cancel', 'logs', str(self.call('status')['revision']))
        self.start(mode=None)
        self.call('claim', 'logs', 'driver', 'auto', deny='mode_mismatch')
        self.call('mode', 'logs', 'teaching')
        self.call('claim', 'logs', 'driver', 'auto')
        self.call('mode', 'logs', 'debug', deny='claim_active')

    def test_refused_turn_reports_that_nothing_was_typed(self):
        self.start()
        self.call('mode', 'logs', 'observe')
        self.assertIs(self.call('type', 'logs', 'driver', 'auto', data=self.turn('id'),
                                deny='mode_mismatch').get('typed'), False)

    # Content ----------------------------------------------------------
    def test_automatic_enter_needs_approval_outside_known_reads(self):
        self.start()
        refused = self.call('type', 'logs', 'driver', 'auto', data=self.turn('touch made'), deny='needs_approval')
        self.assertIs(refused['typed'], False)
        self.assertIn('"choices":["Yes","No"]', refused['hint'])
        self.assertEqual(self.screen(), 'lab$')
        self.assertEqual(self.guard()['guard'], 'idle')
        self.call('type', 'logs', 'driver', 'auto', data=self.turn('touch made', approved='yes'),
                  deny='bad_packet')
        self.run_line('touch made', approved=True)
        self.assertTrue((self.home / 'made').exists())

    def test_approval_answers_one_refusal_once(self):
        self.start()

        def refuse(line, **extra):
            result = self.call('type', 'logs', 'driver', 'auto', data=self.turn(line, **extra), deny='needs_approval')
            self.assertFalse(result['typed'])

        refuse('touch made', approved=True)  # Never on the first attempt.
        refuse('touch other', approved=True)  # Not for a changed line.
        self.run_line('touch other', approved=True)
        refuse('touch other', approved=True)  # Used up.
        self.run_line('uptime', approved=True)  # A read needs none and ends the question.
        refuse('touch other', approved=True)
        self.call('stop', 'logs')
        self.call('resume', 'logs', str(self.call('status')['revision']))
        refuse('touch other', approved=True)
        self.assertFalse((self.home / 'made').exists())

    def test_entry_from_retired_manual_mode(self):
        """An older register stays readable, but such an entry gets no input until a current mode is agreed."""
        self.start()
        path = self.root / 'inventory.json'
        db = json.loads(path.read_text())
        db['sessions']['logs']['mode'] = 'manual'
        path.write_text(json.dumps(db))
        self.assertEqual(self.guard()['mode'], 'manual')
        self.call('type', 'logs', 'driver', 'auto', data=self.turn('id'), deny='mode_mismatch')
        self.assertEqual(self.screen(), 'lab$')
        self.call('mode', 'logs', 'debug')
        self.run_line('id')

    def test_history_expansion_never_reaches_the_shell(self):
        self.start()
        self.keys('echo FIRST', 'Enter')
        self.call('type', 'logs', 'driver', 'auto', data=self.turn('echo !!', approved=True), deny='bad_text')
        self.assertEqual(self.screen().splitlines()[-1], 'lab$')

    # Claim and type in one call ---------------------------------------
    def test_refusal_before_first_key_returns_the_claim(self):
        self.start()
        self.mux('logs', 'send-keys', '-t', '%0', 'mine')
        time.sleep(.1)
        self.assertIs(self.call('type', 'logs', 'driver', 'auto', data=self.turn('id'),
                                deny='line_mismatch')['typed'], False)
        self.assertEqual((self.guard()['guard'], self.guard()['hasClaim']), ('idle', False))
        self.assertEqual(self.screen(), 'lab$ mine')

    def test_interruption_after_first_key_keeps_the_claim(self):
        self.start()
        data = dict(self.turn('uptime'), delay=400)
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.invoke, 'type', 'logs', 'driver', 'auto', data=data)
            for _ in range(80):
                if self.screen() == 'lab$ u':
                    break
                time.sleep(.025)
            self.mux('logs', 'send-keys', '-t', '%0', 'X')
            result = json.loads(job.result().stdout)
        self.assertEqual((result['code'], result['typed']), ('line_mismatch', True))
        self.assertEqual((self.guard()['guard'], self.guard()['hasClaim']), ('typing', True))

    def test_parallel_status_does_not_interrupt_typing(self):
        self.start()
        data = dict(self.turn('uptime -s'), delay=60)
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.invoke, 'type', 'logs', 'driver', 'auto', data=data)
            while not job.done():
                self.call('status')
        self.assertEqual(job.result().returncode, 0, job.result().stdout)

    # Output -----------------------------------------------------------
    def test_prompt_returns_only_a_clean_cursor_row(self):
        self.start()
        self.keys('echo PRIVATE', 'Enter')
        self.assertEqual(self.call('prompt', 'logs'), {'prompt': 'lab$ '})
        self.mux('logs', 'send-keys', '-t', '%0', 'pending')
        time.sleep(.1)
        self.assertNotIn('pending', str(self.call('prompt', 'logs', deny='unsafe_prompt')))

    def test_read_starts_at_the_last_command(self):
        self.start()
        self.keys('echo PRIVATE', 'Enter')
        self.call('read', 'logs', '20', deny='nothing_shared')
        self.run_line('echo ONE')
        self.assertEqual(self.call('read', 'logs', '20')['lines'], ['lab$ echo ONE', 'ONE', 'lab$'])
        self.run_line('echo TWO')
        result = self.call('read', 'logs', '20')
        self.assertEqual(result['lines'], ['lab$ echo TWO', 'TWO', 'lab$'])
        self.assertTrue(result['atPrompt'] and result['untrusted'])
        short = self.call('read', 'logs', '1')
        self.assertEqual((short['lines'], short['truncated']), (['lab$'], True))
        for bad in ('0', '201', 'x', '-1'):
            self.call('read', 'logs', bad, deny='bad_request')
        self.call('stop', 'logs')
        self.call('read', 'logs', '20', deny='stopped')

    def test_read_masks_obvious_secrets(self):
        self.start()
        self.run_line("echo 'db_password=CANARY1 user=bob'")
        result = self.call('read', 'logs', '20')
        self.assertNotIn('CANARY1', str(result))
        self.assertIn('user=bob', str(result))
        self.assertGreater(result['masked'], 0)

    # Boundaries -------------------------------------------------------
    def test_long_output_does_not_end_the_session(self):
        self.start()
        self.run_line('seq 1 600')
        self.assertEqual(len(self.call('read', 'logs', '200')['lines']), 200)
        self.run_line('echo NEXT')
        self.assertEqual(self.call('read', 'logs', '9')['lines'][1], 'NEXT')

    def test_full_history_buffer_blocks(self):
        self.start()
        self.keys('seq 1 2500', 'Enter')
        self.call('claim', 'logs', 'driver', 'auto', deny='history_limit')

    def test_shell_marker_stops_until_explicit_resume(self):
        self.start()
        self.run_line('echo ONE')
        self.keys('#stop-hermes', 'Enter')
        for _ in range(2):
            self.keys('true', 'Enter')
            self.call('claim', 'logs', 'driver', 'auto', deny='marker_present')
        rev = str(self.call('stop', 'logs')['revision'])
        self.call('resume', 'logs', rev)
        self.run_line('echo BACK')

    def test_similar_names_are_not_markers(self):
        self.start()
        self.keys('echo my-hermes', 'Enter')
        self.run_line('echo NEXT')

    def test_clear_and_resize_do_not_block_a_local_shell(self):
        self.start()
        self.run_line('seq 1 60')
        self.keys('clear', 'Enter')
        self.run_line('echo CLEARED')
        self.mux('logs', 'resize-window', '-x', '100', '-y', '20')
        self.run_line('echo RESIZED')

    # Inventory --------------------------------------------------------
    def test_dead_unbound_server_can_be_cancelled(self):
        self.start()
        self.call('reserve', 'two', 'audit', 'operator')
        self.mux('two', 'new-session', '-d', '-s', 'two', '/bin/bash', '--noprofile', '--norc', '-i')
        self.addCleanup(self.mux, 'two', 'kill-server', check=False)
        rev = str(self.call('status')['revision'])
        self.call('cancel', 'two', rev, deny='server_alive')
        self.mux('two', 'send-keys', '-t', '%0', 'exit', 'Enter')
        time.sleep(.6)
        self.assertTrue((self.root / 'two.sock').exists())
        self.call('cancel', 'two', rev)
        self.assertFalse((self.root / 'two.sock').exists())
        self.claim('auto')

    def test_closed_removes_its_socket_and_frees_the_name(self):
        self.start()
        self.keys('true', 'Enter')
        self.mux('logs', 'send-keys', '-t', '%0', 'exit', 'Enter')
        time.sleep(.6)
        self.call('closed', 'logs')
        self.assertFalse((self.root / 'logs.sock').exists())
        self.call('reserve', 'logs', 'audit', 'operator')

    def test_reserve_replaces_only_a_dead_socket(self):
        self.mux('logs', 'new-session', '-d', '-s', 'logs')
        self.addCleanup(self.mux, 'logs', 'kill-server', check=False)
        self.call('reserve', 'logs', 'audit', 'operator', deny='server_alive')
        self.mux('logs', 'kill-server')
        time.sleep(.2)
        self.call('reserve', 'logs', 'audit', 'operator')
        (self.root / 'other.sock').write_text('note')
        self.call('reserve', 'other', 'audit', 'operator', deny=True)
        self.assertTrue((self.root / 'other.sock').exists())

    def state(self, name):
        return self.call('status')['sessions'][name]['state']

    def open_two(self):
        self.mux('two', 'new-session', '-d', '-s', 'two', '/bin/bash', '--noprofile', '--norc', '-i')
        self.addCleanup(self.mux, 'two', 'kill-server', check=False)

    def test_only_an_open_terminal_blocks(self):
        self.start()
        self.call('reserve', 'two', 'audit', 'operator')
        self.assertEqual(self.state('two'), 'waiting')
        self.run_line('echo WAITING')  # nothing runs for it, so it blocks nobody
        path = self.root / 'inventory.json'
        db = json.loads(path.read_text())
        db['sessions']['two']['checked'] -= 600
        path.write_text(json.dumps(db))
        self.assertEqual(self.state('two'), 'ended')  # nobody joined within ten minutes
        self.open_two()
        self.assertEqual(self.state('two'), 'joined')
        for args in (('reserve', 'three', 'audit', 'operator'), ('claim', 'logs', 'driver', 'auto')):
            hint = self.call(*args, deny='inventory_unresolved')['hint']
            self.assertIn('two (joined)', hint)
            self.assertIn(f'tmux -S {self.root}/two.sock attach', hint)
        self.mux('two', 'kill-server')
        time.sleep(.3)
        self.assertEqual(self.state('two'), 'ended')
        self.run_line('echo ENDED')

    def test_reserve_clears_entries_without_a_terminal(self):
        self.start()
        self.call('reserve', 'two', 'audit', 'operator')
        self.open_two()
        for name in ('logs', 'two'):  # one handed over before, one never
            self.mux(name, 'kill-server')
        time.sleep(.3)
        before = (self.root / 'inventory.json').read_bytes()
        self.assertEqual((self.state('logs'), self.state('two')), ('ended', 'ended'))
        self.assertEqual((self.root / 'inventory.json').read_bytes(), before)  # status only reads
        self.assertTrue((self.root / 'two.sock').exists())
        # The name of an ended session is free again, and so is a reservation nobody joined.
        self.assertEqual(self.call('reserve', 'logs', 'audit', 'operator')['cleared'], ['logs', 'two'])
        self.assertFalse((self.root / 'two.sock').exists())
        self.assertEqual(self.call('reserve', 'logs', 'audit', 'operator')['cleared'], ['logs'])
        self.assertEqual(list(self.call('status')['sessions']), ['logs'])

    def test_reserve_keeps_open_and_replaced_terminals(self):
        self.start()
        self.assertNotIn('cleared', self.call('reserve', 'two', 'audit', 'operator'))
        self.assertEqual(self.state('logs'), 'attached')
        self.mux('logs', 'kill-server')
        time.sleep(.2)
        self.mux('logs', 'new-session', '-d', '-s', 'logs')  # replaced under the same path
        self.assertEqual(self.state('logs'), 'unknown')
        self.assertIn('logs (unknown)', self.call('reserve', 'three', 'audit', 'operator',
                                                  deny='inventory_unresolved')['hint'])
        self.assertIn('logs', self.call('status')['sessions'])

    def test_late_join_of_a_cleared_reservation_is_named(self):
        self.call('reserve', 'two', 'audit', 'operator')
        self.call('reserve', 'logs', 'audit', 'operator')
        self.open_two()
        self.assertEqual(self.call('status')['untracked'], 1)
        hint = self.call('reserve', 'three', 'audit', 'operator', deny='inventory_unresolved')['hint']
        self.assertIn('two (no entry)', hint)
        self.assertIn(f'tmux -S {self.root}/two.sock attach', hint)

    def test_reserve_takes_over_after_a_replaced_pod(self):
        self.start()
        self.claim('auto')
        path = self.root / 'inventory.json'

        def move():
            db = json.loads(path.read_text())
            db['host'] = 'gateway-old-pod'
            path.write_text(json.dumps(db))
        move()
        self.call('reserve', 'two', 'audit', 'operator', deny='host_changed')  # its terminal is open here
        self.assertEqual(json.loads(path.read_text())['host'], 'gateway-old-pod')
        self.mux('logs', 'kill-server')
        time.sleep(.3)
        self.assertEqual(self.state('logs'), 'ended')
        self.assertEqual(self.call('reserve', 'two', 'audit', 'operator')['cleared'], ['logs'])
        self.assertNotIn('hostChanged', self.call('status'))
        self.call('cancel', 'two', str(self.call('status')['revision']))
        move()
        self.call('reserve', 'two', 'audit', 'operator')  # an empty register is taken over as well

    def test_replaced_pod(self):
        self.start()
        self.claim('auto')
        path = self.root / 'inventory.json'
        db = json.loads(path.read_text())
        db['host'] = 'gateway-old-pod'
        db['sessions']['logs']['identity'][1] += 1  # inode seen by the old mount
        path.write_text(json.dumps(db))
        status = self.call('status')
        self.assertTrue(status['hostChanged'])
        for args in (('stop', 'logs'), ('claim', 'logs', 'd', 'auto'), ('reserve', 'x', 'y', 'agent')):
            self.call(*args, deny='host_changed')
        self.call('rehost', str(status['revision'] + 1), deny='stale_revision')
        rev = str(self.call('rehost', str(status['revision']))['revision'])
        self.call('rehost', rev, deny='bad_request')
        item = self.guard()
        self.assertEqual((item['guard'], item['state'], item['hasClaim'], item['moved']),
                         ('stopped', 'unknown', False, True))
        self.call('resume', 'logs', rev, deny=True)
        self.call('closed', 'logs', deny='server_alive')  # the pid is still running here
        self.mux('logs', 'kill-server')
        time.sleep(.3)
        self.call('closed', 'logs')
        self.assertEqual(self.call('status')['sessions'], {})

    def test_stop_all(self):
        self.start()
        token = self.claim('auto')
        self.call('reserve', 'two', 'audit', 'operator')
        self.call('stop-all')
        rows = self.call('status')['sessions']
        self.assertEqual({r['guard'] for r in rows.values()}, {'stopped'})
        self.call('type', 'logs', data=self.packet(token, 'uptime'), deny='stopped')

    def test_recovery_needs_stop_and_current_revision(self):
        self.start()
        self.claim('auto')
        rev = str(self.call('status')['revision'])
        self.call('recover', 'logs', rev, deny='not_stopped')
        now = str(self.call('stop', 'logs')['revision'])
        self.call('recover', 'logs', rev, deny='stale_revision')
        now = str(self.call('recover', 'logs', now)['revision'])
        self.assertEqual(self.guard()['guard'], 'stopped')
        self.call('claim', 'logs', 'driver', 'auto', deny='stopped')
        self.call('resume', 'logs', now)

    def test_speed_is_close_to_the_requested_delay(self):
        self.start()
        data = dict(self.turn('echo ' + 'x' * 55), delay=60)
        begin = time.monotonic()
        self.call('type', 'logs', 'driver', 'auto', data=data)
        self.assertLess((time.monotonic() - begin) / 60, .08)

    def test_errors_never_carry_terminal_content(self):
        self.start()
        self.mux('logs', 'send-keys', '-t', '%0', 'CANARY728')
        time.sleep(.1)
        result = self.call('type', 'logs', 'driver', 'auto', data=self.turn('id'), deny=True)
        self.assertEqual(set(result), {'error', 'code', 'hint', 'typed'})
        self.assertNotIn('CANARY728', str(result))


IDENTITY = 'hostname && id -un && uname -s'


class Simple(Policy):
    """The short path: every call can be copied from the previous answer."""

    def hand_over(self, wait=2):
        self.call('handoff', 'logs', 'debug')
        self.identify(wait)

    def identify(self, wait=2):
        turn = self.call('type', 'logs', 'auto', data={'text': IDENTITY, 'delay': 1})
        time.sleep(wait)
        self.call('submit', 'logs', turn['claim'])
        self.assertEqual(self.call('read', 'logs')['lines'][3], 'Linux')

    def test_short_path(self):
        joined = self.call('reserve', 'logs', 'web503', 'operator')['join']
        self.assertIn(f'tmux -S {self.root}/logs.sock ', joined)
        self.assertNotRegex(joined, r'["\\]')  # survives copying out of JSON
        # Run exactly the returned command, detached instead of on a terminal.
        subprocess.run(['/bin/sh', '-c', joined.replace('new-session ', 'new-session -d ')], cwd=self.home,
                       env=dict(self.env, SECRET_TOKEN='CANARY3'), check=True, timeout=5)
        self.addCleanup(self.mux, 'logs', 'kill-server', check=False)
        self.call('handoff', 'logs', 'debug', deny='not_ready')  # nobody attached yet
        self.assertEqual(self.guard()['guard'], 'reserved')
        self.assertNotIn('CANARY3', self.mux('logs', 'show-environment', '-g'))
        self.assertEqual(self.mux('logs', 'display-message', '-p', '#{history_limit}'), '50000')

    def test_handoff_then_line_only(self):
        self.start(mode=None)
        result = self.call('handoff', 'logs', 'debug')
        self.assertEqual((result['prompt'], result['mode'], result['ssh']), ('lab$ ', 'debug', False))
        self.assertEqual(result['first'], IDENTITY)
        for data in ({'text': 'uptime'}, {'text': 'uptime', 'approved': True}, {'text': IDENTITY + ' && uptime'},
                     {'text': 'uptime', 'prompt': 'lab$ '}):
            refused = self.call('type', 'logs', 'auto', data=data, deny='identity_first')
            self.assertIn(IDENTITY, refused['hint'])
            self.assertFalse(refused['typed'])
        self.assertEqual(self.screen(), 'lab$')
        self.identify()
        turn = self.call('type', 'logs', 'auto', data={'text': 'uptime'})
        self.assertTrue(turn['next'].startswith('submit logs ' + turn['claim']))
        time.sleep(2)
        self.assertEqual(self.call('submit', 'logs', turn['claim'])['next'], 'read logs')
        self.assertEqual(self.call('read', 'logs')['lines'][0], 'lab$ uptime')

    def test_line_only_needs_the_handed_over_prompt(self):
        self.start()
        self.call('type', 'logs', 'auto', data={'text': 'uptime'}, deny='handoff_required')
        self.hand_over()
        self.mux('logs', 'send-keys', '-t', '%0', 'clear', 'Enter')
        time.sleep(.2)
        self.mux('logs', 'send-keys', '-t', '%0', 'echo $')
        time.sleep(.1)
        self.call('type', 'logs', 'auto', data={'text': 'uptime'}, deny='line_mismatch')
        self.assertEqual(self.screen(), 'lab$ echo $')
        self.assertEqual(self.guard()['guard'], 'idle')

    def test_handoff_rules(self):
        self.start()
        self.call('handoff', 'logs', 'pair', deny='usage')
        self.call('stop', 'logs')
        self.call('handoff', 'logs', 'debug', deny='stopped')
        self.call('resume', 'logs', str(self.call('status')['revision']))
        self.call('type', 'logs', 'auto', data={'text': 'id'}, deny='handoff_required')
        self.call('handoff', 'logs', 'teaching')
        self.call('type', 'logs', 'auto', data={'text': 'id'}, deny='identity_first')
        self.call('type', 'logs', 'auto', data={'text': IDENTITY})

    def operate(self, *lines):
        """The operator types in the shared pane."""
        for line in lines:
            self.mux('logs', 'send-keys', '-t', '%0', line, 'Enter')
            time.sleep(.3)

    def test_observe_reads_along_and_never_types(self):
        self.start()
        self.operate('echo BEFORE', 'clear')
        result = self.call('handoff', 'logs', 'observe')
        self.assertEqual((result['mode'], result['next']), ('observe', 'read logs'))
        self.assertNotIn('first', result)
        self.operate('echo ONE')
        self.assertIn('ONE', self.call('read', 'logs')['lines'])
        self.operate("PS1='other$ '", 'echo TWO', 'echo password=hunter2')
        begin = time.monotonic()
        text = '\n'.join(self.call('read', 'logs')['lines'])
        self.assertLess(time.monotonic() - begin, 5)  # does not wait for the prompt of the handoff
        self.assertIn('TWO', text)
        self.assertNotIn('BEFORE', text)
        self.assertNotIn('hunter2', text)
        before = self.screen()
        self.call('type', 'logs', 'auto', data={'text': 'id'}, deny='mode_mismatch')
        self.call('claim', 'logs', 'driver', 'auto', deny='mode_mismatch')
        self.call('menu', 'logs', 'driver', 'Up', deny='mode_mismatch')
        self.assertEqual(self.screen(), before)

    def test_observe_continues_after_resize_and_stops_on_marker(self):
        self.start()
        self.call('handoff', 'logs', 'observe')
        self.mux('logs', 'resize-window', '-x', '70', '-y', '20')
        self.operate('echo PRIVATE')
        self.assertIn('handoff', self.call('read', 'logs', deny='pane_resized')['hint'])
        self.call('handoff', 'logs', 'observe')
        self.operate('echo AFTER')
        text = '\n'.join(self.call('read', 'logs')['lines'])
        self.assertIn('AFTER', text)
        self.assertNotIn('PRIVATE', text)
        self.operate('#stop-hermes')
        self.call('read', 'logs', deny='marker_present')
        self.call('stop', 'logs')
        self.call('read', 'logs', deny='stopped')

    def watcher(self):
        """Run the blocking watch like a background job of the agent."""
        job = subprocess.Popen([sys.executable, '-I', '-B', str(base.SCRIPT), str(self.root), 'watch', 'logs'],
                               cwd=self.home, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
        self.addCleanup(job.stdout.close)
        self.addCleanup(job.wait, 5)
        self.addCleanup(job.kill)
        time.sleep(1.5)
        return job

    def woke(self, job):
        return json.loads(job.communicate(timeout=8)[0])

    def test_watch_wakes_once_per_finished_command(self):
        self.start()
        self.call('handoff', 'logs', 'observe')
        job = self.watcher()
        self.assertIn('already', self.call('watch', 'logs')['note'])
        idle = self.call('read', 'logs')
        self.assertNotIn('next', idle)
        self.assertIn('end your turn', idle['note'])
        self.operate('')  # an empty prompt is no news
        self.mux('logs', 'send-keys', '-t', '%0', 'echo HALF')
        time.sleep(3)
        self.assertIsNone(job.poll())  # neither is a line still being typed
        self.operate('')
        result = self.woke(job)
        self.assertEqual((result['new'], result['next']), (True, 'read logs'))
        self.assertNotIn('HALF', json.dumps(result))
        result = self.call('read', 'logs')
        self.assertIn('HALF', result['lines'])
        self.assertIn('watch logs', result['next'])  # nobody is watching any more
        job = self.watcher()
        time.sleep(1.5)
        self.assertIsNone(job.poll())  # already read
        self.operate('sleep 3; echo SLOW')
        time.sleep(1)
        self.assertIsNone(job.poll())
        self.woke(job)
        lines = self.call('read', 'logs')['lines']
        self.assertIn('SLOW', lines)
        self.assertNotIn('HALF', lines)  # only what is new
        self.assertIn('HALF', self.call('read', 'logs', '60')['lines'])  # earlier rows on request

    def test_read_before_the_handoff_names_the_handoff(self):
        self.call('reserve', 'logs', 'audit', 'operator')
        self.mux('logs', 'new-session', '-d', '-s', 'logs')
        self.addCleanup(self.mux, 'logs', 'kill-server', check=False)
        self.assertIn('handoff NAME', self.call('read', 'logs', deny='handoff_required')['hint'])

    def test_observe_reads_long_output_in_order(self):
        self.start()
        self.call('handoff', 'logs', 'observe')
        self.operate('seq 1000 1449')
        time.sleep(.5)
        seen, more = [], True
        while more:
            part = self.call('read', 'logs')
            self.assertLessEqual(len(part['lines']), 200)
            seen, more = seen + part['lines'], part['more']
        self.assertEqual([line for line in seen if line.isdigit()], [str(n) for n in range(1000, 1450)])

    def test_observe_follows_clear_without_earlier_rows(self):
        self.start()
        self.operate('seq 60', 'clear')
        self.call('handoff', 'logs', 'observe')
        self.operate('seq 80')
        self.call('read', 'logs')
        job = self.watcher()
        self.operate('clear', 'echo AFTER')
        self.woke(job)
        text = '\n'.join(self.call('read', 'logs')['lines'])
        self.assertIn('AFTER', text)
        # A short history gives no hint. Neither a slow nor an immediate next command may lose rows.
        for lines in (('clear', 'echo ONE; echo TWO'), ('clear; echo ONE; echo TWO; seq 9',)):
            self.operate('clear')
            self.call('handoff', 'logs', 'observe')
            self.operate('seq 5')
            self.call('read', 'logs')
            self.operate(*lines)
            shared = self.call('read', 'logs')['lines']
            self.assertTrue({'ONE', 'TWO'} <= set(shared), shared)
        # Dropping only the history leaves the screen: rows from before the handoff stay private.
        self.operate('clear', 'seq 40', 'echo PRIVATE')
        self.call('handoff', 'logs', 'observe')
        self.operate("printf '\\033[3J'", 'echo SHARED')
        text = '\n'.join(self.call('read', 'logs')['lines'])
        self.assertIn('SHARED', text)
        self.assertNotIn('PRIVATE', text)

    def test_watch_ends_with_stop_mode_and_session(self):
        self.start()
        self.call('watch', 'logs', deny='mode_mismatch')
        for action, reason in ((('stop', 'logs'), 'stopped'), (('mode', 'logs', 'debug'), 'mode_changed'), (None, 'closed')):
            if self.guard()['guard'] == 'stopped':
                self.call('resume', 'logs', str(self.call('status')['revision']))
            self.call('handoff', 'logs', 'observe')
            job = self.watcher()
            if action:
                self.call(*action)
            else:
                self.mux('logs', 'kill-server')
            result = self.woke(job)
            self.assertEqual((result['ended'], 'new' in result), (reason, False))

    def test_leaving_observe_needs_a_new_handoff(self):
        self.start()
        self.call('handoff', 'logs', 'observe')
        self.operate("PS1='other$ '")
        self.call('mode', 'logs', 'debug')
        self.call('type', 'logs', 'auto', data={'text': 'id'}, deny='handoff_required')
        self.call('handoff', 'logs', 'teaching')
        self.call('type', 'logs', 'auto', data={'text': 'id'}, deny='identity_first')
        self.call('handoff', 'logs', 'observe')  # and back, without the identity line
        self.operate('echo AGAIN')
        self.assertIn('AGAIN', self.call('read', 'logs')['lines'])

    def test_pace_is_kept_for_the_session(self):
        self.start()
        self.assertEqual((self.guard()['delay'], self.guard()['wait']), (30, 2))
        self.call('speed', 'logs', '60')
        self.call('wait', 'logs', '4')
        self.hand_over(wait=4)
        for _ in range(2):  # Stop and a new handoff keep the agreed pace.
            begin = time.monotonic()
            turn = self.call('type', 'logs', 'auto', data={'text': 'echo ' + 'x' * 25})
            typed = time.monotonic()
            self.assertGreater(typed - begin, 30 * .06)
            self.assertEqual(turn['wait'], 4)
            time.sleep(2.5)
            self.assertIn('wait', self.call('submit', 'logs', turn['claim'], deny='too_early')['hint'])
            time.sleep(max(0, typed + 4 - time.monotonic()))
            self.call('submit', 'logs', turn['claim'])
            self.call('read', 'logs')
            self.call('stop', 'logs')
            self.assertEqual((self.guard()['delay'], self.guard()['wait']), (60, 4))
            self.call('resume', 'logs', str(self.call('status')['revision']))
            self.hand_over(wait=4)

    def test_shorter_wait_and_one_line_override(self):
        self.start()
        self.call('wait', 'logs', '1')
        self.call('speed', 'logs', '200')
        self.hand_over(wait=1)
        begin = time.monotonic()
        turn = self.call('type', 'logs', 'auto', data={'text': 'uptime', 'delay': 1})
        self.assertLess(time.monotonic() - begin, 1)
        self.call('submit', 'logs', turn['claim'], deny='too_early')
        time.sleep(1)
        self.call('submit', 'logs', turn['claim'])
        self.assertEqual(self.guard()['delay'], 200)

    def test_pace_limits(self):
        self.call('reserve', 'logs', 'audit', 'operator')
        self.call('wait', 'logs', '3')  # may be agreed before the operator joins
        for action, values in (('speed', ('0', '1001', '30.5', '-1', 'fast', '030', '')),
                               ('wait', ('0', '31', '1.5', '-2', 'reset', '02', ''))):
            for value in values:
                with self.subTest(action=action, value=value):
                    self.assertIn(action + ' NAME', self.call(action, 'logs', value, deny='usage')['hint'])
        self.call('wait', 'nobody', '3', deny='unknown_session')
        self.assertEqual((self.guard()['delay'], self.guard()['wait']), (30, 3))

    def test_pace_is_fixed_during_a_claim(self):
        self.start()
        self.hand_over()
        self.call('type', 'logs', 'auto', data={'text': 'uptime', 'delay': 1})
        for action in ('speed', 'wait'):
            self.call(action, 'logs', '1', deny='claim_active')

    def test_read_waits_for_the_command(self):
        self.start()
        self.hand_over()
        turn = self.call('type', 'logs', 'auto', data={'text': 'sleep 2; echo LATE', 'delay': 1})
        time.sleep(2)
        self.call('submit', 'logs', turn['claim'])
        result = self.call('read', 'logs')
        self.assertEqual((result['lines'][1], result['atPrompt']), ('LATE', True))

    def test_stop_ends_a_waiting_read(self):
        self.start()
        self.hand_over()
        turn = self.call('type', 'logs', 'auto', data={'text': 'sleep 6', 'delay': 1})
        time.sleep(2)
        self.call('submit', 'logs', turn['claim'])
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.invoke, 'read', 'logs')
            time.sleep(.5)
            self.call('stop', 'logs')
            self.assertEqual(json.loads(job.result().stdout)['code'], 'stopped')

    def test_installed_guard_finds_its_register(self):
        home = self.home / 'hermes'
        folder = home / 'skills' / 'optional' / 'tbo-tmux-team-shell' / 'scripts'
        folder.mkdir(parents=True)
        script = shutil.copy(base.SCRIPT, folder)

        def run(*args):
            p = subprocess.run([sys.executable, '-I', '-B', script, *args], cwd=self.home, env=self.env,
                               input='', text=True, capture_output=True, timeout=12)
            return json.loads(p.stdout)
        self.assertIn('absolute register path', run('init')['hint'])  # a checkout has no Hermes home
        (home / 'config.yaml').touch()
        self.assertEqual(run('status')['code'], 'not_found')
        self.assertEqual(run('init')['sessions'], {})
        self.assertIn(f'{home}/team-shell/web.sock', run('reserve', 'web', 'web503', 'operator')['join'])
        self.assertEqual(run()['code'], 'usage')
        self.assertEqual(run(str(home / 'team-shell'), 'status')['sessions']['web']['task'], 'web503')
        # Status reports a missing input lock, whichever register is used, and only reads the configuration.
        rule = '*team-shell/*.sock*send-keys*'
        deny, tools = f"  deny:\n    - '{rule}'\n", f'  tools:\n    execute_code(code={rule}): deny\n'
        for text, missing in (('', True), (deny, True), (tools, True), (deny + tools, False),
                              (deny + tools.replace(': deny', ': allow'), True),
                              ('#' + deny.replace('\n', '\n#') + '\n' + tools, True),
                              (json.dumps({'approvals': {'deny': [rule], 'tools': {f'execute_code(code={rule})': 'deny'}}}),
                               False)):
            with self.subTest(text=text):
                (home / 'config.yaml').write_text(text if text.startswith('{') else 'approvals:\n' + text)
                for call in (('status',), (str(home / 'team-shell'), 'status')):
                    self.assertEqual(run(*call).get('lock'), 'missing' if missing else None)

    def test_refusals_explain_the_call(self):
        self.start()
        for args, code, hint in (
                (('reserve', 'web', 'Diagnose 503 mail', 'operator'), 'bad_alias', 'web503'),
                (('reserve', 'web', 'web503'), 'usage', 'reserve NAME TASK'),
                (('reserve', 'web', 'web503', 'me'), 'usage', 'operator|agent'),
                (('reserve', 'logs', 'web503', 'operator'), 'name_taken', 'status'),
                (('type', 'logs'), 'claim_invalid', 'status'),
                (('type', 'logs', 'often'), 'usage', 'type NAME'),
                (('submit', 'logs'), 'usage', 'submit NAME CLAIM'),
                (('fly', 'logs'), 'usage', 'reserve'),
                (('stop', 'nobody'), 'unknown_session', 'status')):
            with self.subTest(args=args):
                self.assertIn(hint, self.call(*args, data={'text': 'id'}, deny=code)['hint'])
        for bad in ({}, [], {'text': 'id', 'cmd': 'x'}, {'text': 5}):
            self.assertIn('{"text":', self.call('type', 'logs', 'auto', data=bad, deny='bad_packet')['hint'])
        self.assertEqual(self.screen(), 'lab$')


for _name in [n for n in dir(Policy) if n.startswith('test_') and n not in vars(Simple)]:
    setattr(Simple, _name, None)  # inherit the helpers, not the cases

if __name__ == '__main__':
    unittest.main()
