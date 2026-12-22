"""Native credential maintenance. Secrets never enter argv, files or diagnostics."""


import base64
import copy
import getpass
import hashlib
import http.client
import json
import os
import secrets
import sys
import warnings
from urllib.parse import urlsplit

import reconcile


def restore_preflight(current, saved):
    # Never submit the new password to an origin selected only by an archive.
    if current['public_url'] != saved['public_url']:
        raise ValueError('Native recovery requires the same reviewed public URL.')
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        raise ValueError('Native restore requires a private terminal without redirection.')


def verify_recovery_secret(app, c, stamp):
    projection = ('go-template={{index .metadata.labels "' + app.OWNER + '"}}|{{.immutable}}|{{.type}}|'
                  '{{if and (index .data "PASSWORD_HASH") (index .data "SECRET")}}yes{{end}}|'
                  '{{.metadata.uid}}|{{.metadata.resourceVersion}}')
    live = app.kube(c, 'get', 'secret', 'gateway-basic', '-o', projection)
    if (len(stamp.split('|')) != 2 or not all(stamp.split('|')) or
            live != c['installation_id'] + '|true|Opaque|yes|' + stamp):
        raise ValueError('New native credential identity or key verification failed.')


def create_recovery_secret(app, c):
    try:
        password = secrets.token_urlsafe(32)
        secret = app.native_secret(c, password)
        stamp = app.kube(c, 'create', '-f', '-', '-o', 'jsonpath={.metadata.uid}|{.metadata.resourceVersion}',
                         data=json.dumps(secret))
        verify_recovery_secret(app, c, stamp)
        return password, stamp
    except (Exception, KeyboardInterrupt):
        raise ValueError('Native credential creation or verification failed; details suppressed.') from None


def run(app, c, args):
    if c['mode'] == 'oidc':
        app.require(args.command == 'show-passwords', 'Manage OIDC passwords at the identity provider; no native rotation.')
        print('Saved OIDC registration guidance (not provider verification):')
        print('Issuer: ' + c['issuer'])
        print('Client ID: ' + c['client_id'])
        print('Callback: ' + c['public_url'] + '/auth/callback')
        print('Public client / no secret; Authorization Code grant; response type code; required S256 PKCE.')
        print('Scopes: openid profile email')
        print('Access and MFA are provider-managed. No provider registration is created or modified.')
        return 0
    app.require(sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty(),
                'Use a private terminal for input, output and prompts; redirection is refused.')
    print('Target: ' + c.get('ssh_target', 'local') + ' / ' + c['context'] + ' / ' + c['namespace'])
    print('Warning: terminal recording can capture credentials. Rotation interrupts tasks; '
          'existing session invalidation is not guaranteed. Signing/encryption keys are retained.')
    try:
        confirmed = input('Type yes to continue: ') == 'yes'
    except (EOFError, KeyboardInterrupt):
        confirmed = False
    app.require(confirmed, 'Cancelled; no credential reads or changes made.')
    env_password = os.environ.pop('HERMES_SETUP_NEW_PASSWORD', '')
    objects = reconcile.selected_objects(app, c, app.render(c))
    app.verify_release(c, objects)
    if args.command == 'show-passwords':
        print('Username: ' + c['username'])
        print('This installer stores only a non-recoverable hash, never a plaintext password. '
              'Use rotate-passwords to set a new password. No Secret contents were read.')
        return 0
    if args.generate:
        password = secrets.token_urlsafe(32)
    elif args.from_env:
        password = env_password
    else:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                password = getpass.getpass('New Webapp password: ')
                app.require(password == getpass.getpass('Repeat password: '), 'Passwords did not match; no changes made.')
        except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
            raise app.InputError('Cancelled or private password input unavailable; no changes made.') from None
    app.require(12 <= len(password.encode()) <= 1024 and all(ch.isprintable() for ch in password),
                'Use 12–1024 bytes of printable password text; HERMES_SETUP_NEW_PASSWORD must be set for --from-env.')
    try:
        rotate(app, c, objects, password)
    # This boundary must also redact unforeseen failures carrying passwords,
    # response bodies or tokens; narrowing it would expose raw tracebacks.
    except (Exception, KeyboardInterrupt):  # noqa: BLE001
        old_policy = next(o['metadata']['name'] for o in objects if o['kind'] == 'ConfigMap')
        raise app.InputError('Password rotation failed/interrupted; operator recovery required. '
            'Gateway may have switched to the new revision. Old Secret(s) and policy ' + old_policy +
            ' are retained; nothing was deleted. Inspect gateway rollout and mounted policy, then retry rotation '
            'or restore the previous policy AND password references together using guarded patches. '
            'No automatic rollback was attempted; do not overwrite concurrent changes. '
            'Generated passwords are not disclosed on failure. Raw failure details suppressed.') from None
    if args.generate:
        app.require(sys.stdout.isatty(), 'Terminal output lost; password not displayed. Rotate again to recover access.')
        print('New password: ' + password)
    print('Password rotation verified; signing keys retained. Existing session invalidation is unverified; '
          'do not assume existing sessions are revoked.')
    return 0


def rotate(app, c, objects, password):
    """Create immutable revisions; patch only credential environment/policy reference."""
    app.require(c.get('image', app.IMAGE) == app.IMAGE,
                'Credential rotation is supported only for the tested v1.0.2 image digest.')
    pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
    protected = {('namespace', c['namespace']), ('deployment', 'gateway')}
    protected.update(('secret', e['valueFrom']['secretKeyRef']['name'])
                     for e in pod['containers'][0]['env'] if 'valueFrom' in e)
    protected.update(('configmap', v['configMap']['name']) for v in pod['volumes'] if 'configMap' in v)
    token = app.token_reference(objects)
    if token:
        protected.add(('secret', token))
    before = {target: reconcile.stamp(app, c, *target) for target in sorted(protected)}
    name = 'gateway-password-' + secrets.token_hex(12)
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    encoded = '$'.join(['scrypt', '16384', '8', '1', base64.b64encode(salt).decode(), base64.b64encode(digest).decode()])
    secret = app.resource(c, 'Secret', name, type='Opaque', immutable=True, stringData={'PASSWORD_HASH': encoded})
    desired = app.revision_objects(c, name, session_token_secret=token)
    new_pod = next(o for o in desired if o['kind'] == 'Deployment')['spec']['template']['spec']
    policy = next(o for o in desired if o['kind'] == 'ConfigMap')
    proposed = copy.deepcopy(pod)
    proposed['containers'][0]['env'] = new_pod['containers'][0]['env']
    next(v for v in proposed['volumes'] if v['name'] == 'policy')['configMap']['name'] = policy['metadata']['name']
    app.require(proposed == new_pod, 'Rotation would require unrelated template changes; reconcile installation first.')
    for target, stamp in before.items():
        app.require(reconcile.stamp(app, c, *target) == stamp, 'Resource changed during review; no changes made.')
    app.verify_release(c, objects)
    new_secret_stamp = app.kube(c, 'create', '-f', '-', '-o', 'jsonpath={.metadata.uid}|{.metadata.resourceVersion}',
                                data=json.dumps(secret)).split('|')
    app.require(app.lookup(c, 'secret', name, ['metadata.labels.' + app.OWNER, 'immutable', 'type']) ==
                c['installation_id'] + '|true|Opaque', 'Created password Secret metadata verification failed.')
    app.require(reconcile.stamp(app, c, 'secret', name) == new_secret_stamp, 'Created password Secret identity changed.')
    new_policy_stamp = app.kube(c, 'create', '-f', '-', '-o', 'jsonpath={.metadata.uid}|{.metadata.resourceVersion}',
                                data=json.dumps(policy)).split('|')
    app.require(app.lookup(c, 'configmap', policy['metadata']['name'], ['metadata.labels.' + app.OWNER, 'immutable']) ==
                c['installation_id'] + '|true' and
                json.loads(app.lookup(c, 'configmap', policy['metadata']['name'], ['data'])) == policy['data'],
                'Created policy verification failed.')
    app.require(reconcile.stamp(app, c, 'configmap', policy['metadata']['name']) == new_policy_stamp,
                'Created policy identity changed.')
    # Recheck both newly created identities as well as the old baseline. A
    # Secret can be deleted/recreated while the policy is being created.
    switch_stamps = dict(before)
    switch_stamps['secret', name] = new_secret_stamp
    switch_stamps['configmap', policy['metadata']['name']] = new_policy_stamp
    for target, stamp in switch_stamps.items():
        app.require(reconcile.stamp(app, c, *target) == stamp, 'Resource changed before Deployment mutation.')
    index = next(i for i, v in enumerate(pod['volumes']) if v['name'] == 'policy')
    operations = [
        {'op': 'replace', 'path': '/spec/template/spec/containers/0/env', 'value': new_pod['containers'][0]['env']},
        {'op': 'replace', 'path': '/spec/template/spec/volumes/' + str(index) + '/configMap/name',
         'value': policy['metadata']['name']},
    ]
    after = reconcile.patch_object(app, c, 'deployment', 'gateway', before['deployment', 'gateway'], operations)
    app.kube(c, 'rollout', 'status', 'deployment/gateway', '--timeout=300s')
    app.require(reconcile.stamp(app, c, 'deployment', 'gateway')[0] == after[0], 'Deployment identity changed.')
    app.verify_release(c, desired)
    for target, stamp in before.items():
        if target != ('deployment', 'gateway'):
            app.require(reconcile.stamp(app, c, *target) == stamp, 'Protected resource changed; recovery required.')
    app.require(reconcile.stamp(app, c, 'secret', name) == new_secret_stamp, 'Password Secret changed; recovery required.')
    verify_authentication(app, c, password)
    app.verify_release(c, desired)
    app.require(reconcile.stamp(app, c, 'deployment', 'gateway')[0] == after[0], 'Deployment identity changed during authentication.')
    final_protected = {target: stamp for target, stamp in before.items() if target != ('deployment', 'gateway')}
    final_protected['secret', name] = new_secret_stamp
    final_protected['configmap', policy['metadata']['name']] = new_policy_stamp
    for target, stamp in final_protected.items():
        app.require(reconcile.stamp(app, c, *target) == stamp, 'Protected resource changed during authentication; recovery required.')


def verify_authentication(app, c, password):
    """Use certificate-validated public HTTPS; no redirects, response bodies or tokens printed."""
    origin = urlsplit(c['public_url'])
    conn = http.client.HTTPSConnection(origin.netloc, timeout=15)
    try:
        conn.request('GET', '/api/auth/me')
        response = conn.getresponse()
        app.require(len(response.read(131073)) <= 131072, 'Authentication response exceeded the size limit.')
        app.require(response.status == 401, 'Anonymous authentication gate verification failed.')
        conn.request('POST', '/auth/password-login',
                     body=json.dumps({'provider': 'basic', 'username': c['username'], 'password': password}),
                     headers={'Content-Type': 'application/json'})
        response = conn.getresponse()
        app.require(len(response.read(131073)) <= 131072, 'Authentication response exceeded the size limit.')
        app.require(response.status == 200, 'New password authentication failed; no redirects followed.')
        cookie = '; '.join(value.split(';', 1)[0] for key, value in response.getheaders() if key.lower() == 'set-cookie')
        app.require(bool(cookie), 'Login returned no session cookie.')
        conn.request('GET', '/api/auth/me', headers={'Cookie': cookie})
        response = conn.getresponse()
        app.require(len(response.read(131073)) <= 131072, 'Authentication response exceeded the size limit.')
        app.require(response.status == 200, 'Authenticated session verification failed.')
    except (OSError, ValueError, http.client.HTTPException):
        raise app.InputError('HTTPS authentication verification failed; response details suppressed.') from None
    finally:
        conn.close()


def configure_parser(subparsers):
    subparsers.add_parser('show-passwords', help='credential disclosure (native); registration guidance (OIDC)',
        description='Native: private terminal and confirmation required; hash-only passwords cannot be recovered. '
                    'OIDC: non-secret registration guidance. Example: maintenance.sh show-passwords')
    p = subparsers.add_parser('rotate-passwords', help='mutating: rotate native login password only',
        description='Native only. Interactive target confirmation required. Default: hidden double prompt. '
                    'Retains signing keys, old immutable Secrets and policies for recovery; interrupts tasks. '
                    'Existing session invalidation is not guaranteed. Example: maintenance.sh rotate-passwords --prompt')
    modes = p.add_mutually_exclusive_group()
    modes.add_argument('--prompt', action='store_true', help='hidden double entry (default)')
    modes.add_argument('--generate', action='store_true', help='generate; reveal once after verified success to a private terminal')
    modes.add_argument('--from-env', action='store_true', help='read HERMES_SETUP_NEW_PASSWORD; never print its value')
