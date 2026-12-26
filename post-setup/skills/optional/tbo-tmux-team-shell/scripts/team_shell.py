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
    pass


def require(ok):
    if not ok:
        raise Refused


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


def validate(db):
    require(set(db) == {'revision', 'sessions', 'host'} and type(db['revision']) is int
            and db['revision'] >= 0 and db['host'] == os.uname().nodename
            and isinstance(db['sessions'], dict) and len(db['sessions']) <= 32)
    for key, row in db['sessions'].items():
        alias(key)
        require(set(row) - {'pair', 'attended', 'floor'} == {'task', 'closer', 'identity', 'state', 'claim', 'checked'})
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
    def locked(self, stopping=False):
        deadline = time.monotonic() + (5 if stopping else 0)
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(time.monotonic() < deadline)
                time.sleep(.005)
        try:
            require(os.path.samestat(os.fstat(self.fd), (self.root / 'lock').lstat()))
            yield self.read()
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
            require(deadline is not None and time.monotonic_ns() < deadline)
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
        require(self.menu_ready if menu else self.ready)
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
        require(self.cmd == 'ssh' and 'attended' not in row
                and re.fullmatch(r'[ -~]{1,97}[$>] ?', prompt)
                and not re.search('password|passphrase|token|verification|pin code', prompt, re.I))
        client = self.client()
        _, y, _, _, history = self.cursor
        floor = history + y
        self.line(prompt, None, floor)
        row.update(floor=floor, attended=dict(client=client, size=list(self.cursor[2:4]),
                   prompt=hashlib.sha256(prompt.encode('ascii')).hexdigest()))

    def route(self, row, prompt=None, menu=False):
        client = self.client(menu=menu)
        pin = row.get('attended')
        if self.cmd == 'ssh':
            require(pin and pin['client'] == client and pin['size'] == list(self.cursor[2:4]))
            if prompt is not None:
                require(pin['prompt'] == hashlib.sha256(prompt.encode('ascii')).hexdigest())
        else:
            require(not pin and 'floor' not in row and (menu or self.cmd == 'bash'))
        return client

    def line(self, expected, boundary, floor=None):
        x, y, width, height, history = self.cursor
        require(len(expected) < width - 1 and 0 <= y < height)
        # Never return a captured line, history or arbitrary tmux error to the caller.
        # Refuse truncated context and even ambiguous/old markers. Never export history.
        # A private SSH login may precede the handoff. Do not fetch those rows.
        require(0 <= history < self.history_limit)
        if floor is None:
            start = -history
        else:
            # Do not retrieve scrollback on an attended route, even when a
            # resize has reflowed the private history. Pin geometry in route().
            require(0 <= floor <= history + y and history - floor <= 200)
            start = max(0, floor - history)
        require(start >= -200)
        captured = self.run('capture-pane', '-p', '-N', '-t', self.pane, '-S', str(start))
        lines = captured.split('\n')
        require(len(lines) == height - start and '-hermes' not in ''.join(
            line.rstrip() for line in lines).lower())
        text = lines.pop(y - start)
        require(text.rstrip(' ') == expected.rstrip(' ') and x == len(expected))
        point = (y, width, height, history, hashlib.sha256('\n'.join(lines).encode()).hexdigest())
        require(boundary is None or point == boundary)
        return point

    def gone(self, ident):
        require(ident is not None)
        try:
            require(start_time(ident[2]) != ident[3])
        except FileNotFoundError:
            require(Path('/proc/self/stat').exists())
        for entry in Path('/proc/net/unix').read_text().splitlines()[1:]:
            require(entry.split(maxsplit=7)[-1] != str(self.path))
        if os.path.lexists(self.path):
            st = self.path.lstat()
            require(stat.S_ISSOCK(st.st_mode) and [st.st_dev, st.st_ino] == ident[:2])


def inventory(reg, db):
    report = {}
    for key, row in db['sessions'].items():
        item = dict(task=row['task'], closer=row['closer'], guard=row['state'],
                    hasClaim=row['claim'] is not None, state='unknown')
        report[key] = item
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
    return dict(revision=db['revision'], sessions=report, untracked=len(extra))


def reconciled(reg, db):
    report = inventory(reg, db)
    require(not report['untracked'] and all(s['state'] != 'unknown' for s in report['sessions'].values()))


SECOND = 1_000_000_000


def verify(reg, db, server, row, prompt, suffix, boundary=None):
    reconciled(reg, db)
    require('pair' not in row)
    require(server.inspect() == row['identity'] and server.route(row, prompt) == row['claim']['client'])
    if (boundary is not None and suffix and 'attended' in row
            and server.cursor[0] == len(prompt) + len(suffix) - 1):
        # Only an exact, unchanged pre-echo screen may wait. No extra input.
        server.line(prompt + suffix[:-1], boundary, row['floor'])
        return None
    return server.line(prompt + suffix, boundary, row.get('floor'))


def fingerprint(packet, row, server, boundary):
    binding = [packet, row['identity'], row['claim']['client'], server.cursor, boundary]
    return hashlib.sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()


def drive(reg, server, packet):
    text, speed, prompt = packet['text'], packet['delay'], packet['prompt']
    require(set(packet) == {'text', 'delay', 'prompt', 'claim'} and type(speed) is int
            and 1 <= speed <= 1000 and re.fullmatch('[ -~]{1,256}', text)
            and re.fullmatch('[ -~]{1,100}', prompt) and prompt.strip())
    boundary = None
    # Consume the claim durably before any input. A crash leaves a non-replayable typing state.
    index = 0
    wait = 0
    echo_deadline = 0
    while index <= len(text):
        if wait:
            time.sleep(wait)
        with reg.locked() as db:
            row = db['sessions'][server.name]
            claim = row['claim']
            require(row['state'] == ('typing' if index else 'claimed') and claim
                    and secrets.compare_digest(claim['id'], packet['claim'])
                    and time.monotonic_ns() < claim['expires'])
            auto = claim['mode'] == 'auto'
            if not index:
                row['state'] = 'typing'
                reg.save(db)
            observed = verify(reg, db, server, row, prompt, text[:index], boundary)
            if observed is None:
                require(time.monotonic_ns() < echo_deadline)
                wait = .025
                continue  # Release lock and recheck Stop and ownership on every sample.
            boundary = observed
            require(len(prompt + text) < server.cursor[2] - 1)
            remaining = (len(text) - index) * speed * 1_000_000 + (2 * SECOND if auto else 0)
            now = time.monotonic_ns()
            require(now + remaining < claim['expires'])
            if index < len(text):
                server.run('send-keys', '-t', server.pane, '-H', format(ord(text[index]), '02x'),
                           deadline=claim['expires'] - remaining)
                wait = speed / 1000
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
    return {'submitted': False, 'pending': auto, 'resultVerified': False,
            'feedback': [] if auto else ['enter_pressed', 'correction']}


def submit(reg, server, packet):
    with reg.locked() as db:
        row = db['sessions'][server.name]
        claim = row['claim']
        require(row['state'] == 'pending' and claim['mode'] == 'auto' and claim['ready'] <= time.monotonic_ns() < claim['expires']
                and secrets.compare_digest(claim['id'], packet['claim']))
        # Invalidate before the final checks: even a lost dispatch reply cannot permit replay.
        digest = claim.pop('digest')
        del claim['ready']
        row['state'] = 'typing'
        reg.save(db)
        boundary = verify(reg, db, server, row, packet['prompt'], packet['text'])
        require(secrets.compare_digest(digest, fingerprint(packet, row, server, boundary)))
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
    require(server.inspect() == row['identity'] and server.route(row, menu=True) == client)
    screen = server.run('capture-pane', '-p', '-N', '-t', server.pane)
    persona_key(screen, key)
    binding = [row['identity'], client, key, server.cursor, screen]
    return hashlib.sha256(json.dumps(binding).encode()).hexdigest()


def press(reg, server, packet):
    with reg.locked() as db:
        row = db['sessions'][server.name]
        claim = row['claim']
        require('pair' not in row and row['state'] == 'pending' and claim['mode'] == 'menu'
                and set(packet) == {'claim'} and secrets.compare_digest(claim['id'], packet['claim'])
                and claim['ready'] <= time.monotonic_ns() < claim['expires'])
        expected = claim.pop('digest')
        del claim['ready']
        row['state'] = 'typing'
        reg.save(db)
        reconciled(reg, db)
        actual = menu_digest(server, row, claim['key'], claim['client'])
        require(secrets.compare_digest(expected, actual))
        server.run('send-keys', '-t', server.pane, claim['key'], deadline=claim['expires'])
        row.update(state='idle', claim=None, checked=int(time.time()))
        reg.save(db)
    return {'submitted': True, 'resultVerified': False}


def private_packet():
    require(not sys.stdin.isatty())
    raw = sys.stdin.buffer.read(4097)
    require(len(raw) <= 4096)
    return json.loads(raw, object_pairs_hook=unique)


def main(root, action, *args):
    os.umask(0o077)
    reg = Registry(root, action == 'init' and not args)
    if action in ('type', 'submit', 'press'):
        name, = args
        packet = private_packet()
        operation = {'type': drive, 'submit': submit, 'press': press}[action]
        return operation(reg, Server(reg, name), packet)
    if action in ('recover', 'attend'):
        proof = private_packet()
    with reg.locked(stopping=action == 'stop') as db:
        rows = db['sessions']
        if action in ('init', 'status') and not args:
            return inventory(reg, db)
        name, *rest = args
        server = Server(reg, name)
        result = {}
        if action == 'reserve':
            task, closer = rest
            require(name not in rows and not os.path.lexists(server.path))
            rows[name] = dict(task=alias(task), closer=closer, state='reserved',
                              identity=None, claim=None, checked=int(time.time()))
        else:
            row = rows[name]
            if action == 'stop' and not rest:
                row.pop('attended', None)
                if row['state'] == 'pending':
                    del row['claim']['digest'], row['claim']['ready']
                row['state'] = 'stopped'
            elif action == 'cancel':
                revision, = rest
                require(str(db['revision']) == revision and row['identity'] is None
                        and not os.path.lexists(server.path))
                del rows[name]
            elif action == 'bind' and not rest:
                require(row['identity'] is None)
                row.update(identity=server.inspect(), checked=int(time.time()))
                if row['state'] == 'reserved':
                    row['state'] = 'idle'
            elif action in ('attend', 'release'):
                revision, = rest
                require(str(db['revision']) == revision and 'pair' not in row
                        and row['claim'] is None and row['state'] in ('idle', 'stopped')
                        and server.inspect() == row['identity'])
                if action == 'attend':
                    require(row['state'] == 'idle' and set(proof) == {'prompt'})
                    reconciled(reg, db)
                    server.attend(row, proof['prompt'])
                else:
                    require('attended' in row)
                    del row['attended']
                    # No fallback to a local prompt after losing the remote hop.
                    row['state'] = 'stopped'
            elif action in ('claim', 'menu'):
                require('pair' not in row)
                driver, value = rest
                require(row['state'] == 'idle' and server.inspect() == row['identity'])
                require(all(not r['claim'] or r['claim']['driver'] != driver for r in rows.values()))
                reconciled(reg, db)
                menu = action == 'menu'
                mode = 'menu' if menu else value
                require(menu or mode in ('manual', 'auto'))
                client = server.route(row, menu=menu)
                result['claim'] = secrets.token_hex(16)
                claim = dict(driver=alias(driver), mode=mode, client=client, id=result['claim'],
                             expires=time.monotonic_ns() + 120 * SECOND)
                if menu:
                    digest = menu_digest(server, row, value, client)
                    now = time.monotonic_ns()
                    claim.update(key=value, digest=digest, ready=now + 2 * SECOND,
                                 expires=now + 30 * SECOND)
                row.update(state='pending' if menu else 'claimed', checked=int(time.time()), claim=claim)
            elif action in ('recovery-id', 'recover', 'resume'):
                revision, = rest
                require(str(db['revision']) == revision and row['identity']
                        and server.inspect() == row['identity'])
                claim = row['claim']
                if action == 'recovery-id':
                    # Only export a latched, unusable token to a private pipe.
                    require(row['state'] == 'stopped' and claim and stat.S_ISFIFO(os.fstat(1).st_mode))
                    return {'claim': claim['id']}
                if action == 'recover':
                    require(claim and set(proof) == {'claim'}
                            and secrets.compare_digest(claim['id'], proof['claim']))
                    row.pop('attended', None)
                    row.update(state='stopped', claim=None, checked=int(time.time()))
                else:
                    require(row['state'] == 'stopped' and claim is None)
                    reconciled(reg, db)
                    row.update(state='idle', checked=int(time.time()))
            elif action == 'closed' and not rest:
                server.gone(row['identity'])
                del rows[name]
            else:
                raise Refused
        reg.save(db)
        # Latch first. Retire only a known old driver line on this exact server.
        if action == 'stop' and 'pair' in row:
            require(server.inspect() == row['identity'])
            target = '$' + str(row['identity'][4])
            query = ('show-options', '-qv', '-t', target, 'status-format')
            if re.fullmatch(r'TEAM SHELL [|] PAIR [|] DRIVER: [A-Z0-9_-]+ '
                            r'[|] [0-9]+ ms [|] [0-9]+ sessions?', server.run(*query)):
                notice = 'TEAM SHELL | STOPPED | Operator logout required'
                server.run('set-option', '-t', target, 'status-format[0]', notice)
                require(server.run(*query) == notice)
        return dict(result, revision=db['revision'])


if __name__ == '__main__':
    try:
        print(json.dumps(main(*sys.argv[1:])))
    except (OSError, ValueError, TypeError, LookupError, Refused, subprocess.SubprocessError,
            RecursionError, RuntimeError, OverflowError):
        print(json.dumps({'error': 'Blocked. Check inventory and terminal privately; never replay.'}))
        sys.exit(2)
