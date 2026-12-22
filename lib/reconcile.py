"""Narrow authentication/exposure reconciliation. No Secret values or home reads."""
import hashlib
import http.client
import json
import re
import secrets
from urllib.parse import urlsplit

ALIGNMENT_NOTICE = 'Profile and skill alignment is outside installer scope; initiate it from an agent session.'

FIELDS = {'mode', 'username', 'issuer', 'client_id', 'public_url', 'trusted_proxies', 'oidc_registration', 'skills_write_approval'}


def stamp(app, c, kind, name):
    value = app.lookup(c, kind, name, ['metadata.uid', 'metadata.resourceVersion']).split('|')
    app.require(len(value) == 2 and all(value), 'Missing resource concurrency metadata.')
    return value


def patch_object(app, c, kind, name, before, operations):
    patch = [{'op': 'test', 'path': '/metadata/uid', 'value': before[0]},
             {'op': 'test', 'path': '/metadata/resourceVersion', 'value': before[1]}, *operations]
    # Return mutation response metadata, not a later GET that could capture another writer.
    raw = app.kube(c, 'patch', kind, name, '--type=json', '-p', json.dumps(patch),
                   '-o', 'jsonpath={.metadata.uid}|{.metadata.resourceVersion}')
    result = raw.split('|')
    app.require(len(result) == 2 and all(result), 'Patch result missing concurrency metadata; operator recovery required.')
    return result


def discovery(app, c):
    expected = c['issuer'] + '|' + c['client_id'] + '|' + c['public_url'] + '/auth/callback'
    app.require(c.get('oidc_registration') == expected,
                'Register the public S256 client at the IdP, then acknowledge issuer|client_id|PUBLIC_URL/auth/callback in oidc_registration. No client is assumed registered.')
    u = urlsplit(c['issuer'])
    conn = http.client.HTTPSConnection(u.netloc, timeout=15)
    try:
        conn.request('GET', u.path.rstrip('/') + '/.well-known/openid-configuration', headers={'Accept': 'application/json'})
        r = conn.getresponse()
        raw = r.read(131073)
        app.require(r.status == 200 and len(raw) <= 131072, 'OIDC discovery failed (no redirects followed).')
        d = json.loads(raw)
        app.require(isinstance(d, dict), 'OIDC discovery must be a JSON object.')
        app.require(d.get('issuer') == c['issuer'], 'OIDC discovery issuer mismatch.')
        for field in ('authorization_endpoint', 'token_endpoint', 'jwks_uri'):
            endpoint = urlsplit(d.get(field, ''))
            app.require(endpoint.scheme == 'https' and endpoint.hostname and not endpoint.username
                        and not endpoint.password and not endpoint.fragment, 'Invalid OIDC discovery endpoint.')
        for key, values in {'response_types_supported': {'code'}, 'code_challenge_methods_supported': {'S256'},
                            'token_endpoint_auth_methods_supported': {'none'},
                            'scopes_supported': {'openid', 'profile', 'email'}}.items():
            app.require(values <= set(d.get(key, [])), 'OIDC provider lacks required public S256 capability: ' + key)
    except (OSError, ValueError, http.client.HTTPException) as e:
        if isinstance(e, app.InputError):
            raise
        raise app.InputError('OIDC discovery unavailable or malformed; no changes made.') from None
    finally:
        conn.close()


def feature_objects(app, c, password, policy):
    """Change addon render inputs without revising the mounted auth policy."""
    legacy = 'skills' not in json.loads(policy['data']['config.yaml'])
    token = None
    if c.get('session_token_auth'):
        token = json.loads(policy['data']['release.json']).get('session_token_secret')
    objects = app.revision_objects(c, password, legacy_skills_policy=legacy, session_token_secret=token)
    objects[1] = policy
    pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
    next(v for v in pod['volumes'] if v['name'] == 'policy')['configMap']['name'] = policy['metadata']['name']
    return objects


def active_features(config, volumes):
    """Derive running options from mounts, not pending settings; verify the full pod separately."""
    active = dict(config)
    for field, volume in (('ansible_bootstrap', 'ansible-bootstrap'), ('ssh_keygen', 'ssh-bootstrap')):
        enabled = volume in volumes
        if enabled or field in active:
            active[field] = 'enabled' if enabled else 'disabled'
    return active


def verified_revision(app, name, data, release, legacy_skills):
    """Rebuild the original auth policy before considering mounted features."""
    app.require(name == 'gateway-policy-' + hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16],
                'Authentication policy digest drift.')
    old = app.validate(release['config'])
    password = release['password_secret']
    app.require(password == 'gateway-basic' or re.fullmatch('gateway-password-[a-f0-9]{24}', password),
                'Unrecognized password Secret reference.')
    objects = app.revision_objects(old, password, legacy_skills_policy=legacy_skills,
                                   session_token_secret=release.get('session_token_secret'))
    policy = objects[1]
    app.require(policy['metadata']['name'] == name and policy['data'] == data,
                'Unrecognized policy contents; refusing migration.')
    return old, password, objects


def baseline(app, c, name):
    app.require(name == 'gateway-policy' or re.fullmatch('gateway-policy-[a-f0-9]{16}', name),
                'Unrecognized mounted authentication policy.')
    app.require(app.lookup(c, 'configmap', name, ['metadata.labels.' + app.OWNER, 'immutable']) ==
                c['installation_id'] + '|true', 'Policy ownership/immutability mismatch.')
    data = json.loads(app.lookup(c, 'configmap', name, ['data']))
    settings = json.loads(data['config.yaml'])
    legacy_skills = 'skills' not in settings
    if name != 'gateway-policy':
        old, password, objects = verified_revision(app, name, data, json.loads(data['release.json']), legacy_skills)
    else:
        old = {k: v for k, v in c.items() if k not in FIELDS}
        old.pop('session_token_auth', None)  # Original gateway-policy never had this credential.
        if not legacy_skills:
            old['skills_write_approval'] = settings['skills']['write_approval']
        old['public_url'] = settings['webapp']['public_url']
        proxies = ','.join(settings['dashboard']['trusted_proxies'])
        if 'trusted_proxies' in c or proxies != '127.0.0.1/32':
            old['trusted_proxies'] = proxies
        oidc = settings['dashboard'].get('oauth', {}).get('self_hosted')
        if oidc:
            old.update(mode='oidc', issuer=oidc['issuer'], client_id=oidc['client_id'])
        else:
            username = app.lookup(c, 'deployment', 'gateway',
                ['spec.template.spec.containers[0].env[?(@.name=="HERMES_DASHBOARD_BASIC_AUTH_USERNAME")].value'])
            old.update(mode='username-password', username=username)
        app.validate(old)
        if proxies == '127.0.0.1/32':
            recorded = app.lookup(c, 'namespace', c['namespace'], ['metadata.annotations.hermes-setup-config'])
            absent = {k: v for k, v in old.items() if k != 'trusted_proxies'}
            if app.render(absent, legacy_skills_policy=legacy_skills)[0]['metadata']['annotations']['hermes-setup-config'] == recorded:
                old = absent
            else:
                old['trusted_proxies'] = proxies
        password = 'gateway-basic'
        objects = app.render(old, legacy_skills_policy=legacy_skills)
        app.require(objects[1]['data'] == data, 'Unrecognized policy contents; refusing migration.')
    # Optional features are not bound by the namespace fingerprint. Infer their
    # running flags for BOTH original and revision policies, never from pending
    # saved selections. Callers still verify the complete rendered template and
    # reviewed immutable addon contents; volume names alone do not establish trust.
    volumes = app.lookup(c, 'deployment', 'gateway', ['spec.template.spec.volumes[*].name']).split()
    old = active_features(old, volumes)
    if name != 'gateway-policy':
        objects = feature_objects(app, old, password, objects[1])
    else:
        objects = app.render(old, legacy_skills_policy=legacy_skills)
    if not legacy_skills:
        old.setdefault('skills_write_approval', settings['skills']['write_approval'])
    return old, password, objects


def selected_objects(app, c, objects):
    """Resolve an active revision for read-only doctor without changing desired state."""
    c = dict(c, skills_write_approval=c.get('skills_write_approval', True))
    c.pop('starter_role', None)  # install-time selection, never an update input
    name = app.lookup(c, 'deployment', 'gateway',
        ['spec.template.spec.volumes[?(@.name=="policy")].configMap.name'], optional=True)
    if name:
        old, _password, previous = baseline(app, c, name)
        app.require(all(old.get(k) == c.get(k) for k in set(old) | set(c) if k != 'oidc_registration'),
                    'Desired configuration differs from active revision; run install.sh to review.')
        return previous
    return objects


def verify_protected(app, c, protected_stamps):
    for protected_target, original in protected_stamps.items():
        current = stamp(app, c, *protected_target)
        app.require(current[0] == original[0] and
                    (protected_target[0] != 'secret' or current == original),
                    'Protected storage/Secret identity changed during rollout; operator recovery required.')


def rollback_revision(app, old, previous, journal, protected_stamps):
    """Never retry a conflicting inverse patch with a newer version."""
    try:
        verify_protected(app, old, protected_stamps)
        for target, after, inverse in reversed(journal):
            patch_object(app, old, *target, after, inverse)
        if any(target[0] == 'deployment' for target, _, _ in journal):
            app.kube(old, 'rollout', 'status', 'deployment/gateway', '--timeout=300s')
        for target, after, _ in journal:
            if stamp(app, old, *target)[0] != after[0]:
                return False
        app.verify_release(old, previous)
        verify_protected(app, old, protected_stamps)
        app.probe_https(old)
    except Exception:  # Preserve the original failure; never report unverified recovery.
        return False
    return True


def handle(app, c, a, objects):
    c = dict(c, skills_write_approval=c.get('skills_write_approval', True))
    c.pop('starter_role', None)  # install-time selection, never an update input
    ns = app.lookup(c, 'namespace', c['namespace'],
        ['metadata.name', 'metadata.labels.' + app.OWNER, 'metadata.annotations.hermes-setup-config', 'status.phase'], optional=True)
    if not ns:
        return False
    parts = ns.split('|')
    app.require(len(parts) == 4 and parts[0] == c['namespace'] and parts[1] == c['installation_id'] and parts[3] == 'Active',
                'Namespace identity/state mismatch. Refusing adoption.')
    name = app.lookup(c, 'deployment', 'gateway',
        ['spec.template.spec.volumes[?(@.name=="policy")].configMap.name'], optional=True)
    if name:
        print(ALIGNMENT_NOTICE, flush=True)
    desired_hash = objects[0]['metadata']['annotations']['hermes-setup-config']
    if parts[2] == desired_hash and not name.startswith('gateway-policy-'):
        return False
    app.require(bool(name), 'Changed configuration on an incomplete release; restore previous desired values.')
    targets = [('deployment', 'gateway'), ('ingress', 'gateway'), ('namespace', c['namespace'])]
    stamps = {t: stamp(app, c, *t) for t in targets}
    old, password, previous = baseline(app, c, name)
    actual = app.deployment_spec(old, previous)
    previous = app.reviewed_feature_baseline(old, previous, actual)
    protected = [('persistentvolumeclaim', o['metadata']['name']) for o in previous if o['kind'] == 'PersistentVolumeClaim']
    if old['mode'] == 'username-password':
        protected += [('secret', n) for n in sorted({'gateway-basic', password})]
    elif app.object_exists(c, app.resource(c, 'Secret', 'gateway-basic')):
        protected.append(('secret', 'gateway-basic'))
    protected_stamps = {t: stamp(app, c, *t) for t in protected}
    # Revisions are limited to the exact image contract exercised by image_smoke.py.
    app.require(c.get('image', app.IMAGE) == app.IMAGE and old.get('image', app.IMAGE) == app.IMAGE,
                'Authentication/exposure reconciliation is verified only for the pinned v1.0.2 digest; no image upgrades supported.')
    feature_fields = {'ansible_bootstrap', 'ssh_keygen'}
    changed = {k for k in set(old) | set(c) if old.get(k) != c.get(k)} - {'oidc_registration'}
    if changed and changed <= feature_fields and name.startswith('gateway-policy-'):
        render_feature = lambda cfg: feature_objects(app, cfg, password, previous[1])
        app.reconcile_features(c, render_feature(c), a, render_fn=render_feature)
        return True
    app.require(all(old.get(k) == c.get(k) for k in set(old) | set(c) if k not in FIELDS),
                'Unsupported combined change (image, storage, classes, target or addon). Reconcile it separately.')
    app.verify_release(old, previous)
    actual = app.deployment_spec(old, previous)
    expected = next(o for o in previous if o['kind'] == 'Deployment')['spec']['template']['spec']
    app.require(actual['containers'][0].get('command') == expected['containers'][0].get('command'),
                'Unexpected gateway command; refusing reconciliation.')
    changes = [k for k in sorted(FIELDS - {'oidc_registration'}) if old.get(k) != c.get(k)]
    if not changes:
        render_feature = lambda cfg: feature_objects(app, cfg, password, previous[1])
        app.reconcile_features(c, render_feature(c), a, render_fn=render_feature)
        return True
    candidate = app.revision_objects(c, password)
    candidate_pod = next(o for o in candidate if o['kind'] == 'Deployment')['spec']['template']['spec']
    feature_revision = not (
        candidate_pod['containers'][0].get('command') == actual['containers'][0].get('command')
        and candidate_pod['initContainers'][0]['command'] == actual['initContainers'][0]['command']
        and [v for v in candidate_pod['volumes'] if v['name'] != 'policy'] ==
            [v for v in expected['volumes'] if v['name'] != 'policy'])
    print('Supported authentication/exposure/skills-policy diff (non-secret):', flush=True)
    for key in changes:
        print('  ' + key + ': ' + json.dumps(old.get(key)) + ' -> ' + json.dumps(c.get(key)), flush=True)
    print('One gateway restart. Home PVC, provider files and signing material retained. Old policies/secrets retained for recovery.', flush=True)
    print('Policy owns the bundled auth-plugin deny-list; upstream replaces plugins.disabled rather than merging custom disable preferences. Review docs/CMD_INSTALL.md before approval.', flush=True)
    if feature_revision:
        print('Also updates reviewed addon/PATH policies; read-only addon preflight must pass first.', flush=True)
    app.approve(c, a)
    if feature_revision:
        app.feature_preflight(c)
    if c['mode'] == 'oidc' and any(k in changes for k in ('mode', 'issuer', 'client_id', 'public_url')):
        discovery(app, c)
    new_password = c['mode'] == 'username-password' and (old['mode'] != c['mode'] or old.get('username') != c.get('username'))
    secret = None
    signer_present = app.object_exists(c, app.resource(c, 'Secret', 'gateway-basic'))
    if signer_present:
        app.require(app.lookup(c, 'secret', 'gateway-basic', ['metadata.labels.' + app.OWNER, 'immutable', 'type']) ==
                    c['installation_id'] + '|true|Opaque', 'Existing signing Secret metadata invalid; no rotation allowed.')
    if new_password:
        secret = app.basic_secret(c, a.password_stdin)
        if signer_present:
            password = 'gateway-password-' + secrets.token_hex(12)
            secret['metadata']['name'] = password
            del secret['stringData']['SECRET']
        else:
            password = 'gateway-basic'
    desired = app.revision_objects(c, password)
    for target, before in {**stamps, **protected_stamps}.items():
        app.require(stamp(app, c, *target) == before, 'Resource changed during review; no changes made.')
    # Verify the full baseline once more before any create; catches policy/Secret/PVC races.
    app.verify_release(old, previous)
    if secret:
        app.kube(c, 'create', '-f', '-', '-o', 'name', data=json.dumps(secret))
        app.require(app.lookup(c, 'secret', password, ['metadata.labels.' + app.OWNER, 'immutable', 'type']) ==
                    c['installation_id'] + '|true|Opaque', 'Password Secret creation not verified.')
    if feature_revision:
        for addon in (o for o in desired if o['kind'] == 'ConfigMap' and
                      o['metadata']['name'].startswith(('gateway-ansible-', 'gateway-ssh-'))):
            if not app.object_exists(c, addon):
                app.kube(c, 'create', '-f', '-', '-o', 'name', data=json.dumps(addon))
            app.require(app.live_configmap_matches(c, addon),
                        'Addon policy verification failed; no Deployment change.')
    policy = next(o for o in desired if o['kind'] == 'ConfigMap')
    if not app.object_exists(c, policy):
        app.kube(c, 'create', '-f', '-', '-o', 'name', data=json.dumps(policy))
    app.require(app.live_configmap_matches(c, policy) and
                app.lookup(c, 'configmap', policy['metadata']['name'], ['immutable']) == 'true', 'Policy creation not verified.')
    # Kubernetes has no cross-resource transaction. Journal mutation-response stamps;
    # rollback only our own revisions, never a later writer. Never delete data/policies.
    journal = []
    uncertain = False
    try:
        for kind, field in [('Deployment', '/spec/template/spec'), ('Ingress', '/spec')]:
            old_obj = next(o for o in previous if o['kind'] == kind)
            new_obj = next(o for o in desired if o['kind'] == kind)
            old_value = old_obj['spec']['template']['spec'] if kind == 'Deployment' else old_obj['spec']
            new_value = new_obj['spec']['template']['spec'] if kind == 'Deployment' else new_obj['spec']
            if old_value == new_value:
                continue
            target = (kind.lower(), 'gateway')
            if kind == 'Deployment':
                index = next(i for i, v in enumerate(old_value['volumes']) if v['name'] == 'policy')
                paths = [('/spec/template/spec/containers/0/env', old_value['containers'][0]['env'], new_value['containers'][0]['env']),
                         ('/spec/template/spec/containers/0/readinessProbe', old_value['containers'][0]['readinessProbe'], new_value['containers'][0]['readinessProbe']),
                         ('/spec/template/spec/volumes/' + str(index) + '/configMap/name', old_value['volumes'][index]['configMap']['name'], new_value['volumes'][index]['configMap']['name'])]
                if feature_revision:
                    paths = paths[:2] + [('/spec/template/spec/volumes', old_value['volumes'], new_value['volumes'])]
                    for group in ('containers', 'initContainers'):
                        for key in ('command', 'volumeMounts'):
                            paths.append(('/spec/template/spec/' + group + '/0/' + key,
                                          old_value[group][0].get(key), new_value[group][0].get(key)))
                    paths.append(('/spec/template/spec/initContainers/0/securityContext/capabilities/add',
                                  old_value['initContainers'][0]['securityContext']['capabilities']['add'],
                                  new_value['initContainers'][0]['securityContext']['capabilities']['add']))
            else:
                paths = [(field, old_value, new_value)]
            def replace_op(path, old, new):
                return ({'op': 'remove', 'path': path} if new is None else
                        {'op': 'add' if old is None else 'replace', 'path': path, 'value': new})
            operations = [replace_op(p, old, new) for p, old, new in paths if old != new]
            inverse = [replace_op(p, new, old) for p, old, new in paths if old != new]
            uncertain = True
            after = patch_object(app, c, *target, stamps[target], operations)
            journal.append((target, after, inverse))
            if kind == 'Deployment':
                app.kube(c, 'rollout', 'status', 'deployment/gateway', '--timeout=300s')
                # Status writes are expected during rollout. Capture before checking our template.
                now = stamp(app, c, *target)
                app.require(now[0] == after[0] and app.matches_managed_pod(app.deployment_spec(c, desired), new_value),
                            'Deployment changed during rollout; operator recovery required.')
                journal[-1] = (target, now, inverse)
            uncertain = False
        target = ('namespace', c['namespace'])
        field = '/metadata/annotations/hermes-setup-config'
        uncertain = True
        after = patch_object(app, c, *target, stamps[target], [{'op': 'replace', 'path': field, 'value': desired_hash}])
        journal.append((target, after, [{'op': 'replace', 'path': field, 'value': parts[2]}]))
        uncertain = False
        app.verify_release(c, desired)
        verify_protected(app, c, protected_stamps)
    except BaseException:
        if uncertain or not journal:
            print('No automatic rollback: patch outcome or rollout not verified. Inspect live state before retrying.', flush=True)
        elif rollback_revision(app, old, previous, journal, protected_stamps):
            print('Previous configuration, readiness and HTTPS probes verified. Check browser login separately.', flush=True)
        else:
            print('Rollback blocked or unverified. Inspect resource identities, rollout and service health; operator recovery required.', flush=True)
        raise
    print('Authentication/exposure revision verified. Run doctor.sh and complete browser login; IdP/TLS acceptance is separate.', flush=True)
    return True
