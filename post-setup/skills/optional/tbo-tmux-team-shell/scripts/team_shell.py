"""Cooperative Team Shell guard for dedicated Linux tmux servers. See references/helper.md."""
import contextlib
import fcntl
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import socket
import stat
import subprocess
import sys
import tempfile
import time


class Refused(Exception):
    """A fixed reason code. Never put terminal content in it."""

    def __init__(self, code='bad_request'):
        super().__init__(code)
        self.code = code


def require(ok, code='bad_request'):
    if not ok:
        raise Refused(code)


IDENTITY = 'hostname && id -un && uname -s'
# Action: accepted argument counts and the documented call.
PACKET = '  with {"text":"uptime"} on stdin'
USAGE = {
    'init': ((0,), ''), 'status': ((0,), ''), 'stop-all': ((0,), ''), 'rehost': ((1,), 'REVISION'),
    'reserve': ((3,), 'NAME TASK operator|agent'), 'bind': ((1,), 'NAME'),
    'handoff': ((2,), 'NAME debug|teaching|observe'), 'mode': ((2,), 'NAME debug|teaching|observe'),
    'speed': ((2,), 'NAME 1-1000  (milliseconds per character, default 30)'),
    'wait': ((2,), 'NAME 1-30  (whole seconds before Enter, default 2)'),
    'prompt': ((1,), 'NAME'), 'attend': ((2,), 'NAME REVISION  with {"prompt":"lab$ "} on stdin'),
    'claim': ((3,), 'NAME DRIVER auto'), 'type': ((1, 2, 3), 'NAME [DRIVER] auto' + PACKET),
    'submit': ((2,), 'NAME CLAIM'), 'read': ((1, 2), 'NAME [COUNT]'), 'watch': ((1,), 'NAME'),
    'menu': ((3,), 'NAME DRIVER KEY'), 'press': ((1,), 'NAME  with {"claim":"ID"} on stdin'),
    'stop': ((1,), 'NAME'), 'recover': ((2,), 'NAME REVISION'), 'resume': ((2,), 'NAME REVISION'),
    'release': ((2,), 'NAME REVISION'), 'cancel': ((2,), 'NAME REVISION'), 'closed': ((1,), 'NAME'),
}
LOST = ('The pane was resized or cleared. In Observe: once the operator has an empty prompt and says ready, '
        'run handoff NAME observe again. In Debug and Teaching: stop, then ask for a new handback.')
HINTS = {
    'bad_alias': 'NAME, TASK and DRIVER are short aliases such as web503: a-z, 0-9, - and _, first a letter, no spaces.',
    'bad_packet': 'Send one JSON object on stdin, for example {"text":"uptime"}. Optional: prompt, delay (1-1000), '
                  'approved (true, only after approval of this exact line).',
    'bad_text': 'One printable ASCII line. No ! before a word, no leading ^ or ~, no control marker. Rephrase it.',
    'needs_approval': 'Nothing was typed. Use a plain read, or ask the operator now in the question form: '
                      '{"questions":[{"question":"EXACT LINE","choices":["Yes","No"]}]}, '
                      'choices in their language. Only after the yes repeat the call with "approved":true. It counts once.',
    'handoff_required': 'The handoff is missing. Once the operator has said ready in chat run: handoff NAME MODE.',
    'identity_first': 'Nothing was typed. The first line after a handoff is exactly {"text":"' + IDENTITY + '"}. '
                      'Submit it, read it and compare host, user and system with the agreed target.',
    'not_ready': 'The pane needs exactly one attached terminal and an idle Bash or SSH prompt.',
    'not_found': 'No register or no tmux server at this socket. Has the operator run the join command?',
    'name_taken': 'Choose another NAME or check status.', 'unknown_session': 'Check status for existing names.',
    'mode_changed': 'The operator left Observe. Continue in the new mode after a new handoff.',
    'mode_mismatch': 'The agreed mode forbids this turn. In Observe only read; the operator types.',
    'pane_resized': LOST, 'context_lost': LOST,
    'marker_present': 'A control marker was typed in the shell. Treat it as Stop.',
    'root_prompt': 'Root prompts are not supported. The operator logs in as an ordinary user.',
    'unsafe_prompt': 'The operator needs an empty Bash prompt ending in $.',
    'too_early': 'The agreed wait before Enter is not over. See wait in status, then submit again.',
    'claim_invalid': 'This turn is over. Check status; never replay.',
    'claim_expired': 'This turn is over. Check status; never replay.',
    'stopped': 'Stop is active. Only explicit handback in chat permits resume, then handoff.',
    'stale_revision': 'Use the current revision from status.',
    'server_alive': 'This terminal is still open. Ask the operator to type exit there, then repeat the call once.',
    'host_changed': 'The pod was replaced. Reserve a new session; that takes over the register.',
}


def alias(value):
    require(isinstance(value, str) and re.fullmatch(r'[a-z][a-z0-9_-]{0,31}', value), 'bad_alias')
    return value


def pace(value, limit):
    return re.fullmatch('[1-9][0-9]{0,3}', value) and int(value) <= limit


def usage(action, *args):
    counts, call = USAGE.get(action, ((), None))
    known = {'speed': lambda: pace(args[1], 1000), 'wait': lambda: pace(args[1], 30),
             'reserve': lambda: args[2] in ('operator', 'agent'),
             'handoff': lambda: args[1] in MODES, 'mode': lambda: args[1] in MODES,
             'type': lambda: len(args) == 1 or args[-1] == 'auto'}
    if len(args) not in counts or not known.get(action, lambda: True)():
        error = Refused('usage')
        error.hint = f'{action} {call}'.strip() if call is not None else 'Actions: ' + ' '.join(USAGE)
        if action == 'reserve':
            error.hint += '. Three arguments, for example: reserve web1 web503 operator'
        raise error


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def check_file(fd):
    st = os.fstat(fd)
    require(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid()
            and st.st_nlink == 1 and stat.S_IMODE(st.st_mode) == 0o600)


# Milliseconds per character and seconds before Enter, unless the session agreed otherwise.
DELAY, WAIT = 30, 2
# Which kind of turn each agreed mode permits. Observe permits none.
MODES = {'debug': 'auto', 'teaching': 'auto', 'observe': None}


def validate(db):
    require(set(db) == {'revision', 'sessions', 'host'} and type(db['revision']) is int
            and db['revision'] >= 0 and isinstance(db['host'], str)
            and isinstance(db['sessions'], dict) and len(db['sessions']) <= 32)
    for key, row in db['sessions'].items():
        alias(key)
        require(set(row) - {'pair', 'attended', 'floor', 'mode', 'seen', 'shown', 'moved', 'prompt', 'fresh', 'delay', 'wait',
                            'refused', 'noted', 'past',
                            'mark'}
                == {'task', 'closer', 'identity', 'state', 'claim', 'checked'})
        # Older registers may still name the retired mode manual. It permits no turn.
        require(row.get('mode', 'debug') in (*MODES, 'manual') and row.get('moved', True) is True
                and row.get('fresh', True) is True)
        require(all(type(row.get(field, 0)) is int and row.get(field, 0) >= 0
                    for field in ('shown', 'noted', 'past')))
        require(all(re.fullmatch('[a-f0-9]{64}', row.get(field, '0' * 64)) for field in ('prompt', 'refused', 'mark')))
        for field, limit in (('delay', 1000), ('wait', 30)):
            require(type(row.get(field, 1)) is int and 1 <= row.get(field, 1) <= limit)
        seen = row.get('seen', [0, 2, 2])
        require(isinstance(seen, list) and len(seen) == 3 and all(type(n) is int and n >= 0 for n in seen))
        if 'pair' in row:
            pair = row['pair']
            require(set(pair) == {'operator', 'delay'} and row['identity'] is not None)
            require(alias(pair['operator']) not in ('hermes', 'stopped') and len(pair['operator']) <= 16)
            require(type(pair['delay']) is int and 1 <= pair['delay'] <= 1000)
        if 'floor' in row:
            require(type(row['floor']) is int and row['floor'] >= 0)
        if 'attended' in row:
            pin = row['attended']
            require('floor' in row and 'pair' not in row and row['identity'] is not None
                    and set(pin) == {'client', 'prompt', 'size'}
                    and isinstance(pin['size'], list) and len(pin['size']) == 2
                    and all(type(n) is int and n > 1 for n in pin['size'])
                    and re.fullmatch(r'[0-9]+:[0-9]+:%[0-9]+:ssh:[0-9]+:[0-9]+', pin['client'])
                    and re.fullmatch('[a-f0-9]{64}', pin['prompt']))
        alias(row['task'])
        require(row['closer'] in ('operator', 'agent') and type(row['checked']) is int)
        require(row['state'] in ('reserved', 'idle', 'claimed', 'typing', 'pending', 'stopped'))
        ident = row['identity']
        require((ident is None and row['state'] in ('reserved', 'stopped')) or
                (isinstance(ident, list) and len(ident) == 9 and
                 all(type(v) is int and v >= 0 for v in ident)))
        claim = row['claim']
        if claim is None:
            require(row['state'] not in ('claimed', 'typing', 'pending'))
        else:
            require(ident and row['state'] in ('claimed', 'typing', 'pending', 'stopped'))
            fields = {'id', 'driver', 'mode', 'client', 'expires'}
            if row['state'] == 'pending':
                fields.update(('digest', 'ready'))
                require(claim['mode'] in ('auto', 'menu') and type(claim['ready']) is int
                        and re.fullmatch('[a-f0-9]{64}', claim['digest']))
            if claim['mode'] == 'menu':
                fields.add('key')
                require(row['state'] in ('pending', 'typing', 'stopped')
                        and claim['key'] in ('Up', 'Down', 'Space', 'Escape', 'Enter', 'q'))
            require(set(claim) == fields)
            alias(claim['driver'])
            require(re.fullmatch('[a-f0-9]{32}', claim['id']) and claim['mode'] in ('manual', 'auto', 'menu')
                    and type(claim['expires']) is int and isinstance(claim['client'], str))


class Registry:
    def __init__(self, path, init):
        self.root = Path(path)
        require(self.root.is_absolute() and self.root.resolve() == self.root)
        if init:
            self.root.mkdir(mode=0o700)
        st = self.root.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid()
                and stat.S_IMODE(st.st_mode) == 0o700)
        self.path = self.root / 'inventory.json'
        self.fd = os.open(self.root / 'lock', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
                          | (os.O_CREAT | os.O_EXCL if init else 0), 0o600)
        check_file(self.fd)
        if init:
            self.save({'host': os.uname().nodename, 'revision': 0, 'sessions': {}})

    def save(self, db):
        validate(db)
        db['revision'] += 1
        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as out:
            out.write(json.dumps(db, sort_keys=True).encode('ascii'))
            out.flush()
            os.fsync(out.fileno())
        os.replace(out.name, self.path)
        directory = os.open(self.root, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        require(self.read() == db)

    def read(self):
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            check_file(fd)
            raw = f.read(65537)
        require(len(raw) <= 65536)
        db = json.loads(raw, object_pairs_hook=unique)
        validate(db)
        return db

    @contextlib.contextmanager
    def locked(self, stopping=False, foreign=False):
        deadline = time.monotonic() + (5 if stopping else 2)
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(time.monotonic() < deadline, 'busy')
                time.sleep(.005)
        try:
            require(os.path.samestat(os.fstat(self.fd), (self.root / 'lock').lstat()))
            db = self.read()
            # A replaced pod or moved volume cannot see the recorded processes.
            require(foreign or db['host'] == os.uname().nodename, 'host_changed')
            yield db
        finally:
            fcntl.flock(self.fd, fcntl.LOCK_UN)


def start_time(pid):
    # Linux process identity; comm may contain spaces and parentheses.
    return int(Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()[19])


class Server:
    def __init__(self, registry, name):
        self.name = alias(name)
        self.path = registry.root / (name + '.sock')
        require(len(os.fsencode(self.path)) < 108 and not any(c.isspace() for c in str(self.path)))

    def run(self, *args, deadline=None):
        st = self.path.lstat()
        require(stat.S_ISSOCK(st.st_mode) and st.st_uid == os.geteuid())
        if args[0] == 'send-keys':
            require(deadline is not None and time.monotonic_ns() < deadline, 'claim_expired')
        p = subprocess.run(['/usr/bin/tmux', '-N', '-S', str(self.path), *args],
                           env={'PATH': os.defpath, 'TERM': 'xterm'}, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=1, check=True)
        return p.stdout.decode('utf-8').removesuffix('\n')

    def inspect(self):
        st = self.path.lstat()
        line = self.run('list-panes', '-a', '-F',
                        '#{session_name} #{pid} #{session_id} #{session_created} #{window_id} '
                        '#{pane_id} #{pane_pid} #{session_attached} #{pane_in_mode} '
                        '#{pane_dead} #{synchronize-panes} #{alternate_on} #{pane_current_command} '
                        '#{cursor_x} #{cursor_y} #{pane_width} #{pane_height} #{history_size} #{history_limit}')
        require('\n' not in line)
        (name, pid, sid, created, win, pane, shell, clients, copy, dead, sync, alt,
         cmd, x, y, width, height, history, limit) = line.split()
        self.history_limit = int(limit)
        require(name == self.name and sid.startswith('$') and win.startswith('@')
                and re.fullmatch(r'%[0-9]+', pane))
        ident = [st.st_dev, st.st_ino, int(pid), start_time(int(pid)), int(sid[1:]),
                 int(created), int(win[1:]), int(pane[1:]), int(shell)]
        self.pane, self.clients = pane, int(clients)
        self.cursor = (int(x), int(y), int(width), int(height), int(history))
        usable = (clients == '1' and copy == dead == '0' and sync in ('0', 'off')
                  and 1 < int(width) <= 500 and 1 < int(height) <= 200)
        self.ready = usable and alt == '0' and cmd in ('bash', 'ssh')
        self.menu_ready = usable and alt == '1' and (cmd == 'ssh' or re.fullmatch(r'python[0-9.]*', cmd))
        # A matching prompt and tmux command name alone can also describe a
        # nested shell. Recheck the original Bash and foreground process group
        # at claim time, during echo checks and before automatic submission.
        if self.ready and cmd == 'bash':
            proc = Path('/proc') / shell
            fields = (proc / 'stat').read_bytes().rsplit(b')', 1)[1].split()
            self.ready = (int(fields[2]) == int(fields[5]) == int(shell)
                          and (proc / 'exe').samefile('/bin/bash'))
        self.cmd = cmd
        self.shell = int(shell)
        return ident

    def client(self, menu=False):
        require(self.menu_ready if menu else self.ready, 'not_ready')
        data = self.run('list-clients', '-F', '#{client_pid}:#{client_created}:#{pane_id}')
        require(re.fullmatch(r'[0-9]+:[0-9]+:%[0-9]+', data) and data.endswith(':' + self.pane))
        binding = data + ':' + self.cmd
        if self.cmd == 'ssh' or menu:
            # Pin the actual foreground OpenSSH process, not its title or argv.
            # This proves continuity locally, not the identity of the remote shell.
            shell = Path('/proc') / str(self.shell)
            foreground = int((shell / 'stat').read_bytes().rsplit(b')', 1)[1].split()[5])
            require(foreground > 1 and (shell / 'exe').samefile('/bin/bash'))
            child = Path('/proc') / str(foreground)
            fields = (child / 'stat').read_bytes().rsplit(b')', 1)[1].split()
            require(int(fields[1]) == self.shell and int(fields[2]) == int(fields[5]) == foreground
                    and child.stat().st_uid == os.geteuid())
            binary = '/usr/bin/ssh' if self.cmd == 'ssh' else sys.executable
            require((child / 'exe').samefile(binary))
            binding += f':{foreground}:{int(fields[19])}'
        return binding

    def attend(self, row, prompt):
        require(self.cmd == 'ssh' and 'attended' not in row, 'not_ready')
        check_prompt(prompt)
        client = self.client()
        _, y, width, height, history = self.cursor
        floor = history + y
        self.line(prompt, None, floor)
        row.pop('shown', None)  # Rows before this handoff may contain the private login.
        row.update(floor=floor, seen=[floor, width, height],
                   attended=dict(client=client, size=[width, height],
                                 prompt=digest(prompt)))

    def route(self, row, prompt=None, menu=False):
        client = self.client(menu=menu)
        pin = row.get('attended')
        if self.cmd == 'ssh':
            require(pin and pin['client'] == client, 'handoff_required')
            require(pin['size'] == list(self.cursor[2:4]), 'pane_resized')
            if prompt is not None:
                require(pin['prompt'] == digest(prompt), 'line_mismatch')
        else:
            require(not pin and 'floor' not in row and (menu or self.cmd == 'bash'), 'handoff_required')
        return client

    def prompt_row(self):
        """Return only the cursor row, and only if it is a clean Bash user prompt."""
        x, y, _, height, _ = self.cursor
        require(0 <= y < height)
        text = self.run('capture-pane', '-p', '-N', '-t', self.pane, '-S', str(y), '-E', str(y))
        require('\n' not in text and not text[x:].strip(), 'unsafe_prompt')
        return check_prompt(text[:x].ljust(x))

    def typed_row(self):
        """The line up to the cursor. Compare or hash it; never return it to the caller."""
        x, y, _, height, _ = self.cursor
        require(0 <= y < height)
        text = self.run('capture-pane', '-p', '-N', '-t', self.pane, '-S', str(y), '-E', str(y))
        require('\n' not in text and not text[x:].strip(), 'line_mismatch')
        return text[:x].ljust(x)

    def start_here(self, row):
        """Begin the marker check of a local shell at the current row."""
        _, y, width, height, history = self.cursor
        if 'floor' not in row:
            row['seen'] = [history + y, width, height]

    def rows(self, first):
        """Capture from an absolute row to the end of the screen.

        tmux drops a tenth of a full history. Below that mark no row was ever
        dropped, so absolute row numbers still mean the same line.
        """
        _, y, _, height, history = self.cursor
        require(0 <= history < self.history_limit - self.history_limit // 10, 'history_limit')
        require(0 <= first <= history + y, 'context_lost')
        lines = self.run('capture-pane', '-p', '-N', '-t', self.pane, '-S', str(first - history)).split('\n')
        require(len(lines) == height + history - first, 'context_changed')
        return lines

    def scan(self, row):
        """Look for a marker since the previous turn. Return the new boundary."""
        _, y, width, height, history = self.cursor
        seen = row.get('seen')
        if seen and seen[1:] == [width, height] and seen[0] <= history + y:
            first = seen[0]
        else:
            # Clearing or resizing renumbers rows. Check the whole local screen.
            # Never guess the private boundary of an SSH pane.
            require('attended' not in row, 'context_lost')
            first = history
        no_marker(self.rows(first))
        return history + y

    def line(self, expected, boundary, floor):
        # Never return a captured line or tmux error from here. A private login
        # may precede the floor. Do not fetch those rows.
        x, y, width, height, history = self.cursor
        require(len(expected) < width - 1, 'line_too_long')
        require(0 <= y < height)
        require(history - floor <= 200, 'context_lost')
        lines = self.rows(floor)
        no_marker(lines)
        text = lines.pop(history + y - floor)
        require(text.rstrip(' ') == expected.rstrip(' ') and x == len(expected), 'line_mismatch')
        point = (y, width, height, history, hashlib.sha256('\n'.join(lines).encode()).hexdigest())
        require(boundary is None or point == boundary, 'context_changed')
        return point

    def listening(self):
        return any(entry.split(maxsplit=7)[-1] == str(self.path)
                   for entry in Path('/proc/net/unix').read_text().splitlines()[1:])

    def discard_dead(self):
        """Remove a leftover socket of ours only when nothing listens on it."""
        if os.path.lexists(self.path):
            st = self.path.lstat()
            require(stat.S_ISSOCK(st.st_mode) and st.st_uid == os.geteuid())
            require(not self.listening(), 'server_alive')
            self.path.unlink()

    def ended(self, row, here):
        """Whether no tmux process is left for this entry. Changes nothing."""
        if self.listening():
            return False
        if row['identity'] is None or 'moved' in row or not here:
            return True  # Never started, or its process ended with the replaced pod.
        try:
            return start_time(row['identity'][2]) != row['identity'][3]
        except FileNotFoundError:
            return Path('/proc/self/stat').exists()

    def gone(self, ident, moved=False):
        require(ident is not None)
        try:
            require(start_time(ident[2]) != ident[3], 'server_alive')
        except FileNotFoundError:
            require(Path('/proc/self/stat').exists())
        require(not self.listening(), 'server_alive')
        if os.path.lexists(self.path) and not moved:
            st = self.path.lstat()
            require(stat.S_ISSOCK(st.st_mode) and [st.st_dev, st.st_ino] == ident[:2], 'identity_changed')
            self.path.unlink()


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def no_marker(lines):
    # Shell markers such as "#stop-hermes", also when wrapped across rows.
    require(not re.search('#[a-z]+-hermes', ''.join(line.rstrip() for line in lines), re.I), 'marker_present')


def check_prompt(prompt):
    require(isinstance(prompt, str))
    require(not re.fullmatch('[ -~]*# ?', prompt), 'root_prompt')
    require(re.fullmatch(r'[ -~]{1,97}[$] ?', prompt)
            and not re.search('password|passphrase|token|verification|pin code', prompt, re.I), 'unsafe_prompt')
    return prompt


def check_text(text, attended):
    """Refuse text that would not run as displayed."""
    require(isinstance(text, str) and re.fullmatch('[ -~]{1,256}', text), 'bad_text')
    # Bash history expansion rewrites the line on Enter. OpenSSH treats a
    # leading tilde as an escape. A marker would block the following turn.
    require(not re.search('![^ =]', text) and not text.startswith('^')
            and not (attended and text.startswith('~'))
            and not re.search('#[a-z]+-hermes', text, re.I), 'bad_text')


def words(text):
    """Split one simple command line, or return None for any other shell syntax."""
    parts, word, i = [[]], None, 0
    while i < len(text):
        c = text[i]
        discard = word is None and re.match(r'(?:[12&]?> ?/dev/null|2>&1)(?=[ |;]|$)', text[i:])
        if discard:
            i += discard.end()
            continue
        if c in '\'"':
            end = text.find(c, i + 1)
            quoted = text[i + 1:end]
            if end < 0 or (c == '"' and re.search(r'[`\\]|\$(?!\?)', quoted)):
                return None
            word, i = (word or '') + quoted, end + 1
            continue
        if c == '{':
            braces = re.match(r'\{\w+(?:,\w+)+\}', text[i:])
            if not braces or (word or '').startswith('-'):
                return None
            word, i = (word or '') + braces[0], i + braces.end()
            continue
        if c in ' |;&':
            if word is not None:
                parts[-1].append(word)
                word = None
            if c != ' ':
                double = text[i:i + 2] in ('&&', '||')
                if (c == '&' and not double) or not parts[-1]:
                    return None
                parts.append([])
                i += double
        elif c in '`\\<>()}' or (c == '#' and word is None) or (c == '$' and text[i:i + 2] != '$?'):
            return None
        else:
            word = (word or '') + c
        i += 1
    if word is not None:
        parts[-1].append(word)
    return parts if all(parts) else None


# Diagnostics whose options cannot change the host.
PLAIN = set("""arch basename cat cd cmp column cut df diff dirname dpkg-query du echo egrep false fgrep findmnt
    free getent getenforce grep groups head host id iostat last ls lsblk lscpu lsmem lsmod md5sum mpstat
    namei netstat nl nproc pgrep pidof ps pwd readlink realpath rev seq sestatus sha256sum sleep stat tac
    tail tr true type uname uptime vmstat w wc which who whoami zcat zgrep""".split())
# Command: refused short letters, refused long options (including abbreviations).
OPTIONS = {
    'dig': ('', ''), 'printf': ('v', ''), 'lsof': ('D', ''), 'sar': ('o', ''),
    'dmesg': ('cCDEn', 'clear read-clear console-off console-on console-level'),
    'journalctl': ('', 'rotate vacuum-size vacuum-time vacuum-files flush sync relinquish-var '
                       'smart-relinquish-var setup-keys update-catalog cursor-file'),
    'sort': ('oT', 'output compress-program temporary-directory'),
    'ss': ('KD', 'kill diag'),
    'lvs': ('', 'config'), 'pvs': ('', 'config'), 'vgs': ('', 'config'),
}
# Command: accepted verbs, options taking a separate value, allowed without a verb.
VERBS = {
    'apt': ('list show policy', '', False), 'apt-cache': ('show policy search depends rdepends', '', False),
    'chronyc': ('tracking sources sourcestats', '', False),
    'crictl': ('ps images pods info version', '', False),
    'dnf': ('list info repolist', '', False), 'yum': ('list info repolist', '', False),
    'docker': ('ps images logs version info stats top port', '', False),
    'fail2ban-client': ('status ping', '', False), 'hostnamectl': ('status', '', True),
    'kubectl': ('get describe logs top version api-resources explain', '-n --namespace --context', False),
    'loginctl': ('list-sessions list-users session-status', '', True),
    'podman': ('ps images logs version info stats top port', '', False),
    'resolvectl': ('status query statistics', '', True),
    'systemctl': ('status show is-active is-enabled is-failed is-system-running list-units list-unit-files '
                  'list-jobs list-timers list-sockets list-dependencies cat get-default',
                  '-p --property -n -t -o', True),
    'timedatectl': ('status show timesync-status', '-p --property', True),
    'virsh': ('list dominfo domstate domblklist domiflist domifaddr snapshot-list nodeinfo pool-list vol-list '
              'net-list', '', False),
    'zfs': ('list get', '', False), 'zpool': ('status list', '', False),
}
# Command: every argument must match. Listed again in NEEDS when none is not enough.
SHAPES = {
    'aa-status': '--enabled', 'crontab': '-l', 'mailq': '(?!)', 'nginx': '-[tq]', 'uniq': r'-[cdiu]+|-[fsw]\d+',
    'date': r'-[IRu]\w*|--(?:iso-8601|utc|rfc-3339)(?:=\w+)?|\+.*|--date=.*',
    'dpkg': r'-[lLsS]|--(?:list|status|listfiles|search)|[^-].*',
    'firewall-cmd': r'--(?:state|permanent|(?:list|get|query|info)-[\w=-]+|zone=\w+)',
    'hostname': '-[fsiIdA]|--fqdn|--short', 'postconf': r'-[ndhH]|\w+', 'postqueue': '-[pj]',
    'rpm': r'-q[afilcdRv]*|--(?:query|all|last|list|info|file|changelog|requires|provides|whatprovides|'
           r'scripts|configfiles|(?:qf|queryformat)=.*)|[^-].*',
    'swapon': '--show(?:=.*)?|--noheadings|--bytes|--raw', 'sysctl': r'-[an]|[a-z][\w./-]*',
}
NEEDS = {'aa-status': '--enabled', 'crontab': '-l', 'dpkg': '-', 'firewall-cmd': '--', 'nginx': '-t', 'postqueue': '-',
         'rpm': '-', 'swapon': '--show', 'sysctl': ''}

# Files whose content needs a yes, with or without sudo. Known places only, not every private file.
PRIVATE = re.compile(r"""(?:^|[/{,=])(?:g?shadow-?|id_(?:rsa|dsa|ecdsa|ed25519)(?:_sk)?|ssh_host_\w+_key|privkey\w*\.pem
    |[^/]*\.(?:key|p12|pfx|jks|kdbx|keytab|env)|\.env\.[^/]*|\.(?:pgpass|my\.cnf|netrc|git-credentials|htpasswd)
    |credentials|sasl_passwd|environ|\.\w+_history)(?:$|[,}])
    |/(?:ssl/private|tls/private|secrets?|\.gnupg|\.aws|\.kube)/|/\.ssh/[^/]*[*?[]|/etc/kubernetes/[^/]*\.conf""", re.X)
# Typical paths, to catch wildcards and recursive searches that would include them.
SAMPLES = ('/etc/shadow', '/etc/gshadow', '/root/.ssh/id_rsa', '/etc/ssh/ssh_host_rsa_key', '/etc/ssl/private/site.key',
           '/srv/app/.env', '/run/secrets/db', '/proc/1/environ')
NAMES_ONLY = set('basename dirname find findmnt ls lsblk namei readlink realpath stat'.split())


def shows_private(name, args, sudo):
    """Whether a read would show a known private file. NAMES_ONLY commands show metadata, not content."""
    if name in NAMES_ONLY:
        return False
    for arg in args:
        if PRIVATE.search(arg) or re.search(r'[*?[]', arg) and any(
                fnmatch.fnmatchcase(path if '/' in arg else os.path.basename(path), arg) for path in SAMPLES):
            return True
    if not sudo:
        return False
    paths = [arg for arg in args if not arg.startswith('-')]
    if name in ('grep', 'egrep', 'fgrep') and any(
            re.match('-[a-zA-Z]*[rRd]|--(?:r|dereference-|di)', arg) for arg in args):
        # The first word is the pattern. A relative directory is unknown here.
        return not paths[1:] or any(not path.startswith('/') or re.match(r'/home(/[^/]*)?$', os.path.normpath(path))
                                    or any(known.startswith(os.path.normpath(path).rstrip('/') + '/') for known in SAMPLES)
                                    for path in paths[1:])
    return any(arg.startswith('/dev/') for arg in paths)


def known_read(text):
    """Recognize diagnostics that need no separate approval before automatic Enter.

    A guard rail against slips, not a sandbox: aliases, functions and wrappers on
    the target stay invisible. Anything unfamiliar needs approval.
    """
    parts = words(text)
    return parts is not None and all(allowed(part) for part in parts)


def allowed(part):
    """A read stays a read with sudo, but not as another user, in a shell or on a known private file."""
    sudo = re.fullmatch('(?:/usr/bin/)?sudo', part[0]) is not None
    if sudo:
        part = part[2:] if part[1:2] == ['-n'] else part[1:]
    return bool(part) and harmless(*part) and not shows_private(part[0].rsplit('/', 1)[-1], part[1:], sudo)


def harmless(name, *args):
    name = re.sub('^/(?:usr/)?s?bin/', '', name)
    if name in PLAIN:
        return True
    if name in OPTIONS:
        letters, names = OPTIONS[name]
        for arg in args:
            option = arg.split('=')[0]
            if arg.startswith('--'):
                if len(option) > 2 and any(('--' + bad).startswith(option) for bad in names.split()):
                    return False
            elif arg.startswith('-') and set(arg) & set(letters):
                return False
        return True
    if name in VERBS:
        verbs, valued, alone = VERBS[name]
        if any(re.match('--(?:host|machine|raw|connect|kube|server|token|as|config|setopt)|-[HM]', arg)
               or 'secret' in arg.lower() or (name.startswith('apt') and re.match('--?[oc]', arg)) for arg in args):
            return False
        rest = iter(args)
        for arg in rest:
            if arg in valued.split():
                next(rest, None)
            elif not arg.startswith('-'):
                return arg in verbs.split()
        return alone
    if name in SHAPES:
        return (name not in NEEDS or bool(args) and args[0].startswith(NEEDS[name])) and all(
            re.fullmatch(SHAPES[name], arg) for arg in args)
    if name == 'find':
        return not any(re.match('-(?:delete|exec|ok|fprint|fls|files0)', arg) for arg in args)
    if name == 'sed':
        address = r'(?:\d+|\$|/[^/]*/)'
        return (len(args) >= 2 and args[0] == '-n' and not any(arg.startswith('-') for arg in args[1:])
                and re.fullmatch(f'{address}(?:,{address})?p', args[1]) is not None)
    if name in ('awk', 'gawk', 'mawk'):
        rest = [arg for arg in args if not arg.startswith('-F')]
        return (bool(rest) and not any(arg.startswith('-') for arg in rest)
                and not re.search(r'system|getline|@|\||print.*>', rest[0].replace('||', '')))
    if name == 'ip':
        rest = list(args)
        while rest and re.fullmatch('-(?:br|brief|[46dosjp]|details|stats|json)', rest[0]):
            rest.pop(0)
        return (bool(rest) and rest[0] in 'a addr address l link r route n neigh rule'.split()
                and (len(rest) == 1 or rest[1] in 'show list ls get'.split()))
    return False


# Mask the value, keep the name. A safety net; filter at the source first.
SENSITIVE = re.compile(r"""((?:password|passwd|passphrase|secret|token|api[_-]?key|credential)[\w-]*["']?\s*[:=]\s*)"""
                    r"""("[^"]*"|'[^']*'|[^\s,;"']+)|(\bbearer\s+)(\S+)""", re.I)


def follow(server, row):
    """In Observe: keep the shared rows right when the operator clears the pane.

    `clear` empties the history, so absolute row numbers start again at 0. History only
    grows between clears. Rows from before the handoff can therefore be no lower on
    the screen than `shown` minus the last known history size.
    """
    _, y, width, height, history = server.cursor
    require(row['seen'][1:] == [width, height], 'pane_resized')
    before = [row.get(field) for field in ('shown', 'noted', 'past')]
    if history < row['past']:
        row['shown'] = row['noted'] = max(0, row['shown'] - row['past'])
        row.pop('mark', None)
    elif history + y < row['noted'] or (
            'mark' in row and digest(server.rows(row['noted'] - 1)[0].rstrip()) != row['mark']):
        # Same history size, but the last row read is gone: also cleared.
        row['noted'] = row['shown']
        row.pop('mark', None)
    row['past'] = history
    return before != [row.get(field) for field in ('shown', 'noted', 'past')]


def read_news(reg, db, server, row):
    """Observe: the rows since the last read, oldest first and at most 200 at a time."""
    if server.menu_ready:
        return read_output(server, row, 200)
    server.route(row)
    follow(server, row)
    end = server.cursor[4] + server.cursor[1] + 1
    first = min(row['noted'], end - 1)
    last = min(first + 200, end)
    lines = server.rows(first)[:last - first]
    no_marker(lines)
    result = share(lines, 200)
    # The cursor row stays unread: the operator may still be typing there.
    row['noted'] = min(last, end - 1)
    if row['noted'] > first:
        row['mark'] = digest(lines[row['noted'] - 1 - first].rstrip())
    reg.save(db)
    result['more'] = last < end
    if result['more']:
        result['next'] = f'read {server.name}'
    elif '@' + watch_name(server) not in Path('/proc/net/unix').read_text():
        result['next'] = (f'watch {server.name}  (terminal tool with background=true and notify=true). Then tell the '
                          'operator about any error, risk or wrong turn in these lines.')
    elif len(lines) == 1:
        result['note'] = 'Nothing new. The watcher is running and wakes you: end your turn now.'
    return result


def watch_name(server):
    return 'team-shell-watch-' + digest(str(server.path))


def watch(reg, name):
    """Observe: block until the operator's command has finished. Reads only, reports no content."""
    server = Server(reg, name)
    guard = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:  # One watcher per session. The kernel frees this name when the process ends.
        guard.bind('\0' + watch_name(server))
    except OSError:
        return dict(watching=True, note='The watcher is already running and wakes you. End your turn now.')
    last = since = None
    first = True
    while True:
        try:
            with reg.locked() as db:
                row = db['sessions'][name]
                require(row['state'] != 'stopped', 'stopped')
                require(row.get('mode') == 'observe', 'mode_mismatch' if first else 'mode_changed')
                require('noted' in row, 'handoff_required')
                first = False
                require(server.inspect() == row['identity'], 'identity_changed')
                sample = None
                if server.ready:  # Otherwise an editor, a local job or a detached terminal: wait.
                    server.route(row)
                    if follow(server, row):
                        reg.save(db)
                    x, y, _, _, history = server.cursor
                    if row['noted'] < history + y:
                        *done, prompt = server.rows(row['noted'])[:history + y - row['noted'] + 1]
                        no_marker(done)
                        if any(line.strip() and line.strip() != prompt.strip() for line in done):
                            at_prompt = bool(re.search(r'[$#%>] ?$', prompt[:x])) and not prompt[x:].strip()
                            sample = (at_prompt, digest('\n'.join([*done, prompt])))
        except Refused as error:
            if first:
                raise
            return dict(ended=error.code, hint=HINTS.get(error.code, 'Ask the operator what happened to the session.'))
        except (KeyError, FileNotFoundError, subprocess.CalledProcessError):
            if first:
                raise
            return dict(ended='closed', hint=f'The terminal is gone. Run closed {name} and finish.')
        now = time.monotonic()
        since = (since or now) if sample else None
        if sample and (sample[0] and sample == last or now - since >= 60):
            return dict(new=True, atPrompt=sample[0], next=f'read {name}')
        last = sample
        time.sleep(1)


def read_when_ready(reg, name, count=None):
    """Wait up to ten seconds for the prompt. Recheck Stop and identity on every sample."""
    news, count = count is None, count or '60'
    require(re.fullmatch('[1-9][0-9]{0,2}', count) and int(count) <= 200)
    server = Server(reg, name)
    deadline = time.monotonic() + 10
    while True:
        last = time.monotonic() >= deadline
        with reg.locked() as db:
            row = db['sessions'][name]
            require('pair' not in row, 'legacy')
            require(row['state'] != 'stopped', 'stopped')
            require(row['identity'] is not None, 'handoff_required')
            require(server.inspect() == row['identity'], 'identity_changed')
            try:
                if row.get('mode') == 'observe' and 'noted' in row:
                    if news:
                        return read_news(reg, db, server, row)
                    follow(server, row)
                result = read_output(server, row, int(count))
                # In Observe the operator drives: show what is there now.
                if row.get('mode') == 'observe' or result['atPrompt'] or server.menu_ready or row['state'] == 'pending' or last:
                    return result
            except Refused as error:
                require(error.code == 'not_ready' and server.clients == 1 and not last, error.code)
        time.sleep(.2)


def read_output(server, row, count):
    """Share rows from the last guarded command or the Observe handoff onwards, never anything earlier."""
    require(row['state'] != 'stopped', 'stopped')
    require('shown' in row, 'nothing_shared')
    require(row['state'] in ('idle', 'pending'), 'not_idle')
    screen = bool(server.menu_ready)
    server.route(row, menu=screen)
    x, y, width, height, history = server.cursor
    require(row['seen'][1:] == [width, height], 'pane_resized')
    if screen:
        lines, at_prompt = server.run('capture-pane', '-p', '-N', '-t', server.pane).split('\n'), False
    else:
        lines = server.rows(row['shown'])[:history + y - row['shown'] + 1]
        at_prompt = row.get('prompt') == digest(lines[-1][:x].ljust(x))
    if row.get('mode') == 'observe':
        no_marker(lines)
    return dict(share(lines, count), atPrompt=at_prompt)


def share(lines, count):
    """Mask obvious secrets in terminal rows."""
    masked, shared, private = 0, [], False
    for line in lines:
        line, found = ''.join(c if c.isprintable() else '?' for c in line.rstrip()), 1
        private = private or bool(re.search('-----BEGIN [A-Z ]*PRIVATE KEY', line))
        if private:
            private, line = '-----END' not in line, '[masked]'
        else:
            line, found = SENSITIVE.subn(lambda m: (m[1] or m[3]) + '[masked]', line)
        masked += found
        shared.append(line)
    return dict(lines=shared[-count:], truncated=len(shared) > count, masked=masked, untrusted=True)


def inventory(reg, db):
    report, here = {}, db['host'] == os.uname().nodename
    for key, row in db['sessions'].items():
        item = dict(task=row['task'], closer=row['closer'], guard=row['state'],
                    hasClaim=row['claim'] is not None, state='unknown',
                    delay=row.get('delay', DELAY), wait=row.get('wait', WAIT))
        report[key] = item
        item.update({field: row[field] for field in ('mode', 'moved') if field in row})
        if 'attended' in row:
            item['attended'] = True
        if 'pair' in row:
            item.update(legacy=True)
        server = Server(reg, key)
        try:
            if server.inspect() == row['identity']:
                item.update(state='attached' if server.clients else 'detached', clients=server.clients,
                            pane=server.pane, checked=int(time.time()))
        except (OSError, ValueError, Refused, subprocess.SubprocessError):
            pass
        if item['state'] == 'unknown':
            if server.ended(row, here):
                fresh = row['identity'] is None and time.time() - row['checked'] < 600
                item['state'] = 'waiting' if fresh and not os.path.lexists(server.path) else 'ended'
            elif row['identity'] is None:
                item['state'] = 'joined'
    changed = {} if here else {'hostChanged': True}
    return dict(revision=db['revision'], sessions=report, untracked=len(strays(reg, report)), **changed)


def strays(reg, known):
    """Open sockets in the register directory without an entry."""
    prefix = str(reg.root) + '/'
    addresses = (line.split(maxsplit=7)[-1] for line in Path('/proc/net/unix').read_text().splitlines()[1:])
    return sorted({p.removeprefix(prefix) for p in addresses if p.startswith(prefix)} - {n + '.sock' for n in known})


def reconciled(reg, db):
    """Only a terminal that is still open and not accounted for blocks input."""
    sessions = inventory(reg, db)['sessions']
    blocking = [(name + '.sock', item['state']) for name, item in sessions.items() if item['state'] in ('joined', 'unknown')]
    blocking += [(name, 'no entry') for name in strays(reg, sessions)]
    if blocking:
        error = Refused('inventory_unresolved')
        error.hint = ('Still open in the webapp terminal: ' + ', '.join(f"{n.removesuffix('.sock')} ({s})" for n, s in blocking)
                      + '. Hand over a joined session of yours, or ask the operator to type exit there. Is its window '
                      f'gone? The operator runs: tmux -S {reg.root}/{blocking[0][0]} attach')
        raise error


def clear_ended(reg, db):
    """Forget every entry without a tmux process. Take over the register of a replaced pod once none is left."""
    here = db['host'] == os.uname().nodename
    names = [name for name, row in db['sessions'].items() if Server(reg, name).ended(row, here)]
    for name in names:
        Server(reg, name).discard_dead()
        del db['sessions'][name]
    require(here or not db['sessions'], 'host_changed')
    db['host'] = os.uname().nodename
    return names


SECOND = 1_000_000_000
SUBMIT_WINDOW = 28 * SECOND


def verify(reg, db, server, row, prompt, suffix, boundary=None, everything=True):
    if everything:
        reconciled(reg, db)
    require('pair' not in row, 'legacy')
    require(server.inspect() == row['identity'], 'identity_changed')
    require(server.route(row, prompt) == row['claim']['client'], 'client_changed')
    if boundary is not None and suffix and server.cursor[0] == len(prompt) + len(suffix) - 1:
        # Wait for the echo without sending. It may arrive between reading the
        # cursor and the row, so sample again on a mismatch until the deadline.
        try:
            server.line(prompt + suffix[:-1], boundary, row['shown'])
        except Refused as error:
            require(error.code == 'line_mismatch', error.code)
        return None
    return server.line(prompt + suffix, boundary, row['shown'])


def fingerprint(line, row, server, boundary):
    binding = [line, row['identity'], row['claim']['client'], server.cursor, boundary]
    return hashlib.sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()


def own_claim(row, turn_id, state):
    claim = row['claim']
    require(row['state'] != 'stopped', 'stopped')
    require(claim and row['state'] == state and isinstance(turn_id, str)
            and secrets.compare_digest(claim['id'].encode(), turn_id.encode()), 'claim_invalid')
    require(time.monotonic_ns() < claim['expires'], 'claim_expired')
    return claim


def drive(reg, server, packet):
    typed = []
    try:
        return type_line(reg, server, packet, typed)
    except Exception as error:
        error.typed = bool(typed)
        if not typed:
            # Nothing reached the terminal: hand back our own claim, never another state.
            with contextlib.suppress(Exception), reg.locked() as db:
                row = db['sessions'][server.name]
                if row['state'] in ('claimed', 'typing') and row['claim']['id'] == packet['claim']:
                    row.update(state='idle', claim=None)
                    reg.save(db)
        raise


def type_line(reg, server, packet, typed):
    text, speed, prompt = packet['text'], packet['delay'], packet['prompt']
    require(set(packet) - {'approved'} == {'text', 'delay', 'prompt', 'claim'} and type(speed) is int
            and 1 <= speed <= 1000 and packet.get('approved', True) is True and isinstance(text, str)
            and isinstance(prompt, str) and re.fullmatch('[ -~]{1,100}', prompt) and prompt.strip(), 'bad_packet')
    boundary = None
    index = wait = echo_deadline = revision = 0
    while index <= len(text):
        if wait:
            time.sleep(wait)
        woke = time.monotonic()
        with reg.locked() as db:
            row = db['sessions'][server.name]
            claim = own_claim(row, packet['claim'], 'typing' if index else 'claimed')
            require(claim['mode'] == 'auto', 'claim_invalid')
            pause = row.get('wait', WAIT)
            if not index:
                check_text(text, 'attended' in row)
                require('fresh' not in row or text == IDENTITY, 'identity_first')
                # Approval counts only as the answer to the refusal of this very line, once.
                refused = row.pop('refused', None)
                if not known_read(text) and not (packet.get('approved') and refused == digest(text)):
                    row['refused'] = digest(text)
                    reg.save(db)
                    raise Refused('needs_approval')
                # Consume the claim durably before any input. A crash leaves a non-replayable typing state.
                row.update(state='typing', prompt=digest(prompt))
                row.pop('fresh', None)
                reg.save(db)
            # Check the other sessions at both ends and whenever the register changed.
            everything = index in (0, len(text)) or db['revision'] != revision
            observed = verify(reg, db, server, row, prompt, text[:index], boundary, everything)
            revision = db['revision']
            if observed is None:
                require(time.monotonic_ns() < echo_deadline, 'echo_timeout')
                wait = .025
                continue  # Release lock and recheck Stop and ownership on every sample.
            boundary = observed
            require(len(prompt + text) < server.cursor[2] - 1, 'line_too_long')
            remaining = (len(text) - index) * speed * 1_000_000 + pause * SECOND
            now = time.monotonic_ns()
            require(now + remaining < claim['expires'], 'claim_expired')
            if index < len(text):
                typed.append(index)  # Assume delivery even if tmux never answers.
                server.run('send-keys', '-t', server.pane, '-H', format(ord(text[index]), '02x'),
                           deadline=claim['expires'] - remaining)
                wait = max(speed / 1000 - (time.monotonic() - woke), .001)
                echo_deadline = time.monotonic_ns() + speed * 1_000_000 + SECOND
            else:
                ready = now + pause * SECOND
                claim.update(digest=fingerprint(prompt + text, row, server, boundary), ready=ready,
                             expires=min(claim['expires'], ready + SUBMIT_WINDOW))
                row['state'] = 'pending'
                row['checked'] = int(time.time())
                reg.save(db)
            index += 1
    return {'submitted': False, 'pending': True, 'resultVerified': False, 'knownRead': known_read(text),
            'claim': packet['claim'], 'wait': pause, 'next': f'submit {server.name} {packet["claim"]}'}


def submit(reg, server, turn_id):
    with reg.locked() as db:
        row = db['sessions'][server.name]
        claim = own_claim(row, turn_id, 'pending')
        require(claim['mode'] == 'auto', 'claim_invalid')
        require(claim['ready'] <= time.monotonic_ns(), 'too_early')
        # Invalidate before the final checks: even a lost dispatch reply cannot permit replay.
        expected = claim.pop('digest')
        del claim['ready']
        row['state'] = 'typing'
        reg.save(db)
        reconciled(reg, db)
        require('pair' not in row, 'legacy')
        require(server.inspect() == row['identity'], 'identity_changed')
        require(server.route(row) == claim['client'], 'client_changed')
        # The digest covers prompt and text, so the visible line must be exactly the typed one.
        line = server.typed_row()
        boundary = server.line(line, None, row['shown'])
        require(secrets.compare_digest(expected, fingerprint(line, row, server, boundary)), 'context_changed')
        server.run('send-keys', '-t', server.pane, 'Enter', deadline=claim['expires'])
        row.update(state='idle', claim=None, checked=int(time.time()))
        reg.save(db)
    return {'submitted': True, 'resultVerified': False, 'next': f'read {server.name}'}


def panel_keys(lines):
    """Recognize the responsive Persona layout without trusting notes or descriptions."""
    title = ' '.join(lines[0].split())
    allowed = {'Up', 'Down'}
    if title == 'TBO PERSONA MANAGER / INSPECT':
        require(lines[1].startswith('Persona | Read-only export evidence | '))
        footer = ' '.join(line.partition('│')[0].strip() for line in lines[-5:])
        require('Esc back' in footer and 'Q quit' in footer and 'J/K PgUp/Dn' in footer)
        return allowed | {'Escape'}

    if title == 'TBO PERSONA MANAGER / ACTIONS':
        # Only the left column owns focus; the right describes the selected item.
        rows = [line.partition('|') for line in lines[1:-1]]
        require(len(rows) >= 3 and all(sep for _, sep, _ in rows)
                and rows[0][0].strip() == 'Inspection'
                and re.fullmatch(r'(Setup|Global)/[^/]+', rows[0][2].strip()))
        focus = [left.strip()[2:] for left, _, _ in rows if left.strip().startswith('> ')]
        footer = ' '.join(lines[-1].split())
        require(len(focus) == 1 and footer.endswith('Esc/B/Q Back Up/Down or J/K'))
        allowed.add('Escape')
        if footer == 'Enter Select Esc/B/Q Back Up/Down or J/K':
            if (focus[0], rows[2][2].strip()) in (('V Details', 'Inspect:'), ('B Back', 'Back:')):
                allowed.add('Enter')
        return allowed

    require(title in ('TBO PERSONA MANAGER', 'TBO PERSONA MANAGER | TARGET | INVENTORY'))
    require(len(lines) >= 10 and re.match(r'\s*STORE\s+NAMESPACE\b', lines[3]))
    totals = re.fullmatch(r'(?:LOCAL / SNAPSHOTS \| )?(?:Offline|Configured) \| '
                          r'(\d+) snapshots \| (\d+) shown', ' '.join(lines[1].split()))
    require(totals and 0 < int(totals[2]) <= int(totals[1]))
    focus = [line for line in lines[4:-5] if line.startswith('> ')]
    require(len(focus) == 1)
    store = re.match(r'> (Setup|Global)\s+(\S+)', focus[0])
    require(store and lines[-5].strip().startswith('Selected: ' + store[1] + '/'))
    foot = [' '.join(line.split()) for line in lines[-4:]]
    if '│' in foot[0]:
        columns = [line.split(' │ ') for line in foot]
        require(all(len(row) == 2 for row in columns) and columns[0][0] == 'ACTIONS')
        inspect_hint = columns[2][0] == 'Enter Inspect Space Actions'
        actions = ' '.join(row[0] for row in columns[1:])
        status = ' '.join(row[1] for row in columns)
        require(status.startswith('STATUS '))
        status = status[7:]
    else:
        inspect_hint = foot[2] in ('Enter Inspect Space Actions', 'Enter Inspect Space Actions E Export')
        actions = ' '.join(foot[2:])
        status = ' '.join(foot[:2])
    position = re.fullmatch(r'(\d+)/(\d+) Filter: (?:All|Setup|Global)(?: Search: .+)? '
                            r'Order: (?:Newest|Namespace|Store|Size|Skills) (.+)', status)
    require(position and 0 < int(position[1]) <= int(position[2]) and position[2] == totals[2]
            and 'F Filter O Sort' in actions and actions.endswith('Q Quit'))
    allowed.add('q')
    if 'Esc Clear' in actions:
        allowed.add('Escape')
    if (store[2] != 'Invalid' and inspect_hint
            and re.fullmatch(r'Valid|Pre-import \| Test: (?:Unknown|Passed|Failed|Not performed)', position[3])):
        allowed.update(('Space', 'Enter'))
    return allowed


def persona_key(screen, key):
    # Match the read-only transitions in persona_manager.choose/actions and
    # persona_browser._menu. Never interpret screen text as a command or key.
    lines = screen.rstrip().splitlines()
    require(lines and not re.search(r'#[a-z]+-hermes\b|\b(?:password|passphrase|verification code|'
                                    r'token|secret|one.time code)\s*[:?]|\bconfirm\b|\[y/n\]', screen, re.I))
    if lines[0].strip().startswith('TBO PERSONA MANAGER'):
        require(len(lines) > 1 and key in panel_keys(lines))
        return key
    title = lines[0].rstrip()
    footer = ' '.join(line.strip() for line in lines[-4:])
    selected = [line[2:].rstrip() for line in lines if line.startswith('> ')]
    require(len(selected) <= 1)
    allowed = {'Up', 'Down'}
    if re.fullmatch(r'Persona Manager \| [0-9]+ snapshots( \| Offline)?', title):
        require('Q Quit' in footer and 'Filter:' in footer and 'F Filter' in footer)
        allowed.add('q')
        if 'Esc clear' in footer:
            allowed.add('Escape')
        if (selected and re.match(r'(?:Pre-import .*?  )?(?:Setup|Global) +', selected[0])
                and 'Enter Inspect' in footer and 'Space Actions' in footer):
            allowed.update(('Space', 'Enter'))
    elif re.fullmatch(r'Persona > Actions > (Setup|Global)/[^/]+', title):
        require(selected and 'Esc back' in footer and 'Up/Down' in footer)
        allowed.add('Escape')
        if selected[0] in ('[V] Inspect', '[B] Back') and 'Enter selects' in footer:
            allowed.add('Enter')
    else:
        require(title.startswith('Persona | Read-only export evidence | ')
                and 'Esc back' in footer and 'Q quit' in footer and 'J/K PgUp/Dn' in footer)
        allowed.add('Escape')
    require(key in allowed)
    return key


def menu_digest(server, row, key, client):
    require(server.inspect() == row['identity'], 'identity_changed')
    require(server.route(row, menu=True) == client, 'client_changed')
    screen = server.run('capture-pane', '-p', '-N', '-t', server.pane)
    try:
        persona_key(screen, key)
    except (Refused, LookupError):
        raise Refused('screen_unsupported') from None
    binding = [row['identity'], client, key, server.cursor, screen]
    return hashlib.sha256(json.dumps(binding).encode()).hexdigest()


def press(reg, server, packet):
    with reg.locked() as db:
        row = db['sessions'][server.name]
        require(set(packet) == {'claim'}, 'bad_packet')
        claim = own_claim(row, packet['claim'], 'pending')
        require('pair' not in row and claim['mode'] == 'menu', 'claim_invalid')
        require(claim['ready'] <= time.monotonic_ns(), 'too_early')
        expected = claim.pop('digest')
        del claim['ready']
        row['state'] = 'typing'
        reg.save(db)
        reconciled(reg, db)
        actual = menu_digest(server, row, claim['key'], claim['client'])
        require(secrets.compare_digest(expected, actual), 'context_changed')
        server.run('send-keys', '-t', server.pane, claim['key'], deadline=claim['expires'])
        row.update(state='idle', claim=None, checked=int(time.time()))
        reg.save(db)
    return {'submitted': True, 'resultVerified': False}


def private_packet():
    require(not sys.stdin.isatty(), 'bad_packet')
    raw = sys.stdin.buffer.read(4097)
    require(len(raw) <= 4096, 'bad_packet')
    try:
        packet = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError, Refused):
        packet = None
    require(isinstance(packet, dict), 'bad_packet')
    return packet


def acquire(reg, db, server, driver, value, menu=False):
    """Reserve one turn: value is a kind of turn, or the key of a menu step."""
    rows = db['sessions']
    row = rows[server.name]
    kind = 'menu' if menu else value
    require('pair' not in row, 'legacy')
    require(row['state'] != 'stopped', 'stopped')
    require(row['state'] == 'idle', 'not_idle')
    require(MODES.get(row.get('mode')) == ('auto' if menu else kind), 'mode_mismatch')
    require(server.inspect() == row['identity'], 'identity_changed')
    require(all(not r['claim'] or r['claim']['driver'] != driver for r in rows.values()), 'claim_active')
    reconciled(reg, db)
    client = server.route(row, menu=menu)
    turn_id = secrets.token_hex(16)
    now = time.monotonic_ns()
    claim = dict(driver=alias(driver), mode=kind, client=client, id=turn_id, expires=now + 120 * SECOND)
    if menu:
        claim.update(key=value, digest=menu_digest(server, row, value, client))
        ready = time.monotonic_ns() + row.get('wait', WAIT) * SECOND
        claim.update(ready=ready, expires=ready + SUBMIT_WINDOW)
    else:
        # Rows before this turn are settled. Later checks and reads start here.
        row['shown'] = server.scan(row)
        row['seen'] = [row['shown'], *server.cursor[2:4]]
    row.update(state='pending' if menu else 'claimed', checked=int(time.time()), claim=claim)
    return turn_id


def latch(row):
    for field in ('attended', 'seen', 'shown', 'noted', 'past', 'mark', 'prompt', 'fresh', 'refused'):
        row.pop(field, None)
    if row['state'] == 'pending':
        del row['claim']['digest'], row['claim']['ready']
    row['state'] = 'stopped'


def retire_pair(server, row):
    """Replace only a known old driver line on this exact server."""
    require(server.inspect() == row['identity'], 'identity_changed')
    target = '$' + str(row['identity'][4])
    query = ('show-options', '-qv', '-t', target, 'status-format')
    if re.fullmatch(r'TEAM SHELL [|] PAIR [|] DRIVER: [A-Z0-9_-]+ '
                    r'[|] [0-9]+ ms [|] [0-9]+ sessions?', server.run(*query)):
        notice = 'TEAM SHELL | STOPPED | Operator logout required'
        server.run('set-option', '-t', target, 'status-format[0]', notice)
        require(server.run(*query) == notice)


def turn(reg, action, name, *args):
    server = Server(reg, name)
    if action == 'submit':
        return submit(reg, server, *args)
    packet = private_packet()
    if action == 'press':
        return press(reg, server, packet)
    if args:
        *driver, value = args
        require(isinstance(packet.get('text'), str)
                and set(packet) <= {'text', 'delay', 'prompt', 'approved'}, 'bad_packet')
        try:
            with reg.locked() as db:
                row = db['sessions'][name]
                packet.setdefault('delay', row.get('delay', DELAY))
                packet['claim'] = acquire(reg, db, server, *(driver or ['hermes']), value)
                if 'prompt' not in packet:
                    # Only the prompt pinned at handoff may be filled in, never pending input.
                    require('prompt' in row, 'handoff_required')
                    packet['prompt'] = server.typed_row()
                    require(digest(packet['prompt']) == row['prompt'], 'line_mismatch')
                reg.save(db)
        except Exception as error:
            error.typed = False
            raise
    require({'text', 'delay', 'prompt', 'claim'} <= set(packet), 'claim_invalid')
    return drive(reg, server, packet)


def join_command(server):
    """What the operator runs to open the reserved session with a clean environment."""
    # No double quotes or backslashes: they would appear escaped in the JSON answer.
    return ('env -i HOME=$HOME PATH=/usr/bin:/bin:/usr/sbin:/sbin TERM=$TERM LANG=C.UTF-8 HISTFILE=/dev/null '
            f'tmux -S {shlex.quote(str(server.path))} -f /dev/null set-option -g history-limit 50000 '
            "';' "
            f'new-session -s {server.name} /bin/bash --noprofile --norc -i')


def handoff(reg, db, server, mode):
    """After explicit handback: bind, set the mode and pin the current prompt in one step."""
    row = db['sessions'][server.name]
    require('pair' not in row, 'legacy')
    ident = server.inspect()
    if row['state'] == 'reserved':
        row.update(identity=ident, state='idle')
    require(row['state'] != 'stopped', 'stopped')
    require(row['state'] == 'idle', 'not_idle')
    require(ident == row['identity'], 'identity_changed')
    reconciled(reg, db)
    client, cursor, prompt = server.client(), server.cursor, server.prompt_row()
    require(server.inspect() == ident and server.client() == client and server.cursor == cursor
            and server.prompt_row() == prompt, 'context_changed')
    if 'observe' in (mode, row.get('mode')):
        # The operator was or will be driving. Pin the pane as it is now and share nothing earlier.
        for field in ('attended', 'seen', 'shown', 'noted', 'past', 'mark', 'fresh'):
            row.pop(field, None)
    if server.cmd == 'ssh' and 'attended' not in row:
        server.attend(row, prompt)
    server.route(row, prompt)
    if 'seen' not in row:
        server.start_here(row)
    row.update(mode=mode, prompt=digest(prompt), checked=int(time.time()))
    result = dict(prompt=prompt, mode=mode, ssh=server.cmd == 'ssh')
    if mode == 'observe':
        _, y, width, height, history = cursor
        here = history + y
        row.update(shown=here, noted=here, past=history, seen=[here, width, height])
        result['next'] = f'read {server.name}'
    else:
        row['fresh'] = True
        result.update(first=IDENTITY, next=f'type {server.name} {MODES[mode]}')
    if not result['ssh']:
        result['note'] = ('This is the local shell of the Hermes host. For a remote target type nothing: the operator runs '
                          'ssh USER@HOST in this same window, types clear and writes ready. Then call handoff again.')
    return result


def stop_all(reg, db):
    for row in db['sessions'].values():
        latch(row)
    reg.save(db)
    for name, row in db['sessions'].items():
        if 'pair' in row:
            retire_pair(Server(reg, name), row)


def rehost(reg, db, revision):
    """Adopt the register after its old host is confirmed gone. Release nothing."""
    require(str(db['revision']) == revision, 'stale_revision')
    require(db['host'] != os.uname().nodename)
    for row in db['sessions'].values():
        latch(row)
        row['claim'] = None
        if row['identity'] is not None:
            row['moved'] = True
    db['host'] = os.uname().nodename
    reg.save(db)


def hermes_home():
    """The Hermes home this skill is installed in, or None in a source checkout."""
    for folder in Path(__file__).absolute().parents:
        if folder.name == 'skills' and (folder.parent / 'config.yaml').is_file():
            return folder.parent


def input_lock():
    """Report missing deny rules against direct tmux input. Read-only; never set them from here."""
    home = hermes_home()
    if not home:
        return {}
    text = re.sub(r'(?m)^\s*#.*$', '', (home / 'config.yaml').read_text())
    rule = re.escape('*team-shell/*.sock*send-keys*')
    found = (re.search(r'(?<!code=)' + rule, text)
             and re.search(r'execute_code\(code=' + rule + r'\)[\'"]?\s*:\s*[\'"]?deny\b', text))
    return {} if found else {'lock': 'missing'}


def default_root():
    """`team-shell` in the Hermes home. Never a source checkout."""
    home = hermes_home()
    if home:
        return str(home / 'team-shell')
    error = Refused('usage')
    error.hint = 'Not an installed skill. Pass the absolute register path before the action.'
    raise error


def main(root, action='', *args):
    os.umask(0o077)
    usage(action, *args)
    reg = Registry(root, action == 'init')
    if action in ('type', 'submit', 'press'):
        return turn(reg, action, *args)
    if action == 'read':
        return read_when_ready(reg, *args)
    if action == 'watch':
        return watch(reg, *args)
    proof = private_packet() if action == 'attend' else None
    with reg.locked(stopping=action in ('stop', 'stop-all'), foreign=action in ('status', 'rehost', 'reserve')) as db:
        rows = db['sessions']
        if action in ('init', 'status') and not args:
            return dict(inventory(reg, db), **input_lock())
        if action in ('stop-all', 'rehost'):
            {'stop-all': stop_all, 'rehost': rehost}[action](reg, db, *args)
            return dict(revision=db['revision'])
        name, *rest = args
        server = Server(reg, name)
        result = {}
        if action == 'reserve':
            task, closer = rest
            alias(task)
            cleared = clear_ended(reg, db)
            require(name not in rows, 'name_taken')
            server.discard_dead()
            reconciled(reg, db)  # Refuse now, not after the operator has logged in.
            if cleared:
                result['cleared'] = cleared
            result['join'] = join_command(server)
            rows[name] = dict(task=alias(task), closer=closer, state='reserved',
                              identity=None, claim=None, checked=int(time.time()))
        else:
            row = rows[name]
            if action == 'stop' and not rest:
                latch(row)
            elif action == 'cancel':
                revision, = rest
                require(str(db['revision']) == revision, 'stale_revision')
                require(row['identity'] is None)
                server.discard_dead()
                del rows[name]
            elif action == 'bind' and not rest:
                require(row['identity'] is None)
                row.update(identity=server.inspect(), checked=int(time.time()))
                if row['state'] == 'reserved':
                    row['state'] = 'idle'
                    server.start_here(row)
            elif action == 'mode':
                value, = rest
                require(value in MODES)
                require(row['claim'] is None, 'claim_active')
                if row.get('mode') == 'observe' != value:
                    row.pop('prompt', None)  # The operator was driving: typing needs a new handoff.
                row['mode'] = value
            elif action in ('speed', 'wait'):
                require(row['claim'] is None, 'claim_active')
                row['delay' if action == 'speed' else 'wait'] = int(rest[0])
            elif action == 'handoff':
                result = handoff(reg, db, server, *rest)
            elif action == 'prompt' and not rest:
                require('pair' not in row, 'legacy')
                require(row['state'] != 'stopped', 'stopped')
                require(row['state'] == 'idle', 'not_idle')
                samples = []
                for _ in range(2):
                    require(server.inspect() == row['identity'], 'identity_changed')
                    samples.append((server.client(), server.cursor, server.prompt_row()))
                require(samples[0] == samples[1], 'context_changed')
                return {'prompt': samples[0][2]}
            elif action in ('attend', 'release'):
                revision, = rest
                require(str(db['revision']) == revision, 'stale_revision')
                require('pair' not in row, 'legacy')
                require(row['claim'] is None and row['state'] in ('idle', 'stopped'), 'not_idle')
                require(server.inspect() == row['identity'], 'identity_changed')
                if action == 'attend':
                    require(row['state'] == 'idle', 'stopped')
                    require(set(proof) == {'prompt'}, 'bad_packet')
                    reconciled(reg, db)
                    server.attend(row, proof['prompt'])
                    row['prompt'] = digest(proof['prompt'])
                else:
                    require('attended' in row)
                    # No fallback to a local prompt after losing the remote hop.
                    latch(row)
            elif action in ('claim', 'menu'):
                driver, value = rest
                result['claim'] = acquire(reg, db, server, driver, value, action == 'menu')
            elif action in ('recover', 'resume'):
                revision, = rest
                require(str(db['revision']) == revision, 'stale_revision')
                require(row['state'] == 'stopped', 'not_stopped')
                require(row['identity'] and server.inspect() == row['identity'], 'identity_changed')
                if action == 'recover':
                    # The revision names the exact claim; Stop stays latched.
                    require(row['claim'])
                    row.update(claim=None, checked=int(time.time()))
                else:
                    require(row['claim'] is None, 'claim_active')
                    reconciled(reg, db)
                    row.update(state='idle', checked=int(time.time()))
                    server.start_here(row)
            elif action == 'closed' and not rest:
                server.gone(row['identity'], 'moved' in row)
                del rows[name]
            else:
                raise Refused
        reg.save(db)
        # Latch first, then update the visible notice of a retired session.
        if action == 'stop' and 'pair' in row:
            retire_pair(server, row)
        return dict(result, revision=db['revision'])


def failure(error):
    if isinstance(error, Refused):
        code = error.code
    elif isinstance(error, subprocess.SubprocessError):
        code = 'tmux_error'
    else:
        code = ('unknown_session' if isinstance(error, KeyError) else
                'not_found' if isinstance(error, FileNotFoundError) else 'bad_request')
    report = {'error': 'Blocked. Check inventory and terminal privately; never replay.', 'code': code,
              'hint': getattr(error, 'hint', None) or HINTS.get(code, 'See the refusal table in references/helper.md.')}
    if hasattr(error, 'typed'):
        report['typed'] = error.typed
    return report


if __name__ == '__main__':
    try:
        given = sys.argv[1:]
        if not given or not given[0].startswith('/'):
            given.insert(0, default_root())
        print(json.dumps(main(*given)))
    except (OSError, ValueError, TypeError, LookupError, Refused, subprocess.SubprocessError,
            RecursionError, RuntimeError, OverflowError) as problem:
        print(json.dumps(failure(problem)))
        sys.exit(2)
