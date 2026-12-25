"""Configuration-aware, bounded read-only diagnostics. Never used by install."""
import collections
import copy
import http.client
import json
import os
import ssl
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

# Every saved field has a selection, check, or explicitly limited interpretation.
FIELD_COVERAGE = {
    'context': 'explicit API target', 'namespace': 'namespace existence/ownership',
    'ssh_target': 'separate SSH transport probe', 'ssh_identity': 'metadata and transport only',
    'public_url': 'route and validated HTTPS', 'storage_class': 'PVC specification',
    'ingress_class': 'Ingress specification', 'storage_size': 'home PVC request',
    'trusted_proxies': 'managed policy equality, not observed source network',
    'ansible_bootstrap': 'conditional runtime addon probes', 'ssh_keygen': 'conditional key metadata',
    'skills_write_approval': 'deployed policy boolean; no mutation test',
    'session_token_auth': 'managed policy, Secret metadata and exact Webapp provider set',
    'starter_role': 'first-install selection only; no audit of operator-owned files',
    'mode': 'selected policy and public gate', 'username': 'deployed native username',
    'issuer': 'policy/discovery', 'client_id': 'policy/login initiation',
    'oidc_registration': 'acknowledgment only, manual acceptance',
    'installation_id': 'resource ownership', 'image': 'Deployment immutable image reference',
    'image_amd64_digest': 'saved platform metadata; no registry resolution or runtime platform attestation',
    'image_arm64_digest': 'saved platform metadata; no registry resolution or runtime platform attestation',
}


class Report:
    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self.counts = collections.Counter()
        self.incomplete = False

    def section(self, title):
        print('\n' + title, file=self.stream, flush=True)

    def emit(self, status, message):
        if status != 'INFO':
            self.counts[status] += 1
        colour = {'OK': '32', 'WARN': '33', 'FAIL': '31', 'SKIP': '36', 'INFO': '90'}[status]
        label = ('\033[' + colour + 'm' + status + '\033[0m'
                 if self.stream.isatty() and 'NO_COLOR' not in os.environ else status)
        print('  ' + label + ' ' + message, file=self.stream, flush=True)

    def info(self, message):
        self.emit('INFO', message)

    def skip(self, name, reason, required=False):
        self.incomplete |= required
        self.emit('SKIP', name + ': ' + reason)

    def check(self, name, probe, hint='review saved configuration and inspect the named resource'):
        try:
            value = probe()
            if value is False:
                raise ValueError('check failed')
        except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration,
                subprocess.SubprocessError, http.client.HTTPException):
            # Never render exception, subprocess output, redirect, or runtime file contents.
            self.emit('FAIL', name + ': not verified; ' + hint)
            return None
        if isinstance(value, dict) and value.get('status') == 'WARN':
            self.emit('WARN', name + ': preserved custom metadata; contents and effective behavior intentionally unverified')
        else:
            self.emit('OK', name)
        return True if value is None else value

    def finish(self):
        print('\nSummary: ' + ' '.join(f'{k}={self.counts[k]}' for k in ('OK', 'WARN', 'FAIL', 'SKIP')),
              file=self.stream, flush=True)
        failed = bool(self.counts['FAIL'] or self.incomplete)
        self.info('Required verification failed or incomplete.' if failed else
                  'Checks completed; review warnings, skips and manual acceptance limits above.')
        return int(failed)


def https_request(url):
    origin = urlsplit(url)
    if origin.scheme != 'https' or not origin.hostname or origin.username or origin.password or origin.fragment:
        raise ValueError('Unsafe HTTPS endpoint')
    conn = http.client.HTTPSConnection(origin.hostname, origin.port, timeout=8, context=ssl.create_default_context())
    try:
        conn.request('GET', (origin.path or '/') + ('?' + origin.query if origin.query else ''),
                     headers={'Accept': 'application/json'})
        response = conn.getresponse()
        body = response.read(131073)
        if len(body) > 131072:
            raise ValueError('Oversized response')
        return response.status, body, response.getheader('Location')
    finally:
        conn.close()


def https_checks(app, c, r):
    def status():
        code, body, _ = https_request(c['public_url'] + '/api/status')
        data = json.loads(body)
        return code == 200 and isinstance(data, dict) and data.get('auth_required') is True and app.providers_match(c, data.get('auth_providers'))
    r.check('Public HTTPS certificate, status and selected auth mode', status,
            'check DNS, certificate chain/hostname, route and /api/status; no insecure TLS fallback')
    r.check('Anonymous identity rejection (HTTP 401 is expected success)', lambda:
            https_request(c['public_url'] + '/api/auth/me')[0] == 401,
            'inspect /api/auth/me; a response other than 401 is not the expected protected gate')
    if c['mode'] != 'oidc':
        r.skip('OIDC discovery and initiation', 'native username/password selected')
        r.info('Complete native browser login manually; no password was read or submitted.')
        return
    def discovery():
        code, body, _ = https_request(c['issuer'].rstrip('/') + '/.well-known/openid-configuration')
        data = json.loads(body)
        app.require(code == 200 and data.get('issuer') == c['issuer'], 'Issuer mismatch')
        target = urlsplit(data['authorization_endpoint'])
        app.require(target.scheme == 'https' and target.hostname and not target.username and not target.password
                    and not target.fragment, 'Invalid provider endpoint')
        return data['authorization_endpoint']
    endpoint = r.check('OIDC issuer discovery and provider endpoint', discovery,
                       'verify issuer discovery availability and exact issuer URL')
    if endpoint:
        def initiation():
            code, _, location = https_request(c['public_url'] + '/auth/login?provider=self-hosted')
            app.check_oidc_redirect(c, code, location)
            actual, expected = urlsplit(location), urlsplit(endpoint)
            from urllib.parse import parse_qs
            return (actual.scheme, actual.netloc, actual.path) == (expected.scheme, expected.netloc, expected.path) and all(
                parse_qs(actual.query).get(k) == v for k, v in parse_qs(expected.query).items())
        r.check('OIDC login initiation: provider, client, callback, code flow and PKCE S256', initiation,
                'verify provider URL/client/callback configuration; redirect was not followed')
    else:
        r.skip('OIDC login initiation provider verification', 'discovery unavailable', required=True)
    r.info('OIDC registration acknowledgment: ' + ('recorded' if c.get('oidc_registration') else 'not recorded') +
           '; not proof of provider acceptance, browser login or MFA. Complete login/callback, logout and MFA manually.')
    r.skip('Inactive native password Secret', 'OIDC selected; no password required')


def runtime_probe(app, c, name):
    from ansible_bootstrap import PYTHON, UV, requirement_pins
    payload = {k: c[k] for k in ('public_url', 'mode', 'ansible_bootstrap', 'session_token_auth') if k in c}
    if name == 'packages':
        payload.update(pins=requirement_pins(), python_version=PYTHON, uv_version=UV)
    code = Path(__file__).with_name('doctor_runtime.py').read_text()
    result = json.loads(app.kube(c, 'exec', 'deployment/gateway', '-c', 'gateway', '--',
        '/opt/hermes/.venv/bin/python', '-I', '-S', '-B', '-c', code, name, json.dumps(payload)))
    app.require(isinstance(result, dict) and set(result) == {'status'} and result['status'] in ('OK', 'WARN'),
                'Runtime check failed')
    return result


def runtime_checks(app, c, r, available):
    checks = [('commands', 'Runtime UID command availability and Python separation')]
    if c.get('ansible_bootstrap') == 'enabled':
        checks += [('packages', 'Addon Python and pinned distribution metadata'),
                   ('ansible', 'Ansible executable version commands'),
                   ('workspace', 'Ansible workspace/config and README, AGENTS.md, tbo-ansible metadata'),
                   ('profiles', 'Shell profile and OS-home link metadata')]
    else:
        r.skip('Ansible packages, workspace, guidance and shell profiles', 'Ansible disabled (including absent legacy flag)')
    if c.get('ssh_keygen') == 'enabled':
        checks += [('ssh', 'Outgoing SSH identity and agent-home link metadata')]
    else:
        r.skip('Generated outgoing SSH identity', 'generation disabled; missing user-managed keys are not errors')
    for key, name in checks:
        if not available:
            r.skip(name, 'owned, ready, matching Deployment not verified', required=True)
            continue
        r.check(name, lambda key=key: runtime_probe(app, c, key),
                'inspect runtime UID 10000 access and the named feature; doctor does not repair it')
    r.skip('Effective agent PATH/aliases', 'safe verification unavailable without executing user startup scripts or creating a persistent terminal; container exec is not agent-terminal proof')
    if c.get('ansible_bootstrap') == 'enabled':
        r.info('Expected aliases: ll=\'ls -l\', vim=pyvim, cda="cd /opt/data/workspace/ansible". Metadata does not verify aliases; existing sessions can retain older settings.')
    r.info('Absolute command probes run as UID 10000 with a clean environment; they do not prove effective agent or login-shell command resolution.')


def ansible_policy(objects):
    return next((o['metadata']['name'] for o in objects if o['kind'] == 'ConfigMap'
                 and o['metadata']['name'].startswith('gateway-ansible-')), None)


def reviewed_objects(app, c, expected, pod):
    # Keep the saved revision and current templates untouched. Passing read_policy
    # limits compatibility to reviewed Ansible data, not legacy commands or SSH.
    def read_policy(name):
        app.require(app.lookup(c, 'ConfigMap', name, ['metadata.labels.' + app.OWNER, 'immutable']) ==
                    c['installation_id'] + '|true', 'Untrusted Ansible bootstrap.')
        return json.loads(app.lookup(c, 'ConfigMap', name, ['data']))

    reviewed = app.reviewed_feature_baseline(c, copy.deepcopy(expected), pod, read_policy=read_policy)
    mounted = [v['configMap']['name'] for v in pod['volumes'] if v['name'] == 'ansible-bootstrap']
    app.require(mounted == [ansible_policy(reviewed)], 'Unknown Ansible bootstrap revision.')
    return reviewed


def matches_deployment(app, pod, deploy):
    # Apply the same complete ConfigMap projection checks as backup, including
    # items, optional sources and subPath mounts, to the bounded Pod projection.
    from maintenance_backup import matches_managed_configuration
    actual = {'kind': 'Deployment', 'spec': {'template': {'spec': pod}}}
    wanted = {'kind': 'Deployment', 'spec': {'template': {'spec': deploy['spec']['template']['spec']}}}
    return matches_managed_configuration(app, actual, wanted)


def run(app, c, stream=None):
    from reconcile import selected_objects
    r = Report(stream)
    objects = app.render(c)
    r.section('Target')
    r.info(f'Local Python {sys.version.split()[0]} ({sys.executable!a})')
    r.info('Saved target: ' + c.get('ssh_target', 'local') + '; context=' + c['context'] + '; namespace=' + c['namespace'])
    transport = True
    if c.get('ssh_target'):
        def ssh():
            import stat
            st = Path(c['ssh_identity']).stat()
            app.require(stat.S_ISREG(st.st_mode) and not st.st_mode & 0o077, 'Unsafe identity metadata')
            # Reuse strict host verification and batch mode; no remote startup scripts explicitly sourced.
            cmd = app.kube_command(c, ['version'])
            result = subprocess.run(cmd[:-1] + ['true'], check=False, input='', text=True, capture_output=True, timeout=15)
            return result.returncode == 0
        transport = r.check('SSH transport and identity metadata', ssh, 'check ssh key permissions, host trust and batch-mode access to the configured host')
    else:
        r.skip('Installer SSH transport', 'local execution; no SSH identity required')
    api = r.check('API connectivity', lambda: bool(app.kube(c, 'get', '--raw=/version')),
                  'run kubectl --context ' + c['context'] + ' get --raw=/version on the selected execution host') if transport else None
    if not transport:
        r.skip('API connectivity', 'SSH transport failed', required=True)
    ns = r.check('Namespace existence and installation ownership', lambda:
        app.lookup(c, 'namespace', c['namespace'], ['metadata.name', 'metadata.labels.' + app.OWNER, 'status.phase']) ==
        c['namespace'] + '|' + c['installation_id'] + '|Active') if api else None
    if not api:
        r.skip('Namespace existence and installation ownership', 'API unavailable', required=True)

    r.section('Deployment and storage')
    selected = r.check('Managed configuration and saved revision', lambda: selected_objects(app, c, objects),
                       'review ./install.sh plan; do not overwrite unexplained drift') if ns else None
    if not ns:
        r.skip('Managed configuration and saved revision', 'owned active namespace not verified', required=True)
    expected = selected or objects
    policies_ok = bool(selected)
    current = ansible_policy(expected)
    pod = ready = mounts_ok = fingerprint = None
    if ns:
        fingerprint = r.check('Namespace saved-configuration fingerprint', lambda: app.namespace_state(c, expected))
        owned = r.check('Deployment/gateway ownership', lambda:
            app.lookup(c, 'Deployment', 'gateway', ['metadata.labels.' + app.OWNER]) == c['installation_id'])
        if owned:
            pod = r.check('Deployment/gateway projected specification', lambda: app.deployment_spec(c, expected))
        if pod and selected and current:
            reviewed = r.check('Ansible bootstrap revision', lambda: reviewed_objects(app, c, expected, pod))
            policies_ok = bool(reviewed)
            expected = reviewed or expected
        for policy in (o for o in expected if o['kind'] == 'ConfigMap'):
            name = policy['metadata']['name']
            def policy_matches(policy=policy, name=name):
                return (app.lookup(c, 'ConfigMap', name, ['metadata.labels.' + app.OWNER, 'immutable']) ==
                        c['installation_id'] + '|true' and
                        (not name.startswith('gateway-ansible-') or not app.lookup(c, 'ConfigMap', name, ['binaryData'])) and
                        json.loads(app.lookup(c, 'ConfigMap', name, ['data'])) == policy['data'])
            policy_ok = r.check('ConfigMap/' + name + ' managed data and ownership', policy_matches)
            policies_ok = policies_ok and bool(policy_ok)
    deploy = next(o for o in expected if o['kind'] == 'Deployment')
    if ns:
        if owned:
            def rollout():
                values = app.lookup(c, 'deployment', 'gateway', ['metadata.generation', 'status.observedGeneration',
                    'spec.replicas', 'status.replicas', 'status.updatedReplicas', 'status.readyReplicas']).split('|')
                return len(values) == 6 and int(values[1]) >= int(values[0]) and values[2:] == ['1'] * 4
            ready = r.check('Deployment/gateway current rollout readiness', rollout,
                            'inspect kubectl rollout status deployment/gateway --timeout=10s on the saved target')
            if pod:
                r.check('Saved image digest (gateway and init)', lambda: all(
                    entry.get('image') == c.get('image', app.IMAGE)
                    for group in ('containers', 'initContainers') for entry in pod[group]))
                mounts_ok = r.check('Deployment managed fields and expected mounts', lambda:
                                    matches_deployment(app, pod, deploy))
                active = ansible_policy(expected)
                if fingerprint and policies_ok and mounts_ok and active and active != current:
                    r.emit('WARN', 'Ansible bootstrap uses a verified previous revision.')
                    r.info('Active: ' + active)
                    r.info('Available: ' + current)
                    r.info('No immediate action required.')
        else:
            r.skip('Deployment runtime and specification', 'ownership not verified', required=True)
        for claim in (o for o in objects if o['kind'] == 'PersistentVolumeClaim'):
            name = claim['metadata']['name']
            r.check('PVC/' + name + ' Bound, class and requested capacity', lambda claim=claim, name=name:
                app.lookup(c, 'PersistentVolumeClaim', name, ['metadata.labels.' + app.OWNER, 'status.phase',
                    'spec.storageClassName', 'spec.resources.requests.storage', 'spec.accessModes[*]']) ==
                '|'.join([c['installation_id'], 'Bound', c['storage_class'],
                          claim['spec']['resources']['requests']['storage'], 'ReadWriteOnce']))
    else:
        r.skip('Deployment and configured PVC checks', 'owned active namespace not verified', required=True)
    r.info('PVC binding/class/request and mounts are specifications, not filesystem writability, free space or backup proof.')
    r.info('Home PVC: /opt/data/workspace is an ordinary directory on /opt/data.')
    r.info('Saved platform digests are resolution metadata; no registry query or running-platform attestation is performed.')

    r.section('Routing and authentication')
    if ns:
        for kind in ('Service', 'Ingress'):
            obj = next(o for o in objects if o['kind'] == kind)
            def route(obj=obj, kind=kind):
                actual = json.loads(app.lookup(c, kind, 'gateway', ['spec']))
                return (app.lookup(c, kind, 'gateway', ['metadata.labels.' + app.OWNER]) == c['installation_id']
                        and app.contains(actual, obj['spec'])
                        and (kind != 'Service' or not actual.get('externalIPs') and not actual.get('publishNotReadyAddresses')))
            r.check(kind + '/gateway backend, host and class', route)
    else:
        r.skip('Service and Ingress', 'owned namespace not verified', required=True)
    if selected and policies_ok:
        settings = json.loads(next(o for o in selected if o['kind'] == 'ConfigMap')['data']['config.yaml'])
        r.check('Trusted-proxy managed setting', lambda: settings['dashboard']['trusted_proxies'] ==
                [p.strip() for p in c.get('trusted_proxies', '127.0.0.1/32').split(',')])
        r.check('Selected authentication policy: ' + c['mode'], lambda: (
            app.contains(settings['dashboard'].get('oauth', {}).get('self_hosted'), {'issuer': c['issuer'], 'client_id': c['client_id']})
            if c['mode'] == 'oidc' else not settings['dashboard'].get('oauth')))
        if c.get('session_token_auth'):
            import session_token
            r.check('Session token Secret', lambda: session_token.verify(app, c, app.token_reference(expected)))
        if c['mode'] == 'username-password':
            refs = {e['valueFrom']['secretKeyRef']['name'] for e in deploy['spec']['template']['spec']['containers'][0]['env'] if 'valueFrom' in e}
            for name in sorted(refs):
                r.check('Native Secret/' + name + ' reference metadata (no values)', lambda name=name:
                    app.lookup(c, 'secret', name, ['metadata.labels.' + app.OWNER, 'immutable', 'type']) ==
                    c['installation_id'] + '|true|Opaque')
    else:
        settings = None
        r.skip('Authentication and proxy managed policy', 'active revision not verified', required=True)
    r.info('Proxy-setting equality does not prove the actual ingress peer network; verify the observed source separately.')
    available = bool(ns and fingerprint and ready and policies_ok and mounts_ok)
    if available:
        r.check('Internal application health and anonymous gate', lambda: runtime_probe(app, c, 'health'),
                'inspect gateway readiness and loopback /api/status as UID 10000')
    else:
        r.skip('Internal application health and anonymous gate', 'owned, ready, matching Deployment not verified', required=True)
    # Public checks are independent of Kubernetes/API permissions.
    https_checks(app, c, r)

    r.section('Optional tooling')
    runtime_checks(app, c, r, available)

    r.section('Policy and summary')
    if settings:
        if 'skills' in settings:
            r.check('Skill-write approval equals saved ' + str(c.get('skills_write_approval', True)).lower(), lambda:
                settings['skills']['write_approval'] is c.get('skills_write_approval', True))
        else:
            r.skip('Skill-write approval', 'legacy policy lacks explicit boolean; effective upstream default not safely verified', required=True)
    else:
        r.skip('Skill-write approval', 'active managed policy unavailable', required=True)
    r.info('Approval is a native skill_manage gate, not filesystem access control; no skill writes were attempted.')
    r.info('Model-provider onboarding is Webapp-managed and not checked. No credentials read or paid inference requested.')
    return r.finish()
