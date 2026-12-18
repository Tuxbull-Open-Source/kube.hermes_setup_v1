"""Private-network Desktop credential lifecycle; never persist or log token values."""
import base64
import json
import re
import secrets
import sys
from urllib.parse import urlsplit


def _validate_name(app, name):
    app.require(isinstance(name, str) and re.fullmatch(r'gateway-session-token-[0-9a-f]{24}', name),
                'Invalid session-token Secret revision.')


def verify(app, c, name):
    """Only a presence marker, metadata and identity may leave kubectl."""
    _validate_name(app, name)
    projection = ('go-template={{index .metadata.labels "' + app.OWNER + '"}}|{{.immutable}}|{{.type}}|'
                  '{{index .metadata.labels "velero.io/exclude-from-backup"}}|'
                  '{{if index .data "SESSION_TOKEN"}}yes{{end}}|{{.metadata.uid}}|{{.metadata.resourceVersion}}')
    result = app.kube(c, 'get', 'secret', name, '-o', projection).split('|')
    app.require(len(result) == 7 and result[:5] == [c['installation_id'], 'true', 'Opaque', 'true', 'yes']
                and all(v not in ('', '<no value>') for v in result[5:]),
                'Session-token Secret ownership, immutability or key verification failed.')
    return '|'.join(result[5:])


def provision(app, c, name):
    _validate_name(app, name)
    try:
        token = secrets.token_hex(32)
        secret = app.resource(c, 'Secret', name, type='Opaque', immutable=True, stringData={'SESSION_TOKEN': token})
        secret['metadata']['labels']['velero.io/exclude-from-backup'] = 'true'
        stamp = app.kube(c, 'create', '-f', '-', '-o', 'jsonpath={.metadata.uid}|{.metadata.resourceVersion}',
                         data=json.dumps(secret))
        app.require(verify(app, c, name) == stamp, 'Secret identity changed.')
        return token
    except (Exception, KeyboardInterrupt):
        raise app.InputError('Session-token creation or verification failed; inspect retained revisions. '
                             'Raw details suppressed.') from None


def require_terminal(app):
    app.require(sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty(),
                'Use a private terminal; session-token redirection is refused.')


def confirm_private(app, c, *, show=False):
    require_terminal(app)
    print('Target:', c.get('ssh_target') or 'local', '/', c['context'], '/', c['namespace'], '/', c['public_url'])
    print('Trusted LAN/VPN only; never expose this gateway to the Internet. This single string bypasses SSO/MFA '
          'and grants full access until rotated or disabled. Terminal recording can capture it.')
    try:
        prompt = 'display the active token on this terminal' if show else 'confirm private access and proceed'
        confirmed = input('Type yes to ' + prompt + ': ') == 'yes'
    except (KeyboardInterrupt, EOFError):
        confirmed = False
    app.require(confirmed, 'Session-token operation cancelled.')


def read_active(app, c, name, stamp):
    """Explicit show only. Bind the projected key to the verified immutable revision."""
    _validate_name(app, name)
    require_terminal(app)
    try:
        projection = 'jsonpath={.metadata.uid}|{.metadata.resourceVersion}|{.data.SESSION_TOKEN}'
        uid, revision, encoded = app.kube(c, 'get', 'secret', name, '-o', projection).split('|')
        if [uid, revision] == stamp:
            value = base64.b64decode(encoded, validate=True).decode('ascii')
            if re.fullmatch('[0-9a-f]{64}', value):
                return value
    except Exception:
        pass  # Never include kubectl, base64 or decoding errors in diagnostics.
    raise app.InputError('Active credential unavailable, invalid or changed; token withheld.')


def disclose(app, token):
    require_terminal(app)
    print('Active session token: ' + token, flush=True)


_GATEWAY = ('exec', '-i', 'deployment/gateway', '-c', 'gateway', '--', '/opt/hermes/.venv/bin/python', '-I', '-B')

# Use an anonymous pipe as a disposable file, not any mounted credentials.
_SUPPORT = """
import os
import sys
sys.path.insert(0, '/opt/hermes')
from plugins.dashboard_auth.session_token import SessionTokenProvider, _resolve_provisioned_token

reader, writer = os.pipe()
with os.fdopen(writer, 'w') as stream:
    stream.write('support-probe' * 4)
os.environ['HERMES_DASHBOARD_SESSION_TOKEN'] = 'file:/proc/self/fd/' + str(reader)
provider = SessionTokenProvider(token=_resolve_provisioned_token())
session = provider.verify_session(access_token='support-probe' * 4)
if session and session.provider == 'session-token' and not provider.verify_session(access_token='invalid'):
    print('supported')
"""


def check_support(app, c):
    try:
        result = app.kube(c, *_GATEWAY, '-', data=_SUPPORT)
    except app.InputError:
        result = ''
    app.require(result == 'supported', 'Cannot verify gateway file-based session-token provider support; '
                'check the running image and gateway exec permissions before enabling.')


# Static argv only. HTTPConnection neither follows redirects nor uses proxy variables.
_ACCESS = """
import http.client
import json
import sys


def check(value, expected):
    conn = http.client.HTTPConnection('127.0.0.1', 9120, timeout=5)
    try:
        conn.request('GET', '/api/auth/me', headers={'Host': sys.argv[1], 'Authorization': 'Bearer ' + value})
        response = conn.getresponse()
        if response.status != expected:
            return False
        if expected == 401:
            return True
        body = response.read(131073)
        if len(body) > 131072:
            return False
        identity = json.loads(body)
        return identity.get('provider') == 'session-token' and identity.get('user_id') == 'deployment-token'
    finally:
        conn.close()


token = sys.stdin.read().strip()
invalid = ('1' if token.startswith('0') else '0') + token[1:]
if check(invalid, 401) and check(token, 200):
    print('verified')
"""


def verify_access(app, c, token):
    try:
        result = app.kube(c, *_GATEWAY, '-c', _ACCESS, urlsplit(c['public_url']).netloc, data=token)
    except (Exception, KeyboardInterrupt):
        result = ''
    app.require(result == 'verified', 'Gateway session-token authentication verification failed; '
                'token withheld. Inspect rollout and provider configuration before rotating again.')
