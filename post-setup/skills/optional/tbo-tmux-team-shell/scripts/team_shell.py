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
        require(set(row) - {'pair'} == {'task', 'closer', 'identity', 'state', 'claim', 'checked'})
        if 'pair' in row:
            pair = row['pair']
            require(set(pair) == {'operator', 'delay'} and row['identity'] is not None)
            require(alias(pair['operator']) not in ('hermes', 'stopped') and len(pair['operator']) <= 16)
            require(type(pair['delay']) is int and 1 <= pair['delay'] <= 1000)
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
                require(claim['mode'] == 'auto' and type(claim['ready']) is int
                        and re.fullmatch('[a-f0-9]{64}', claim['digest']))
            require(set(claim) == fields)
            alias(claim['driver'])
            require(re.fullmatch('[a-f0-9]{32}', claim['id']) and claim['mode'] in ('manual', 'auto')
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
        self.ready = (clients == '1' and copy == dead == alt == '0' and sync in ('0', 'off')
                      and cmd in ('bash', 'ssh') and 1 < int(width) <= 500 and 1 < int(height) <= 200)
        self.cmd = cmd
        return ident

    def client(self):
        require(self.ready)
        data = self.run('list-clients', '-F', '#{client_pid}:#{client_created}:#{pane_id}')
        require(re.fullmatch(r'[0-9]+:[0-9]+:%[0-9]+', data) and data.endswith(':' + self.pane))
        return data + ':' + self.cmd

    def line(self, expected, boundary):
        x, y, width, height, history = self.cursor
        require(len(expected) < width - 1 and 0 <= y < height)
        # Never return a captured line, history or arbitrary tmux error to the caller.
        # Refuse truncated context and even ambiguous/old markers. Never export history.
        require(0 <= history <= 200 and history < self.history_limit)
        captured = self.run('capture-pane', '-p', '-N', '-t', self.pane, '-S', '-200')
        lines = captured.split('\n')
        require(len(lines) == height + history and '-hermes' not in ''.join(
            line.rstrip() for line in lines).lower())
        text = lines.pop(history + y)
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


def pair_driver(row):
    if row['state'] == 'stopped':
        return 'STOPPED'
    return 'HERMES' if row['claim'] else row['pair']['operator'].upper()


def pair_bar(row, count):
    unit = 'session' if count == 1 else 'sessions'
    return (f"TEAM SHELL | PAIR | DRIVER: {pair_driver(row)} | "
            f"{row['pair']['delay']} ms | {count} {unit}")


def pair_current(server, row):
    require(server.inspect() == row['identity'])
    target = '$' + str(row['identity'][4])
    require(server.run('show-options', '-qAv', '-t', target, 'status') == 'on')
    return target, server.run('show-options', '-qv', '-t', target, 'status-format')


def paint(server, row, count):
    target, old = pair_current(server, row)
    require(not old or re.fullmatch(r'TEAM SHELL [|] PAIR [|] DRIVER: [A-Z0-9_-]+ '
                                    r'[|] [0-9]+ ms [|] [0-9]+ sessions?', old))
    new = pair_bar(row, count)
    if new != old:
        server.run('set-option', '-t', target, 'status-format[0]', new)
        require(pair_current(server, row)[1] == new)


def refresh_pairs(reg, rows, selected):
    # Never let another server's display failure roll back a recorded stop.
    for key, row in rows.items():
        if 'pair' not in row:
            continue
        try:
            paint(Server(reg, key), row, len(rows))
        except (OSError, ValueError, Refused, subprocess.SubprocessError):
            if key == selected:
                raise


def inventory(reg, db):
    report = {}
    for key, row in db['sessions'].items():
        item = dict(task=row['task'], closer=row['closer'], guard=row['state'],
                    hasClaim=row['claim'] is not None, state='unknown')
        report[key] = item
        if 'pair' in row:
            item.update(driver=pair_driver(row), delay=row['pair']['delay'], pair=True)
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


def verify(reg, db, server, row, expected, boundary=None):
    reconciled(reg, db)
    if 'pair' in row:
        require(pair_current(server, row)[1] == pair_bar(row, len(db['sessions'])))
    require(server.inspect() == row['identity'] and server.client() == row['claim']['client'])
    return server.line(expected, boundary)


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
    for index in range(len(text) + 1):
        if index:
            time.sleep(speed / 1000)
        with reg.locked() as db:
            row = db['sessions'][server.name]
            claim = row['claim']
            require(row['state'] == ('typing' if index else 'claimed') and claim
                    and secrets.compare_digest(claim['id'], packet['claim'])
                    and time.monotonic_ns() < claim['expires'])
            auto = claim['mode'] == 'auto'
            require('pair' not in row or speed == row['pair']['delay'])
            if not index:
                row['state'] = 'typing'
                reg.save(db)
            boundary = verify(reg, db, server, row, prompt + text[:index], boundary)
            require(len(prompt + text) < server.cursor[2] - 1)
            remaining = (len(text) - index) * speed * 1_000_000 + (2 * SECOND if auto else 0)
            now = time.monotonic_ns()
            require(now + remaining < claim['expires'])
            if index < len(text):
                server.run('send-keys', '-t', server.pane, '-H', format(ord(text[index]), '02x'),
                           deadline=claim['expires'] - remaining)
            else:
                if auto:
                    claim.update(digest=fingerprint(packet, row, server, boundary), ready=now + 2 * SECOND,
                                 expires=min(claim['expires'], now + 30 * SECOND))
                    row['state'] = 'pending'
                else:
                    row.update(state='idle', claim=None)
                row['checked'] = int(time.time())
                reg.save(db)
                if 'pair' in row:
                    paint(server, row, len(db['sessions']))
    return {'submitted': False, 'pending': auto, 'resultVerified': False}


def submit(reg, server, packet):
    with reg.locked() as db:
        row = db['sessions'][server.name]
        claim = row['claim']
        require(row['state'] == 'pending' and claim['ready'] <= time.monotonic_ns() < claim['expires']
                and secrets.compare_digest(claim['id'], packet['claim']))
        # Invalidate before the final checks: even a lost dispatch reply cannot permit replay.
        digest = claim.pop('digest')
        del claim['ready']
        row['state'] = 'typing'
        reg.save(db)
        boundary = verify(reg, db, server, row, packet['prompt'] + packet['text'])
        require(secrets.compare_digest(digest, fingerprint(packet, row, server, boundary)))
        server.run('send-keys', '-t', server.pane, 'Enter', deadline=claim['expires'])
        row.update(state='idle', claim=None, checked=int(time.time()))
        reg.save(db)
        if 'pair' in row:
            paint(server, row, len(db['sessions']))
    return {'submitted': True, 'resultVerified': False}


def private_packet():
    require(not sys.stdin.isatty())
    raw = sys.stdin.buffer.read(4097)
    require(len(raw) <= 4096)
    return json.loads(raw, object_pairs_hook=unique)


def main(root, action, *args):
    os.umask(0o077)
    reg = Registry(root, action == 'init' and not args)
    if action in ('type', 'submit'):
        name, = args
        packet = private_packet()
        operation = drive if action == 'type' else submit
        return operation(reg, Server(reg, name), packet)
    if action == 'recover':
        proof = private_packet()
    with reg.locked(stopping=action in ('stop', 'take')) as db:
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
            elif action in ('pair', 'unpair'):
                require(row['state'] == 'idle' and rest[-1] == str(db['revision']))
                target, current = pair_current(server, row)
                server.client()
                require(current == (pair_bar(row, len(rows)) if 'pair' in row else ''))
                if action == 'pair':
                    operator, delay, _ = rest
                    row['pair'] = dict(operator=alias(operator), delay=int(delay))
                else:
                    require(len(rest) == 1 and 'pair' in row)
                    server.run('set-option', '-u', '-t', target, 'status-format')
                    require(not pair_current(server, row)[1])
                    del row['pair']
            elif action == 'take' and not rest:
                require('pair' in row and row['state'] != 'stopped')
                row.update(state='idle', claim=None)
            elif action in ('claim', 'give'):
                if action == 'give':
                    driver, mode, revision = rest
                    require('pair' in row and revision == str(db['revision']))
                    require(pair_current(server, row)[1] == pair_bar(row, len(rows)))
                else:
                    require('pair' not in row)
                    driver, mode = rest
                require(row['state'] == 'idle' and server.inspect() == row['identity'])
                require(all(not r['claim'] or r['claim']['driver'] != driver for r in rows.values()))
                reconciled(reg, db)
                require(mode == 'manual' or server.cmd == 'bash')
                result['claim'] = secrets.token_hex(16)
                row.update(state='claimed', checked=int(time.time()),
                           claim=dict(driver=alias(driver), mode=mode, client=server.client(),
                                      expires=time.monotonic_ns() + 120_000_000_000, id=result['claim']))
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
        if action in ('bind', 'closed', 'reserve', 'cancel'):
            refresh_pairs(reg, rows, name)
        elif name in rows and 'pair' in rows[name]:
            paint(server, rows[name], len(rows))
        return dict(result, revision=db['revision'])


if __name__ == '__main__':
    try:
        print(json.dumps(main(*sys.argv[1:])))
    except (OSError, ValueError, TypeError, LookupError, Refused, subprocess.SubprocessError,
            RecursionError, RuntimeError, OverflowError):
        print(json.dumps({'error': 'Blocked. Check inventory and terminal privately; never replay.'}))
        sys.exit(2)
