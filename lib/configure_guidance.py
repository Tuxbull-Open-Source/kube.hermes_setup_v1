"""Advisory only: never use these observations to authorize installation or recovery."""
import re
import shlex
import subprocess
from pathlib import Path

import walkthrough

TARGET = ('context', 'namespace', 'ssh_target', 'ssh_identity')
STORAGE = ('storage_size', 'storage_class', 'ingress_class')


def observe(app, c, old):
    """One named namespace GET, then only an owned gateway's metadata and image."""
    if not re.fullmatch(walkthrough.CONTEXT, c.get('context', ''), re.ASCII) or not re.fullmatch(app.DNS, c.get('namespace', '')):
        return 'Select target', None
    if old and any(c.get(k) != old.get(k) for k in TARGET):
        return 'Target locked', None

    def get(kind, name, suffix):
        projection = 'jsonpath={.metadata.name}|{.metadata.labels.' + app.OWNER + '}|{' + suffix + '}'
        return walkthrough.read_projection(c, ['kubectl', '--context', c['context'], '--namespace', c['namespace'],
                                               '--request-timeout=5s', 'get', kind, name, '--ignore-not-found', '-o', projection])

    try:
        ns = get('namespace', c['namespace'], '.status.phase')
        if ns == '':  # Successful --ignore-not-found only; failures are not empty namespaces.
            return 'Namespace absent', None
        if not old or ns != c['namespace'] + '|' + old['installation_id'] + '|Active':
            return 'Check ownership/phase', None
        gateway = get('deployment', 'gateway', '.spec.template.spec.containers[0].image')
        if not gateway:
            return 'Gateway missing', None
        if gateway != 'gateway|' + old['installation_id'] + '|' + old.get('image', app.IMAGE):
            return 'Check gateway/image', None
        version = old.get('image', app.IMAGE).split('@')[0].rsplit(':', 1)[1]
        return 'Existing gateway', version
    except (OSError, ValueError, subprocess.SubprocessError):
        return 'Unknown', None


def category(key, state, saved):
    if key == 'session_token_auth' and not saved:
        return 'locked'
    if key == 'starter_role':
        return 'ready' if not saved or state == 'Namespace absent' else 'locked'
    if saved and key in TARGET:
        return 'locked'
    if state == 'Namespace absent':
        return 'review' if key == 'session_token_auth' else 'ready'
    if state != 'Existing gateway':
        return '?'
    if key in STORAGE:
        return 'locked'
    if key in ('skills_write_approval', 'session_token_auth'):
        return 'ready'
    return 'review'


def advice(c, old, target, config):
    state, version = target
    arg = ' --config ' + shlex.quote(str(config)) if str(config).isprintable() else ' --config YOUR_CONFIG_PATH'
    if Path(config) == Path(__file__).resolve().parents[1] / '.state/instance.json':
        arg = ''
    configure = './configure.sh' + arg
    maintenance = './maintenance.sh' + arg
    status = maintenance + ' status'
    if state == 'Namespace absent':
        steps = ['Fresh install creates new storage, not a restore. If you need old data, stop and check backups.']
        if c.get('session_token_auth'):
            steps += ['Install the base first. Review and save No for session tokens:',
                      'HERMES_SETUP_SESSION_TOKEN_AUTH=false ' + configure]
        steps += ['./install.sh' + arg, './doctor.sh' + arg]
        if c.get('session_token_auth'):
            steps += ['After verification, enable tokens separately in ' + configure +
                      ' and plan against the running version.']
        return '\n'.join(steps)
    if state == 'Offline':
        return 'No cluster check. Run ' + configure + ' interactively to check the target before applying.'
    if state != 'Existing gateway':
        return 'Do not install or upgrade yet. Check context, access, ownership and recovery needs: ' + status
    changes = {key for key in set(c) | set(old) if c.get(key) != old.get(key)}
    if changes.intersection(STORAGE):
        return 'Stop: storage/class changes require separate migration. Restore the prior saved values before updates.'
    if changes.intersection(('mode', 'username')):
        return 'Stop: login transitions need separate review. Check the pinned image restrictions in docs/CMD_INSTALL.md.'
    steps = [status]
    if not changes:
        steps.append('No local edits. If status shows no pending changes, verify with ./doctor.sh' + arg + ' and stop.')
    steps += ['For supported pending changes, verify backup coverage and review:',
              maintenance + ' plan --version ' + version,
              'Only if a plan was written and reviewed (gateway restart): ' + maintenance + ' upgrade PLAN',
              'Replace PLAN with its printed path. Then verify: ./doctor.sh' + arg]
    return '\n'.join(steps)
