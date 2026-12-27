"""Cooperative Team Shell guard for dedicated Linux tmux servers. See references/helper.md."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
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


def alias(value):
    require(isinstance(value, str) and re.fullmatch(r'[a-z][a-z0-9_-]{0,31}', value))
    return value


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def check_file(fd):
    st = os.fstat(fd)
    require(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid()
            and st.st_nlink == 1 and stat.S_IMODE(st.st_mode) == 0o600)


# Which kind of turn each agreed mode permits. Observe permits none.
MODES = {'debug': 'auto', 'teaching': 'auto', 'manual': 'manual', 'observe': None}


def validate(db):
    require(set(db) == {'revision', 'sessions', 'host'} and type(db['revision']) is int
            and db['revision'] >= 0 and isinstance(db['host'], str)
            and isinstance(db['sessions'], dict) and len(db['sessions']) <= 32)
    for key, row in db['sessions'].items():
        alias(key)
        require(set(row) - {'pair', 'attended', 'floor', 'mode', 'seen', 'shown', 'moved'}
                == {'task', 'closer', 'identity', 'state', 'claim', 'checked'})
        require(row.get('mode', 'debug') in MODES and row.get('moved', True) is True)
        require(type(row.get('shown', 0)) is int and row.get('shown', 0) >= 0)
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
        row.update(floor=floor, seen=[floor, width, height],
                   attended=dict(client=client, size=[width, height],
                                 prompt=hashlib.sha256(prompt.encode('ascii')).hexdigest()))

    def route(self, row, prompt=None, menu=False):
        client = self.client(menu=menu)
        pin = row.get('attended')
        if self.cmd == 'ssh':
            require(pin and pin['client'] == client, 'handoff_required')
            require(pin['size'] == list(self.cursor[2:4]), 'pane_resized')
            if prompt is not None:
                require(pin['prompt'] == hashlib.sha256(prompt.encode('ascii')).hexdigest(), 'line_mismatch')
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
    'aa-status': '--enabled', 'crontab': '-l', 'mailq': '(?!)', 'uniq': r'-[cdiu]+|-[fsw]\d+',
    'date': r'-[IRu]\w*|--(?:iso-8601|utc|rfc-3339)(?:=\w+)?|\+.*|--date=.*',
    'dpkg': r'-[lLsS]|--(?:list|status|listfiles|search)|[^-].*',
    'firewall-cmd': r'--(?:state|permanent|(?:list|get|query|info)-[\w=-]+|zone=\w+)',
    'hostname': '-[fsiIdA]|--fqdn|--short', 'postconf': r'-[ndhH]|\w+', 'postqueue': '-[pj]',
    'rpm': r'-q[afilcdRv]*|--(?:query|all|last|list|info|file|changelog|requires|provides|whatprovides|'
           r'scripts|configfiles|(?:qf|queryformat)=.*)|[^-].*',
    'swapon': '--show(?:=.*)?|--noheadings|--bytes|--raw', 'sysctl': r'-[an]|[a-z][\w./-]*',
}
NEEDS = {'aa-status': '--enabled', 'crontab': '-l', 'dpkg': '-', 'firewall-cmd': '--', 'postqueue': '-',
         'rpm': '-', 'swapon': '--show', 'sysctl': ''}


def known_read(text):
    """Recognize diagnostics that need no separate approval before automatic Enter.

    A guard rail against slips, not a sandbox: aliases, functions and wrappers on
    the target stay invisible. Anything unfamiliar needs approval.
    """
    parts = words(text)
    return parts is not None and all(harmless(*part) for part in parts)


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
        if any(re.match('--(?:host|machine|raw|connect|kube|server|token|as)|-[HM]', arg)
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
        return not any(re.match('-(?:delete|exec|ok|fprint|fls)', arg) for arg in args)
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


def read_output(server, row, count):
    """Share rows from the last guarded command onwards, never anything earlier."""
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
        pin = row.get('attended')
        current = lines[-1][:x].ljust(x)
        # Local driving requires Bash itself in the foreground, so it is at its prompt.
        at_prompt = pin is None or pin['prompt'] == hashlib.sha256(current.encode()).hexdigest()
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
    return dict(lines=shared[-count:], truncated=len(shared) > count, atPrompt=at_prompt,
                masked=masked, untrusted=True)


def inventory(reg, db):
    report = {}
    for key, row in db['sessions'].items():
        item = dict(task=row['task'], closer=row['closer'], guard=row['state'],
                    hasClaim=row['claim'] is not None, state='unknown')
        report[key] = item
        item.update({field: row[field] for field in ('mode', 'moved') if field in row})
        if 'attended' in row:
            item['attended'] = True
        if 'pair' in row:
            item.update(legacy=True)
        try:
            server = Server(reg, key)
            if server.inspect() == row['identity']:
                item.update(state='attached' if server.clients else 'detached', clients=server.clients,
                            pane=server.pane, checked=int(time.time()))
        except (OSError, ValueError, Refused, subprocess.SubprocessError):
            pass
    known = {str(reg.root / (name + '.sock')) for name in report}
    prefix = str(reg.root) + '/'
    addresses = (line.split(maxsplit=7)[-1] for line in Path('/proc/net/unix').read_text().splitlines()[1:])
    extra = {p for p in addresses if p.startswith(prefix) and p not in known}
    changed = {'hostChanged': True} if db['host'] != os.uname().nodename else {}
    return dict(revision=db['revision'], sessions=report, untracked=len(extra), **changed)


def reconciled(reg, db):
    report = inventory(reg, db)
    require(not report['untracked'] and all(s['state'] != 'unknown' for s in report['sessions'].values()),
            'inventory_unresolved')


SECOND = 1_000_000_000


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


def fingerprint(packet, row, server, boundary):
    binding = [packet, row['identity'], row['claim']['client'], server.cursor, boundary]
    return hashlib.sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()


def own_claim(row, packet, state):
    claim = row['claim']
    require(row['state'] != 'stopped', 'stopped')
    require(claim and row['state'] == state and isinstance(packet.get('claim'), str)
            and secrets.compare_digest(claim['id'], packet['claim']), 'claim_invalid')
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
            and 1 <= speed <= 1000 and packet.get('approved', True) is True
            and isinstance(prompt, str) and re.fullmatch('[ -~]{1,100}', prompt) and prompt.strip())
    boundary = None
    index = wait = echo_deadline = revision = 0
    while index <= len(text):
        if wait:
            time.sleep(wait)
        woke = time.monotonic()
        with reg.locked() as db:
            row = db['sessions'][server.name]
            claim = own_claim(row, packet, 'typing' if index else 'claimed')
            auto = claim['mode'] == 'auto'
            if not index:
                check_text(text, 'attended' in row)
                require(not auto or packet.get('approved') or known_read(text), 'needs_approval')
                # Consume the claim durably before any input. A crash leaves a non-replayable typing state.
                row['state'] = 'typing'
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
            remaining = (len(text) - index) * speed * 1_000_000 + (2 * SECOND if auto else 0)
            now = time.monotonic_ns()
            require(now + remaining < claim['expires'], 'claim_expired')
            if index < len(text):
                typed.append(index)  # Assume delivery even if tmux never answers.
                server.run('send-keys', '-t', server.pane, '-H', format(ord(text[index]), '02x'),
                           deadline=claim['expires'] - remaining)
                wait = max(speed / 1000 - (time.monotonic() - woke), .001)
                echo_deadline = time.monotonic_ns() + speed * 1_000_000 + SECOND
            else:
                if auto:
                    claim.update(digest=fingerprint(packet, row, server, boundary), ready=now + 2 * SECOND,
                                 expires=min(claim['expires'], now + 30 * SECOND))
                    row['state'] = 'pending'
                else:
                    row.update(state='idle', claim=None)
                row['checked'] = int(time.time())
                reg.save(db)
            index += 1
    result = {'submitted': False, 'pending': auto, 'resultVerified': False, 'knownRead': known_read(text),
              'feedback': [] if auto else ['enter_pressed', 'correction']}
    return dict(result, claim=packet['claim']) if auto else result


def submit(reg, server, packet):
    with reg.locked() as db:
        row = db['sessions'][server.name]
        claim = own_claim(row, packet, 'pending')
        require(claim['mode'] == 'auto', 'claim_invalid')
        require(claim['ready'] <= time.monotonic_ns(), 'too_early')
        # Invalidate before the final checks: even a lost dispatch reply cannot permit replay.
        digest = claim.pop('digest')
        del claim['ready']
        row['state'] = 'typing'
        reg.save(db)
        boundary = verify(reg, db, server, row, packet['prompt'], packet['text'])
        require(secrets.compare_digest(digest, fingerprint(packet, row, server, boundary)), 'context_changed')
        server.run('send-keys', '-t', server.pane, 'Enter', deadline=claim['expires'])
        row.update(state='idle', claim=None, checked=int(time.time()))
        reg.save(db)
    return {'submitted': True, 'resultVerified': False}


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
        require(set(packet) == {'claim'})
        claim = own_claim(row, packet, 'pending')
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
    require(not sys.stdin.isatty())
    raw = sys.stdin.buffer.read(4097)
    require(len(raw) <= 4096)
    return json.loads(raw, object_pairs_hook=unique)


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
        now = time.monotonic_ns()
        claim.update(ready=now + 2 * SECOND, expires=now + 30 * SECOND)
    else:
        # Rows before this turn are settled. Later checks and reads start here.
        row['shown'] = server.scan(row)
        row['seen'] = [row['shown'], *server.cursor[2:4]]
    row.update(state='pending' if menu else 'claimed', checked=int(time.time()), claim=claim)
    return turn_id


def latch(row):
    for field in ('attended', 'seen', 'shown'):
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
    packet, server = private_packet(), Server(reg, name)
    require(isinstance(packet, dict))
    if action == 'type' and args:
        driver, value = args
        require('claim' not in packet and value in ('manual', 'auto'))
        try:
            with reg.locked() as db:
                packet['claim'] = acquire(reg, db, server, driver, value)
                reg.save(db)
        except Exception as error:
            error.typed = False
            raise
    else:
        require(not args)
    return {'type': drive, 'submit': submit, 'press': press}[action](reg, server, packet)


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


def main(root, action, *args):
    os.umask(0o077)
    reg = Registry(root, action == 'init' and not args)
    if action in ('type', 'submit', 'press'):
        return turn(reg, action, *args)
    proof = private_packet() if action == 'attend' else None
    with reg.locked(stopping=action in ('stop', 'stop-all'), foreign=action in ('status', 'rehost')) as db:
        rows = db['sessions']
        if action in ('init', 'status') and not args:
            return inventory(reg, db)
        if action in ('stop-all', 'rehost'):
            {'stop-all': stop_all, 'rehost': rehost}[action](reg, db, *args)
            return dict(revision=db['revision'])
        name, *rest = args
        server = Server(reg, name)
        result = {}
        if action == 'reserve':
            task, closer = rest
            require(name not in rows)
            server.discard_dead()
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
                row['mode'] = value
            elif action == 'read':
                count, = rest
                require(re.fullmatch('[1-9][0-9]{0,2}', count) and int(count) <= 200)
                require('pair' not in row, 'legacy')
                require(server.inspect() == row['identity'], 'identity_changed')
                return read_output(server, row, int(count))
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
                    require(set(proof) == {'prompt'})
                    reconciled(reg, db)
                    server.attend(row, proof['prompt'])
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
        code = 'not_found' if isinstance(error, (FileNotFoundError, KeyError)) else 'bad_request'
    report = {'error': 'Blocked. Check inventory and terminal privately; never replay.', 'code': code}
    if hasattr(error, 'typed'):
        report['typed'] = error.typed
    return report


if __name__ == '__main__':
    try:
        print(json.dumps(main(*sys.argv[1:])))
    except (OSError, ValueError, TypeError, LookupError, Refused, subprocess.SubprocessError,
            RecursionError, RuntimeError, OverflowError) as problem:
        print(json.dumps(failure(problem)))
        sys.exit(2)
