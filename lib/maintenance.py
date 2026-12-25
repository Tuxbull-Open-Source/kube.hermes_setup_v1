"""Explicit, scoped maintenance; installer behavior is unchanged."""
import argparse
import fcntl
import importlib
import importlib.util
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import installer as app

ROOT = Path(__file__).resolve().parents[1]


def option_overview(subparsers, prefix=''):
    """Derive the overview from registered arguments so extensions stay visible."""
    lines = []
    for name, child in subparsers.choices.items():
        command = (prefix + ' ' + name).strip()
        start = len(lines)
        if command == 'plan':
            lines.append('  plan\n      Default: installer-tested baseline; downgrades are refused.')
        elif command in ('release switch', 'skill manage'):
            lines.append('  ' + command + '\n      ' + child.description)
        for action in child._actions:
            if isinstance(action, argparse._SubParsersAction):
                lines.extend(option_overview(action, command))
            elif action.dest not in ('help', 'config') and action.help != argparse.SUPPRESS:
                argument = action.metavar or action.dest.upper()
                if action.option_strings:
                    argument = action.option_strings[0] + ((' ' + argument) if action.nargs != 0 else '')
                lines.append('  ' + command + ' ' + argument + '\n      ' + (action.help or 'Required argument.'))
        if prefix and len(lines) == start:
            description = next((entry.help for entry in subparsers._choices_actions if entry.dest == name), 'No additional arguments.')
            lines.append('  ' + command + '\n      ' + description)
        if start and len(lines) > start:
            lines.insert(start, '')
    return lines


def parser():
    p = argparse.ArgumentParser(prog='maintenance.sh', description='Read-only inspection, confirmed mutations, credential disclosure and destructive recovery.')
    p.add_argument('--config', default=str(ROOT / '.state/instance.json'), help='protected saved installation configuration')
    sub = p.add_subparsers(dest='command', required=True)
    release = sub.add_parser('release', help='Check installer releases or switch the installer source checkout.')
    release.add_argument('--config', default=argparse.SUPPRESS, help='protected saved installation configuration')
    release_sub = release.add_subparsers(dest='release_command', required=True)
    release_descriptions = {
        'check': 'Read-only installer GitHub releases and alignment hints; no configuration needed.',
        'switch': 'Choose a published installer tag; switch only a clean source checkout, never the running application.',
    }

    def release_action(parent, name, action, **kwargs):
        q = parent.add_parser(name, description=release_descriptions[action], **kwargs)
        q.set_defaults(release_command=action)
        q.add_argument('--config', default=argparse.SUPPRESS, help='protected saved installation configuration')
        if action == 'switch':
            q.add_argument('--release', metavar='TAG', help='Switch directly to this exact published stable or RC tag')

    for action, description in release_descriptions.items():
        release_action(release_sub, action, action, help=description)
    release.formatter_class = argparse.RawDescriptionHelpFormatter
    release.epilog = 'Subcommand arguments and options:\n' + '\n'.join(option_overview(release_sub, 'release'))
    descriptions = {
        'status': 'Read-only compact observed status and pending managed settings; use doctor.sh for diagnostics.',
        'restart': 'Mutating: confirmed gateway-only restart; interrupts sessions/tasks, preserves settings and data.',
        'plan': 'Plan against the installer-tested baseline by default (not latest). Read-only cluster inspection; writes a protected local plan.',
        'upgrade': 'Mutating: execute a verified plan after confirmation. Requires a verified full backup; data migrations are not reversible by image rollback.'}
    for name, description in descriptions.items():
        q = sub.add_parser(name, help=description, description=description, epilog='Example: ./maintenance.sh ' + name + (' PLAN' if name == 'upgrade' else ''))
        q.add_argument('--config', default=argparse.SUPPRESS, help='protected saved installation configuration')
        if name == 'plan':
            group = q.add_mutually_exclusive_group()
            group.add_argument('--latest-stable', action='store_true', help='latest stable official 1.x; not the tested baseline')
            group.add_argument('--version', help='exact stable official 1.x version, e.g. v1.0.3')
            q.add_argument('--output', help='new protected plan path (default: alongside saved configuration)')
        if name == 'upgrade':
            q.add_argument('plan', metavar='PLAN', help='execute this saved upgrade plan after validation and confirmation')
    token = sub.add_parser('session-token', help='Show, rotate or disable private LAN/VPN access (never public Internet).')
    token.add_argument('token_action', choices=('show', 'rotate', 'disable'),
                       help='show: confirmed private terminal, read-only. rotate/disable: restart the gateway.')
    skill = sub.add_parser('skill', help='Select initial skills or plan and apply live changes.')
    commands = skill.add_subparsers(dest='skill_command', required=True)
    commands.add_parser('apply', help='Confirm the saved live plan.').add_argument('--config', default=argparse.SUPPRESS)
    manage_help = 'Select initial skills or plan live changes without applying them.'
    manage = commands.add_parser('manage', help=manage_help, description=manage_help)
    manage.add_argument('--config', default=argparse.SUPPRESS, help='protected instance configuration')
    manage.add_argument('--initial', action='store_true', help='Offline first-install selection only.')
    import persona_cli
    persona_cli.configure_parser(sub)
    extensions = {}
    for name in ('maintenance_backup', 'maintenance_credentials'):
        if importlib.util.find_spec(name) is not None:
            module = importlib.import_module(name)
            before = set(sub.choices)
            module.configure_parser(sub)
            extensions.update({key: module for key in set(sub.choices) - before})
    p.formatter_class = argparse.RawDescriptionHelpFormatter
    p.epilog = ('Subcommand arguments and options:\n'
                + '\n'.join(option_overview(sub))
                + '\n\nChoose either --latest-stable or --version, not both.\n'
                'Password input modes are mutually exclusive; default is --prompt.\n'
                'Backup creation requires either --online or --offline.\n'
                'Use COMMAND --help for complete syntax; --config PATH selects saved settings.')
    # Keep existing scripts working without advertising the old names in help.
    sub.metavar = '{' + ','.join(sub.choices) + '}'
    for action in release_descriptions:
        release_action(sub, action + '-release', action)
    return p, extensions

def main(argv=None):
    os.umask(0o077)
    p, extensions = parser()
    args = p.parse_args(argv)
    release_command = getattr(args, 'release_command', None)
    if release_command == 'check':
        from maintenance_release import check_release
        return check_release(app, ROOT)
    if release_command == 'switch':
        from maintenance_release import switch_release
        return switch_release(app, ROOT, args.release)
    path = Path(args.config)
    if args.command == 'persona':
        from persona_cli import run_persona
        return run_persona(app, ROOT, path, args)
    app.require(not any(x.is_symlink() for x in (path, *path.parents)) and path.is_file()
                and path.stat().st_mode & 0o7777 == 0o600, 'Use a regular protected mode-600 configuration, without symlinks.')
    c = app.validate(app.load(path))
    if args.command == 'skill':
        if args.skill_command == 'apply':
            from skill_apply import apply
            return apply(app, ROOT, path, c)
        if not args.initial:
            from configure_guidance import observe
            state, _ = observe(app, c, c)
            if state == 'Existing gateway':
                from skill_apply import manage_live
                return manage_live(app, ROOT, path, c)
            app.require(state == 'Namespace absent',
                        'Target unavailable or ambiguous. Check status. Use --initial for offline selection only.')
        from skill_selection import manage
        return manage(app, ROOT, path, c)
    showing = args.command == 'session-token' and args.token_action == 'show'
    if showing:
        app.require(path.stat().st_uid == os.getuid() and path.parent.stat().st_mode & 0o7777 == 0o700,
                    'Use your own configuration in a private mode-700 directory.')
        import session_token
        session_token.require_terminal(app)
    app.require_single_layout(c)
    from maintenance_core import run
    # Inspection/disclosure must not create even a local lock file.
    read_only = (showing or args.command in ('status', 'show-passwords') or
                 args.command == 'backup' and args.backup_command == 'list')
    if read_only:
        if args.command in extensions:
            return extensions[args.command].run(app, c, args)
        return run(app, c, args)
    # Same lock as install; API UID/resourceVersion checks protect other checkouts.
    fd = os.open(path.parent / 'install.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise app.InputError('Another install/maintenance command holds this configuration lock.') from None
        app.require(not any(x.is_symlink() for x in (path, *path.parents))
                    and path.stat().st_mode & 0o7777 == 0o600
                    and app.validate(app.load(path)) == c,
                    'Saved configuration changed while acquiring the operation lock; rerun.')
        if args.command in ('restart', 'upgrade', 'rotate-passwords', 'session-token'):
            from maintenance_backup import require_no_restore_lock
            require_no_restore_lock(app, c)
        if args.command in extensions:
            return extensions[args.command].run(app, c, args)
        return run(app, c, args)

if __name__ == '__main__':
    try:
        sys.exit(main() or 0)
    except KeyboardInterrupt:
        sys.exit('Interrupted: inspect gateway and operation state before retrying; no data cleanup attempted.')
    except app.InputError as exc:
        sys.exit('Error: ' + str(exc))
    except (OSError, ValueError, EOFError, app.subprocess.TimeoutExpired, app.http.client.HTTPException):
        sys.exit('Error: operation could not be verified; inspect target, permissions, connectivity and saved plan. Raw output suppressed; no automatic recovery.')
