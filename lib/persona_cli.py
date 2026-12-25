"""Keep local snapshot operations independent of any installed gateway."""
import argparse
import json
import os
from pathlib import Path

import persona_snapshot as snapshots


def configure_parser(sub):
    p = sub.add_parser('persona', help='Inspect, compare or transfer a private persona snapshot.')
    commands = p.add_subparsers(dest='persona_command', required=True)
    for name, description in (
        ('manage', 'Browse setup and global snapshots, including offline.'),
        ('export', 'Write an unencrypted snapshot of the running agent.'),
        ('inspect', 'Validate and browse a local snapshot offline.'),
        ('diff', 'Compare FILE to the live agent or to a second snapshot offline.'),
        ('import', 'Review a selective import before confirming offline changes.'),
    ):
        command = commands.add_parser(name, help=description, description=description)
        command.add_argument('--config', default=argparse.SUPPRESS, help='protected configuration for live operations')
        if name in ('inspect', 'diff', 'import'):
            command.add_argument('file', metavar='FILE', type=Path, help='local JSON snapshot')
        if name == 'diff':
            command.add_argument('other', nargs='?', metavar='OTHER', type=Path, help='second snapshot instead of live state')
        if name in ('inspect', 'diff'):
            command.add_argument('--json', action='store_true', help='machine-readable summary without file bodies')
        if name == 'export':
            store = command.add_mutually_exclusive_group()
            store.add_argument('--global', dest='global_store', action='store_true', help='save in your global snapshot store')
            store.add_argument('--output', type=Path, help='new output file instead of the setup store')
            command.add_argument('--note', help='short non-secret description')


def load_target(app, path):
    path = path.absolute()
    app.require(not any(p.is_symlink() for p in (path, *path.parents)) and path.is_file()
                and path.stat().st_mode & 0o7777 == 0o600 and path.stat().st_uid == os.getuid(),
                'Live operation requires your protected mode-600 configuration.')
    config = app.validate(app.load(path))
    app.require_single_layout(config)
    return config


def safe(value):
    return ''.join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in str(value))


def export(app, root, path, *, global_store=False, output=None, note=None):
    config = load_target(app, path)
    print(snapshots.WARNING, flush=True)
    from persona_capture import capture
    doc = capture(app, root, config, note=note)
    dest = snapshots.write_snapshot(doc, root=root, global_store=global_store, output=output)
    app.require(snapshots.read_snapshot(dest) == doc, 'Snapshot readback mismatch. Do not rely on this file.')
    result = snapshots.summary(doc)
    print('Saved:', safe(dest))
    print('Online capture: best effort; not a point-in-time backup.')
    print('Skills: {skills}; limited: {limited}; blocked: {blocked}; read errors: {read_errors}'.format(**result))
    if result['blocked'] or result['read_errors']:
        raise app.InputError('Incomplete snapshot. Inspect omissions before use.')
    return 0


def run_persona(app, root, path, args):
    action = args.persona_command
    try:
        if action == 'manage':
            from persona_manager import manage
            return manage(app, root, path)
        if action == 'export':
            return export(app, root, path, global_store=args.global_store, output=args.output, note=args.note)
        doc = snapshots.read_snapshot(args.file)
        if action == 'import':
            config = load_target(app, path)
            from persona_import import review
            return review(app, root, path, config, doc)
        if action == 'inspect':
            from persona_browser import inspect_snapshot
            return inspect_snapshot(doc, json_output=args.json, size=args.file.stat().st_size)
        if args.other is not None:
            target = snapshots.read_snapshot(args.other)
        else:
            config = load_target(app, path)
            from persona_capture import capture
            target = capture(app, root, config)
        from persona_browser import compare_snapshots
        return compare_snapshots(doc, target, json_output=args.json, live=args.other is None)
    except (OSError, snapshots.SnapshotError, app.InputError) as error:
        if getattr(args, 'json', False):
            print(json.dumps({'valid': False, 'error': 'Could not verify snapshot or comparison target'}))
            return 1
        if isinstance(error, app.InputError):
            raise
        if isinstance(error, FileExistsError):
            raise app.InputError('Snapshot path already exists. Choose a new output file.') from None
        if isinstance(error, snapshots.SnapshotError):
            raise app.InputError('Persona validation failed: ' + safe(error)) from None
        raise app.InputError('Persona file operation failed. Check path, permissions and available space.') from None
