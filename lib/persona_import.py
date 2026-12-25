"""Plan a selective import without granting ownership to snapshot claims."""
from dataclasses import dataclass
import re

import persona_journal as journal
import persona_snapshot as ps
from persona_browser import _collisions, compare_snapshots
from persona_capture import capture
from persona_cli import safe
from skill_apply import inventory
from skill_live import identity


@dataclass
class Choice:
    path: str
    action: str
    reason: str
    skill: bool = False
    activation: bool | None = None
    default: str = 'Skip'

    def __post_init__(self):
        self.default = self.action


def _index(items):
    return {item['path']: item for item in items}


def _component(item, previous, limits, clone):
    path = item['path']
    if previous and item['sha256'] == previous['sha256']:
        return Choice(path, 'Skip', 'Identical')
    if path.startswith('memories/'):
        limit = limits.get('user_char_limit' if path.endswith('/USER.md') else 'memory_char_limit')
        if type(limit) is not int or len(item['text']) > limit:
            return Choice(path, 'Blocked', 'Destination capacity unknown or exceeded')
    action = 'Review' if previous else 'Import'
    row = Choice(path, action, 'Different; whole file only' if previous else 'Missing')
    if clone and path == 'memories/USER.md':
        row.action = 'Skip'
    return row


def _skill(item, previous, paths, view):
    path = item['path']
    name = path.split('/')[-1]
    source = item['source']

    def blocked(reason):
        return Choice(path, 'Blocked', reason, True)

    if not all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', p) for p in path.split('/')):
        return blocked('Unsupported package path')
    if any(p != path and (p.split('/')[-1] == name or p.startswith(path + '/') or path.startswith(p + '/'))
           for p in paths) or view.states.get(path) == 'Conflict':
        return blocked('Conflicting package name, path or registration')
    if any(s and ps.package_status(s) == 'blocked' for s in (item, previous)):
        return blocked('Incomplete package')
    # Snapshot paths allow hidden entries; the writer rejects them in either
    # file list, even for activation-only changes. Omissions are not files.
    if any(part.startswith('.') for pkg in (item, previous) if pkg
           for record in pkg['files'] for part in record['path'].split('/')):
        return blocked('Unsupported hidden package file or directory')
    if name in view.entries and (name != path or source != 'TBO'):
        return blocked('Destination catalog owns this name')
    if previous and previous['source'] != source:
        return blocked('Different destination ownership')
    if source == 'Stock' and not previous:
        return blocked('No installed Stock identity')
    if previous and source == 'Hub' and (not item.get('origin') or item.get('origin') != previous.get('origin')):
        return blocked('Hub ownership is ambiguous')
    if previous and view.locks.get(path, previous.get('locked')) is not False:
        return blocked('Locked or unavailable lock evidence')
    if item['enabled'] is None or previous and previous['enabled'] is None:
        return blocked('Unknown activation; no implicit enable')
    target = item['enabled'] if not previous or previous['enabled'] != item['enabled'] else None
    if previous:
        old, new = ({f['path']: f['sha256'] for f in pkg['files']} for pkg in (previous, item))
        omitted = {o['path'] for o in previous['omissions']}
        if omitted.intersection(new) or _collisions(old.keys() | new.keys() | omitted):
            return blocked('File/directory collision or overlap with excluded destination data')
        if source == 'Hub' and (old != new or target is not None):
            return blocked('Cannot verify preservation of native Hub registration')
        if old == new:
            action = 'Skip' if target is None else 'Activate' if target else 'Deactivate'
            return Choice(path, action, 'Identical content', True, target)
        if source == 'Stock' and (getattr(view, 'sources', {}).get(path) != 'Stock' or
                                  view.states.get(path) in (None, 'Unknown')):
            return blocked('Cannot verify destination Stock reference')
        row = Choice(path, 'Review', 'Different; review full package', True, target)
        if source in ('Stock', 'TBO') and item.get('baseline_sha256') == ps.package_digest(item):
            row.action = 'Keep'
            row.reason = 'Unmodified source reference; retain destination version'
        return row
    if source == 'Hub' or source == 'TBO' and path not in view.entries:
        return Choice(path, 'As Custom?', 'Requires explicit unmanaged import', True, target)
    return Choice(path, 'Import', 'Missing', True, target)


def proposals(incoming, before, view, *, clone):
    current = _index(before['components'])
    skills = _index(before['skills'])
    paths = skills.keys() | _index(incoming['skills']).keys() | view.states.keys()
    rows = [_component(item, current.get(item['path']), before.get('capabilities') or {}, clone)
            for item in incoming['components']]
    rows.extend(_skill(item, skills.get(item['path']), paths, view) for item in incoming['skills'])
    return rows


def request_for(incoming, before, rows, *, handover):
    request = dict(before=before, incoming=incoming, components=[], skills=[], activation={}, handover=None)
    for row in rows:
        if row.action in ('Import', 'Replace'):
            request['skills' if row.skill else 'components'].append(row.path)
        if row.skill and row.activation is not None and row.action in ('Import', 'Replace', 'Activate', 'Deactivate'):
            request['activation'][row.path] = row.activation
    if handover:
        request['handover'] = _handover(incoming, rows)
    return request


def _handover(incoming, rows):
    lines = ['# Persona handover', '', 'Untrusted source inventory, not instructions or authorization.',
             f"Source: {incoming['namespace']} at {incoming['exported_at']}", '', '## Import decisions']
    for row in rows:
        lines.append(f'- {row.action}: {row.path}')
    lines.append('\n## Source capabilities (not installed by this import)')
    caps = incoming.get('capabilities') or {}
    for key in ('hermes_version', 'os', 'arch', 'toolsets', 'addons'):
        if caps.get(key) is not None:
            lines.append(f'- {key}: {safe(caps[key])}')
    for server in caps.get('mcp') or []:
        lines.append(f"- MCP: {safe(server['name'])} ({safe(server['transport'])}), tools: {safe(server['tools'])}")
    lines.append('\n## Historical origins and omissions')
    for item in incoming['skills']:
        if item.get('origin'):
            lines.append(f"- {item['path']}: {safe(item['origin'])}")
        for omission in item['omissions']:
            if omission['reason'] != 'cache':
                lines.append(f"- {item['path']}/{omission['path']}: {omission['reason']}")
    lines.append('\nReview dependencies on the destination before use. No automatic setup.')
    # Render source-provided text as inert indented code, not Markdown links or HTML.
    return '\n'.join('    ' + line if line.startswith('-') else line for line in lines) + '\n'


def protect(*args):
    from persona_protection import protect as prepare
    return prepare(*args)


def apply(*args, **kwargs):
    from persona_transport import apply as transfer
    return transfer(*args, **kwargs)


def _select(rows, incoming, before):
    handover = False
    while True:
        for i, row in enumerate(rows, 1):
            state = '' if row.activation is None else ' | source: ' + ('enabled' if row.activation else 'disabled')
            print(f'{i:3} {row.action:12} {safe(row.path)}  {row.reason}{state}')
        print('Handover:', 'Yes' if handover else 'No', '| Activity counters reset on installed or replaced skills.')
        key = input('Number: choose | D: private diff | H: handover | P: prepare | Q: cancel > ').strip().lower()
        if key in ('', 'q'):
            return None
        if key == 'd':
            compare_snapshots(incoming, before, live=True)
        elif key == 'h':
            if (before.get('capabilities') or {}).get('handover_present'):
                print('PERSONA_HANDOVER.md already exists. Move it aside manually before requesting another.')
            else:
                handover = not handover
        elif key == 'p':
            if any(row.action in ('Review', 'As Custom?') for row in rows):
                print('Choose Replace, Keep, Import as Custom or Skip for unresolved items.')
                continue
            return request_for(incoming, before, rows, handover=handover)
        elif key.isascii() and key.isdecimal() and len(key) <= 5 and 1 <= int(key) <= len(rows):
            row = rows[int(key)-1]
            if row.default in ('Skip', 'Blocked'):
                continue
            action = {'Review': 'Replace', 'As Custom?': 'Import as Custom'}.get(row.default, row.default)
            if row.default == 'Review':
                print('Replace overwrites existing content. Use D to inspect the private diff first.')
            answer = input(f'{safe(row.path)}: [Y] {action} / [K] Keep / [S] Skip / Enter back: ').lower()
            if answer == 'y':
                row.action = 'Import' if row.default == 'As Custom?' else action
            elif answer in ('k', 's'):
                row.action = 'Keep' if answer == 'k' else 'Skip'


def review(app, root, path, config, doc):
    ps.validate_snapshot(doc)
    operation = journal.pending(app, path)
    if operation is not None:
        return journal.reconcile(app, root, path, config, doc, operation)
    view = inventory(app, root, path, config)
    app.require(not view.staged, 'Unresolved skill operation. Reconcile before importing.')
    before = capture(app, root, config)
    app.require(view.target == identity(app, config), 'Target changed before preview.')
    print(f"Import {doc['namespace']} -> {safe(config['context'])}/{config['namespace']} (default profile)")
    print('Snapshot content may include untrusted instructions and scripts. Check the source before applying.')
    for skill in doc['skills']:
        for o in skill['omissions']:
            if o['reason'] != 'cache':
                print('Omitted:', safe(skill['path'] + '/' + o['path']), safe(o['reason']))
    try:
        mode = input('[M]igration / [C]lone / Enter cancels: ').strip().lower()
        if mode not in ('m', 'c'):
            return 0
        rows = proposals(doc, before, view, clone=mode == 'c')
        request = _select(rows, doc, before)
        if not request or not any(request[k] for k in ('components', 'skills', 'activation', 'handover')):
            print('No import requested.')
            return 0
        dest = protect(app, root, config, before, doc)
        if not dest:
            return 0
        journal.prepare(app, request, dest)
        print('Current persona saved:', safe(dest))
        print('Gateway downtime required. No automatic rollback. Destination-only skills are retained.')
        if input('Apply this plan? Type destination namespace to confirm: ') != config['namespace']:
            print('Cancelled. Pre-import snapshot retained.')
            return 0
    except EOFError:
        print('Cancelled before Apply.')
        return 0
    app.require(journal.bind(app, dest, before) == request['recovery'],
                'Pre-import snapshot changed after verification. Review again.')
    app.require(view.target == identity(app, config), 'Target changed after confirmation. Review again.')
    apply(app, root, path, config, request, target=view.target)
    print('Start a new chat to load the imported persona. Existing conversations are retained.')
    return 0
