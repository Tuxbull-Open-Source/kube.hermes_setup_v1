"""Read-only current comparisons. No package data is cached on the view."""
import base64
import hashlib
import inspect
import json
import re
import subprocess
from contextlib import ExitStack
from pathlib import Path

import skill_compare as compare
import skill_live
import skill_runtime as runtime
from skill_transport import gateway


def _tree(parent, path, optional=False, catalog=False):
    """Shared by checkout and isolated gateway. Open each component relative to a held fd."""
    files = {}
    total = 0
    with ExitStack() as stack:
        for part in path.parts:
            if part == '..':
                raise ValueError
            try:
                parent = stack.enter_context(runtime.directory(parent, part))
            except FileNotFoundError:
                if optional:
                    return None
                raise
        for folder, rel, info in runtime.package_files(parent):
            total += info.st_size
            if (total > 16777216 or rel.name == '.env' or len(str(rel)) > 512
                    or catalog and not runtime.safe_path(str(rel))
                    or rel.name == 'SKILL.md' and len(rel.parts) > 1):
                raise ValueError
            body = runtime.read(folder, rel.name, 4194304)
            files[str(rel)] = compare.File(body, info.st_mtime, digest=hashlib.sha256(body).hexdigest())
    return files


def _gateway(request):
    runtime.drop_privileges()
    name = request['name']
    stock = request['source'] == 'Stock'
    reference = baseline = None
    with runtime.directory(None, '/opt/data') as home:
        if runtime.read(home, '.hermes-setup-id', 64) != request['identity'].encode():
            raise ValueError
        with runtime.directory(home, 'skills') as store:
            # Discover ownership without hashing unrelated image packages.
            collisions, packages = runtime.discover(store, set(request['catalog']), (), '' if stock else None)
            manifest, hubs = runtime.origins(store)
            if name in collisions or any(str(Path(h['install_path'])) == name for h in hubs.values()):
                raise ValueError
            if stock:
                if packages.get(name) != ['Stock', 'Unknown']:
                    raise ValueError
                recorded = manifest[Path(name).name]
                if re.fullmatch('[a-f0-9]{32}', recorded):
                    baseline = recorded
                reference = _tree(None, Path('/opt/hermes/skills') / name, optional=True)
                if not reference or 'SKILL.md' not in reference:
                    reference = None
            local = _tree(store, Path(name), optional=not stock, catalog=not stock)

    def fingerprint(files):
        if files is None:
            return None
        if not stock:
            return {p: f.digest for p, f in files.items()}
        # Same order and exclusions as runtime.stock_digest, over this snapshot.
        value = hashlib.md5(usedforsecurity=False)
        for path, file in files.items():
            value.update(path.encode())
            value.update(file.data)
        return value.hexdigest()

    if request['mode'] == 'summary':
        return [fingerprint(local), fingerprint(reference), baseline]
    if not stock:
        reference = {p: compare.File(base64.b64decode(data, validate=True), stamp)
                     for p, (data, stamp) in request['reference'].items()}
    if not reference or 'SKILL.md' not in reference:
        raise ValueError
    if request['mode'] == 'files':
        report = compare.compare_files(reference, local or {})
        return [report.reference, report.installed, [vars(row) for row in report.rows]]
    if request['mode'] == 'diff':
        diff = compare.build_diff(reference, local or {}, source=request['source'], path=request['path'])
        return [diff.partial, [[line.text, line.style, line.old, line.new] for line in diff.lines]]
    raise ValueError


def _checkout(view, name):
    for base in ('examples/skills', 'post-setup/skills/optional'):
        files = _tree(None, view.root / base / name, optional=True, catalog=True)
        if files is not None:
            if {p: f.data for p, f in files.items()} != view.entries[name].files:
                raise ValueError
            return files
    raise ValueError


def _query(view, name, mode='summary', **options):
    target = getattr(view, 'target', None)
    if (not isinstance(target, tuple) or len(target) != 3 or not getattr(view, 'config', None)
            or view.states.get(name) in (None, 'Conflict')
            or view.sources.get(name) != ('TBO' if name in view.entries else 'Stock')
            or any(not part or part.startswith('.') for part in name.split('/'))
            or not name.isprintable() or len(name) > 256):
        raise ValueError
    app, config = view.app, view.config
    request = dict(identity=config['installation_id'], catalog=list(view.entries),
                   name=name, source=view.sources[name], mode=mode, **options)
    if name in view.entries and mode != 'summary':
        request['reference'] = {p: [base64.b64encode(f.data).decode(), f.mtime]
                                for p, f in _checkout(view, name).items()}
    program = '\n'.join([inspect.getsource(runtime), inspect.getsource(compare),
                         'import base64; runtime = compare = sys.modules[__name__]',
                         inspect.getsource(_tree), inspect.getsource(_gateway),
                         'try: print(json.dumps(_gateway(json.load(sys.stdin)), separators=(",", ":")))',
                         'except (OSError, ValueError, KeyError, TypeError, RecursionError): print("{}")'])
    if skill_live.identity(app, config) != view.target:
        raise ValueError
    raw = gateway(app, config, program, data=json.dumps(request), timeout=20)
    # Wire framing includes per-line styles and numbers in addition to unified output.
    if skill_live.identity(app, config) != view.target or len(raw) > (16777216 if mode == 'diff' else 4194304):
        raise ValueError
    payload = json.loads(raw)
    if not isinstance(payload, list):
        raise ValueError
    if mode == 'summary':
        local, image, baseline = payload
        if name in view.entries:
            if image is not None or baseline is not None or local is not None and (
                    not isinstance(local, dict) or len(local) > 2048 or not all(
                        runtime.safe_path(p) and re.fullmatch('[a-f0-9]{64}', value)
                        for p, value in local.items())):
                raise ValueError
        elif not all(value is None or re.fullmatch('[0-9a-f]{32}', value) for value in payload):
            raise ValueError
    return payload


def _relation(a, b):
    if not a or not b:
        return 'Unknown'
    return 'Identical' if a == b else 'Different'


def _git(root, *args):
    return subprocess.run(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', '-C', str(root), *args],
                          capture_output=True, timeout=3, text=True, check=True).stdout.strip()


def _revision(root):
    try:
        rev = _git(root, 'rev-parse', '--short=12', 'HEAD')
        if re.fullmatch('[0-9a-f]{12,64}', rev):
            if _git(root, 'status', '--porcelain', '--untracked-files=normal', '--ignore-submodules=all'):
                return rev + ' + local changes'
            tags = _git(root, 'tag', '--points-at', 'HEAD').splitlines()
            return next((t + ' ' + rev for t in tags if re.fullmatch(r'v?[0-9][a-zA-Z0-9.-]{0,40}', t)), rev)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return 'Unknown'


def describe(view, name):
    source = view.sources.get(name)
    if source not in ('Stock', 'TBO'):
        return []
    reference = installed = baseline = None
    label = 'Running Hermes image: Unknown' if source == 'Stock' else 'Installer checkout: Unknown'
    try:
        if source == 'Stock':
            installed, reference, baseline = _query(view, name)
            tag = re.fullmatch(r'docker.io/nousresearch/hermes-agent:(v[0-9.]+)@sha256:[a-f0-9]{64}', view.target[1][7])
            if tag:
                label = 'Running Hermes image: ' + tag[1]
        else:
            baseline = view.baselines.get(name)
            reference = {p: f.digest for p, f in _checkout(view, name).items()}
            label = 'Installer checkout: ' + _revision(view.root)
            installed, _, _ = _query(view, name)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError, view.app.InputError):
        pass
    return ['Reference: ' + label,
            'Installed vs baseline: ' + _relation(installed, baseline),
            'Reference vs baseline: ' + _relation(reference, baseline),
            'Installed vs reference: ' + _relation(installed, reference)]


def _number(value):
    return type(value) is int and 0 <= value <= 4194304


def _report(reference, installed, rows):
    if not all(_number(n) and n <= 2048 for n in (reference, installed)):
        raise ValueError
    if not isinstance(rows, list) or not max(reference, installed) <= len(rows) <= reference + installed:
        raise ValueError
    result = []
    for data in rows:
        row = compare.Row(**data)
        if (not isinstance(row.path, str) or not 0 < len(row.path) <= 512
                or row.state not in ('Identical', 'Local', 'Missing', 'Modified', 'Conflict', 'Unknown')
                or row.reason not in ('', 'Too large', 'Too large (work limit)', 'Binary',
                                      'Unknown', 'Conflict', 'Unavailable')
                or not all(v is None or _number(v) for v in (row.size, row.added, row.removed))
                or not all(re.fullmatch(r'–|[0-9-]{10} [0-9:]{8} UTC', stamp)
                           for stamp in (row.installed_time, row.reference_time))):
            raise ValueError
        result.append(row)
    return compare.Report(result, reference, installed)


def show(view, name, screen=None):
    """Only the viewer's Enter/A callback requests text, freshly rechecking both sides."""
    if view.sources.get(name) not in ('TBO', 'Stock'):
        return 'back'
    errors = (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError, view.app.InputError)
    warning = compare.Diff((compare.Line('! Comparison unavailable: unsafe, changed or over limit; omitted.',
                                         'warning'),), True)
    try:
        report = _report(*_query(view, name, 'files'))
    except errors:
        return compare.show_diff(warning, screen)

    def request(path):
        try:
            partial, rows = _query(view, name, 'diff', path=path)
            lines = tuple(compare.Line(*item) for item in rows)
            if type(partial) is not bool or not lines or any(
                    not isinstance(line.text, str) or not line.text.isprintable()
                    or line.style not in ('', 'add', 'remove', 'note', 'warning', 'header', 'hunk')
                    or not all(n is None or _number(n) for n in (line.old, line.new)) for line in lines):
                raise ValueError
            if sum(len(line.text.encode()) + 1 for line in lines) > compare.MAX_OUTPUT:
                raise ValueError
            return compare.Diff(lines, partial)
        except errors:
            return warning

    return compare.show_files(report, request, screen, skill=name)
