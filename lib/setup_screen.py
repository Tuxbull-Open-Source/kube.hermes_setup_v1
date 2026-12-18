"""One terminal session for overview, edits and review; no configuration writes."""
import io
import os
import textwrap
import unicodedata
from contextlib import contextmanager, redirect_stdout

from configure_guidance import category


def palette(curses):
    if 'NO_COLOR' in os.environ or not getattr(curses, 'has_colors', lambda: False)():
        return {}
    try:
        curses.start_color()
        curses.use_default_colors()
        orange = 208 if curses.COLORS >= 256 else curses.COLOR_YELLOW
        colors = {'ready': curses.COLOR_GREEN, 'review': orange, 'locked': curses.COLOR_RED}
        for index, (tag, color) in enumerate(colors.items(), 1):
            curses.init_pair(index, color, -1)
            colors[tag] = curses.color_pair(index)
        return colors
    except (AttributeError, curses.error, ValueError):
        return {}


def overview(c, labels, required):
    groups = {
        'Starter': [('Profile', 'starter_role')],
        'Context': [('Execution', 'ssh_target'), ('Context', 'context')],
        'Kubernetes': [('Namespace', 'namespace'), ('Storage', 'storage_class'), ('Ingress', 'ingress_class')],
        'Application': [('URL', 'public_url'), ('Capacity', 'storage_size'), ('Trusted proxies', 'trusted_proxies')],
        'Options': [('Ansible', 'ansible_bootstrap'), ('SSH keys', 'ssh_keygen'), ('Skill approval', 'skills_write_approval')],
        'Authentication / SSO': [('Mode', 'mode')],
    }
    if c.get('ssh_target'):
        groups['Context'].append(('Key path', 'ssh_identity'))
    if c.get('mode') == 'oidc':
        groups['Authentication / SSO'] += [('Issuer', 'issuer'), ('Client', 'client_id'), ('Registration', 'oidc_registration')]
    elif c.get('mode') == 'username-password':
        groups['Authentication / SSO'].append(('Username', 'username'))
    if c.get('installation_id') or c.get('session_token_auth'):
        groups['Authentication / SSO'].append(('Session token (LAN/VPN only)', 'session_token_auth'))
    defaults = {'ssh_target': 'local', 'trusted_proxies': 'loopback only', 'starter_role': 'none',
                'session_token_auth': False}
    result = {}
    for group, fields in groups.items():
        parts = []
        for title, key in fields:
            value = c.get(key, defaults.get(key, ''))
            if key == 'starter_role':
                value = labels.get(value, value)
            if key in ('public_url', 'issuer') and any(char in str(value) for char in '@?#'):
                value = '<invalid URL hidden>'
            if key == 'oidc_registration':
                value = 'acknowledged' if value else 'deferred'
            mandatory = key in required or key == 'ssh_identity'
            parts.append((key, ('*' if mandatory else '') + title + ': ' + (str(value) if value != '' else '<missing>')))
        result[group] = parts
    return result


class Screen:
    def __init__(self, window, curses):
        self.win, self.c = window, curses
        self.notes = io.StringIO()
        self.section = 'Setup'
        self.colors = palette(curses)
        self.target_state = 'Select target'
        self.saved_identity = False

    def clear_notes(self):
        self.notes.seek(0)
        self.notes.truncate()

    def draw(self, rows, width, *, input_row=None):
        self.win.erase()
        for i, (text, style) in enumerate(rows):
            self.win.addnstr(i, 0, text, width - 1, style)
            if i == input_row:
                insertion = self.win.getyx()  # terminal columns, not Python string length
        if input_row is not None:
            self.win.move(*insertion)
        self.win.refresh()

    def choose(self, title, choices, current, details=None, *, hint=None):
        items = []
        shortcuts = {}
        for i, (key, _, name) in enumerate(choices, 1):
            shortcuts[str(i)] = len(items)
            items.append((key, f'{i}. {name}'))
            for field, text in (details or {}).get(key, []):
                items.append(((key, field), '   ' + text))
        pos = next(i for i, (k, _) in enumerate(items) if k == current)
        self.win.clear()
        while True:
            h, w = self.win.getmaxyx()
            if h < 6 or w < 24:
                raise ValueError('Terminal is too small; enlarge it or use TERM=dumb.')
            blocks, selected = [], 0
            for i, (key, text) in enumerate(items):
                if i == pos:
                    selected = len(blocks)
                style = self.c.A_REVERSE if i == pos else self.c.A_BOLD if text.lstrip().startswith('*') else 0
                if details and isinstance(key, tuple):
                    tag = category(key[1], self.target_state, self.saved_identity)
                    text = f'   [{tag}] {text.lstrip()}'
                    style |= self.colors.get(tag, 0)
                blocks.extend((line, style) for line in textwrap.wrap(text, w-2, subsequent_indent='     '))
            header = [(title, self.c.A_BOLD)]
            if details:
                header[0] = (self.target_state + ' | ' + title, self.c.A_BOLD)
            if hint:
                header.extend((line, 0) for line in textwrap.wrap(hint, w-2))
            else:
                header.append(('* required | ready: editable | review: check | locked: fixed | ?: unknown' if details else '', 0))
            room = h - len(header) - 2
            if room < 2:
                raise ValueError('Enlarge the terminal to see the warning and choices, or use TERM=dumb.')
            start = min(max(0, len(blocks)-room), max(0, selected-1))
            self.draw(header +
                      blocks[start:start+room] + [('',0), ('Up/Down or number; Enter selects; Esc goes back.',0)], w)
            ch = self.win.getch()
            if ch in (self.c.KEY_UP, ord('k')):
                pos = (pos-1) % len(items)
            elif ch in (self.c.KEY_DOWN, ord('j')):
                pos = (pos+1) % len(items)
            elif ord('1') <= ch <= ord('9') and chr(ch) in shortcuts:
                pos = shortcuts[chr(ch)]
            elif ch in (10,13,self.c.KEY_ENTER):
                return items[pos][0]
            elif ch in (27,ord('q')):
                return 'Cancel' if details else None

    def decision(self, title, back, accept):
        # Reuse the text viewer for read-only detail; a single key chooses the action.
        notes = self.notes.getvalue().strip()
        self.clear_notes()
        pos, offset = 0, 0
        self.win.clear()
        while True:
            h,w = self.win.getmaxyx()
            if h < 7 or w < 24:
                raise ValueError('Terminal is too small; enlarge it or use TERM=dumb.')
            lines = [row for line in notes.splitlines() for row in textwrap.wrap(line,w-2) or ['']]
            room = h-5
            offset = max(0,min(offset,len(lines)-room))
            self.draw([(title,self.c.A_BOLD)] + [(x,0) for x in lines[offset:offset+room]] +
                      [('1. '+back,self.c.A_REVERSE if pos==0 else 0),('2. '+accept,self.c.A_REVERSE if pos else 0),
                       ('Up/Down or number; Enter selects; PgUp/PgDn details.',0)],w)
            ch = self.win.getch()
            if ch in (self.c.KEY_UP,self.c.KEY_DOWN): pos = 1-pos
            elif ch in (ord('1'),ord('2')): pos = ch-ord('1')
            elif ch in (self.c.KEY_PPAGE,self.c.KEY_NPAGE): offset += room if ch == self.c.KEY_NPAGE else -room
            elif ch in (27,ord('q')): return False
            elif ch in (10,13,self.c.KEY_ENTER): return bool(pos)

    def input(self, label):
        notes = self.notes.getvalue().strip()
        self.clear_notes()
        self.win.clear()
        value = ''
        scroll = None
        while True:
            h, w = self.win.getmaxyx()
            if h < 7 or w < 24:
                raise ValueError('Terminal is too small; enlarge it or use TERM=dumb.')
            width = w-2
            lines = [row for line in notes.splitlines() for row in textwrap.wrap(line,width) or ['']]
            labels = textwrap.wrap(label.strip(), width) or ['']
            labels = labels[-max(1,h-6):]
            room = h-5-len(labels)
            last = max(0,len(lines)-room)
            cursor = min(last, last if scroll is None else scroll)
            rows = [(self.section,self.c.A_BOLD),('',0)] + [(x,0) for x in lines[cursor:cursor+room]]
            rows.extend((x,self.c.A_BOLD) for x in labels)
            # Scroll the field horizontally when its insertion point would wrap.
            suffix = []
            cells = 0
            for char in reversed(value):
                cells += 0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in 'WF' else 1
                if cells > width-2 or len(suffix) >= width-2:
                    break
                suffix.append(char)
            input_row = len(rows)
            rows.extend([('> '+''.join(reversed(suffix)), 0), ('',0),
                         ('Enter accepts | Esc back | PgUp/PgDn details',0)])
            self.draw(rows,w,input_row=input_row)
            ch = self.win.get_wch()
            if ch in ('\r','\n',self.c.KEY_ENTER):
                return value
            if ch == '\x1b':
                return ':back'
            if ch in (self.c.KEY_BACKSPACE, '\x7f','\b'):
                value=value[:-1]
            elif ch in (self.c.KEY_PPAGE,self.c.KEY_NPAGE):
                scroll=max(0,min(last,cursor+(room if ch == self.c.KEY_NPAGE else -room)))
            elif isinstance(ch,str) and ch.isprintable():
                value += ch


@contextmanager
def session():
    try:
        import curses
    except ImportError:
        yield None
        return
    try:
        win = curses.initscr()
    except (curses.error, OSError):
        yield None
        return
    try:
        curses.noecho()
        curses.cbreak()
        win.keypad(True)
        screen = Screen(win,curses)
        with redirect_stdout(screen.notes):
            yield screen
    finally:
        win.keypad(False)
        curses.nocbreak()
        curses.echo()
        curses.endwin()
