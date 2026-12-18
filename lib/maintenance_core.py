"""Scoped lifecycle and protected, revision-bound application upgrade plans."""
import hashlib
import json
import os
import shlex
import sys
import time
import uuid
from pathlib import Path

import reconcile
import session_token
from maintenance_images import TESTED_IMAGE, resolve
from maintenance_release import version


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def target(c):
    print('Target: ' + c.get('ssh_target', 'local') + ' / ' + c['context'] + '/' + c['namespace'])
    print('Saved URL: ' + c['public_url'])


def confirm(app, c, warning):
    target(c)
    print(warning, flush=True)
    app.require(sys.stdin.isatty() and sys.stdout.isatty(), 'Interactive terminal confirmation required; no changes made.')
    expected = c['context'] + '/' + c['namespace']
    app.require(input('Type ' + expected + ' to confirm: ') == expected, 'Cancelled; no changes made.')


def ownership(app, c):
    result = {}
    for kind, name in [('namespace', c['namespace']), ('deployment','gateway')]:
        parts = app.lookup(c,kind,name,['metadata.labels.'+app.OWNER,'metadata.uid','metadata.resourceVersion']).split('|')
        app.require(len(parts) == 3 and parts[0] == c['installation_id'] and all(parts), 'Installation ownership/concurrency metadata mismatch: '+kind+'/'+name)
        result[kind+'/'+name] = parts[1:]
    return result


def guard_revision(app,c,stamps,allow_rollout=False):
    for key,before in stamps.items():
        now=reconcile.stamp(app,c,*key.split('/',1))
        allowed=allow_rollout and key.startswith(('deployment/','persistentvolumeclaim/'))
        app.require(now[0]==before[0] if allowed else now==before,
                    'Resource changed outside the planned revision: '+key+'; inspect state before retrying.')


def restart(app,c):
    before = ownership(app,c)
    confirm(app,c,'Restart deployment/gateway only. Sessions/tasks may be interrupted. Pending settings, images, home PVC and credentials remain unchanged.')
    app.require(ownership(app,c) == before, 'Gateway/namespace changed during confirmation; restart cancelled.')
    generation=app.lookup(c,'deployment','gateway',['metadata.generation'])
    app.require(generation.isdigit(),'Missing gateway generation; no restart requested.')
    # Add a dedicated annotation without replacing unrelated template annotations.
    raw = app.lookup(c,'deployment','gateway',['spec.template.metadata.annotations'])
    annotations = json.loads(raw) if raw else {}
    annotations['hermes-setup-restart'] = uuid.uuid4().hex
    reconcile.patch_object(app,c,'deployment','gateway',before['deployment/gateway'],
        [{'op':'add','path':'/spec/template/metadata/annotations','value':annotations}])
    print('Waiting for gateway rollout (300s).',flush=True)
    app.kube(c,'rollout','status','deployment/gateway','--timeout=300s')
    after = ownership(app,c)
    app.require(after['deployment/gateway'][0] == before['deployment/gateway'][0]
                and after['namespace/'+c['namespace']][0] == before['namespace/'+c['namespace']][0], 'Gateway/namespace identity changed during rollout; inspect doctor.sh.')
    app.require(app.lookup(c,'deployment','gateway',['metadata.generation']) == str(int(generation)+1), 'Gateway generation changed unexpectedly during restart; inspect concurrent changes with doctor.sh.')
    app.require(app.lookup(c,'deployment','gateway',['status.readyReplicas','status.updatedReplicas','spec.replicas']) == '1|1|1', 'Gateway is not ready; run doctor.sh. Restart was requested; no rollback attempted.')
    print('Gateway restart verified ready; no configuration applied.')
    return 0


def snapshot(app,c):
    stamps = ownership(app,c)
    name = app.lookup(c,'deployment','gateway',['spec.template.spec.volumes[?(@.name=="policy")].configMap.name'])
    old,password,objects = reconcile.baseline(app,c,name)
    actual = app.deployment_spec(old,objects)
    objects = app.reviewed_feature_baseline(old,objects,actual)
    # Verify a complete known managed revision, not merely its owner label.
    app.verify_release(old,objects)
    for obj in objects:
        kind,n = obj['kind'].lower(),obj['metadata']['name']
        current_stamp = reconcile.stamp(app,c,kind,n)
        key = kind+'/'+n
        app.require(key not in stamps or stamps[key] == current_stamp, 'Resources changed while verifying baseline; retry.')
        stamps[key] = current_stamp
    secrets = set()
    pod = next(o for o in objects if o['kind']=='Deployment')['spec']['template']['spec']
    for item in pod['containers'][0]['env']:
        if 'valueFrom' in item:
            secrets.add(item['valueFrom']['secretKeyRef']['name'])
    if old.get('session_token_auth'):
        secrets.add(app.token_reference(objects))
    for name in secrets:
        app.require(app.lookup(c,'secret',name,['metadata.labels.'+app.OWNER,'immutable']) == c['installation_id']+'|true', 'Secret ownership/immutability mismatch; values not read.')
        stamps['secret/'+name] = reconcile.stamp(app,c,'secret',name)
    for key,value in stamps.items():
        app.require(reconcile.stamp(app,c,*key.split('/',1)) == value, 'Resources changed while inspecting; retry.')
    return {'config':old,'password':password,'objects':objects,'stamps':stamps}


def status(app,c):
    target(c)
    print('Saved selections: auth='+c['mode']+', Ansible='+c.get('ansible_bootstrap','disabled')+', SSH generation='+c.get('ssh_keygen','disabled')+', skill approval='+str(c.get('skills_write_approval',True)))
    print('Saved private session-token access:', 'enabled' if c.get('session_token_auth') else 'disabled')
    ownership(app,c)
    fields = ['status.readyReplicas','status.updatedReplicas','spec.replicas','spec.template.spec.containers[0].image']
    values = app.lookup(c,'deployment','gateway',fields).split('|')
    app.require(len(values)==4, 'Incomplete observed gateway status; run doctor.sh.')
    print('Observed gateway: ready='+values[0]+', updated='+values[1]+', desired='+values[2])
    print('Observed image (Deployment requested version/index digest): '+values[3])
    runtime=app.kube(c,'get','pods','-l',app.OWNER+'='+c['installation_id'],'-o',
        'jsonpath={range .items[*]}{.metadata.name}{"|"}{.status.containerStatuses[?(@.name=="gateway")].imageID}{"\\n"}{end}')
    print('Observed labeled gateway Pod/runtime image IDs (may include a terminating revision):')
    print(runtime or '  unavailable (no runtime image reported)')
    print('Observed home PVC: '+app.lookup(c,'pvc','home',['status.phase','spec.storageClassName','spec.resources.requests.storage']))
    try:
        old = snapshot(app,c)['config']
        defaults={'image':app.IMAGE,'skills_write_approval':True,'ansible_bootstrap':'disabled','ssh_keygen':'disabled','trusted_proxies':'127.0.0.1/32'}
        metadata_only = {'starter_role', 'oidc_registration', 'image_amd64_digest', 'image_arm64_digest'}
        changes = [key for key in sorted((set(old)|set(c)) - metadata_only)
                   if old.get(key,defaults.get(key)) != c.get(key,defaults.get(key))]
        for key in changes:
            print('Managed running -> saved '+key+': '+json.dumps(old.get(key))+' -> '+json.dumps(c.get(key)))
        if not changes:
            print('Managed running settings match saved settings.')
    except app.InputError:
        print('Managed drift cannot be classified safely; no repair attempted. Run doctor.sh.')
        return 1
    healthy = values[:3] == ['1','1','1']
    if not healthy:
        print('Gateway unhealthy: run doctor.sh.')
    return 0 if healthy else 1


def write_plan(app,path,payload):
    path=Path(path)
    app.require(not any(p.is_symlink() for p in (path,*path.parents)), 'Plan path must not contain symlinks.')
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as stream:
        json.dump({'payload':payload,'sha256':digest(payload)},stream,indent=2)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def read_plan(app,path):
    path=Path(path)
    app.require(not any(p.is_symlink() for p in (path,*path.parents)) and path.is_file() and path.stat().st_mode & 0o7777 == 0o600 and path.stat().st_uid == os.getuid(), 'Use a regular operator-owned mode-600 plan without symlinks.')
    app.require(path.stat().st_size <= 1024*1024,'Plan exceeds safety size limit.')
    data=app.load(path)
    app.require(isinstance(data,dict) and set(data)=={'payload','sha256'}
                and isinstance(data['payload'],dict) and digest(data['payload']) == data['sha256'], 'Plan integrity/format check failed; create a new plan.')
    return data['payload']


def candidate(app,c,observed,selected,selection='recorded-plan'):
    desired=app.validate(dict(c,**selected))
    old=observed['config']
    immutable=set(c)|set(old)
    mutable=reconcile.FIELDS|{'starter_role','image','image_amd64_digest','image_arm64_digest','ansible_bootstrap','ssh_keygen','session_token_auth'}
    app.require(set(selected) <= {'image','image_amd64_digest','image_arm64_digest'}, 'Unexpected image selection fields.')
    if desired.get('session_token_auth') and not old.get('session_token_auth'):
        app.require(selected['image'] == old.get('image', app.IMAGE),
                    'Enable tokens separately with --version matching the running image. Upgrade the image first if needed.')
    app.require(all(c.get(k)==old.get(k) for k in immutable-mutable),'Unsupported target/storage/class change; no upgrade plan created.')
    app.require(c['mode']==old['mode'] and c.get('username')==old.get('username'), 'Apply login-mode/username transitions with install.sh before planning an image upgrade; credentials are never included in plans.')
    running=old.get('image',app.IMAGE)
    tag=lambda image: image.split('hermes-agent:')[1].split('@')[0]
    app.require(version(tag(selected['image'])) >= version(tag(running)),
                'Downgrades are not supported; no plan created. Running image: ' + running +
                '. Selected target (' + selection + '): ' + selected['image'] +
                '. Default selection is the installer-tested baseline, not the running image. '
                'Supported selectors: --latest-stable or --version VERSION (stable 1.x); '
                'select a version at least as new as the running image and review compatibility.')
    return desired


def describe(payload):
    print('Running: '+payload['running_image'])
    print('Selected ('+payload['selection']+'): '+payload['selected']['image'])
    print('Affected: gateway Deployment, immutable managed policies and namespace fingerprint; Ingress only if planned settings differ.')
    print('One gateway interruption; home PVC and primary credentials preserved.')
    if 'session_token_auth' in payload['changes']:
        print('Session token: ' + ('create once; trusted LAN/VPN only, never public Internet; bypasses SSO/MFA'
                                   if payload['desired'].get('session_token_auth') else 'disable and revoke access'))
    print('Prerequisites: verified complete backup of the home PVC and owned resources; review upstream migration compatibility. Image rollback cannot reverse data migrations.')
    if payload['selected']['image'] != TESTED_IMAGE:
        print('Compatibility: selected stable 1.x is NOT this installer release\'s tested application baseline; runtime compatibility remains operator responsibility.')
    print('Planned managed fields: '+(', '.join(payload['changes']) or 'none'))


def planned_objects(app, desired, observed):
    # Bind the plan to the complete template, without minting a credential during planning.
    name = None
    if desired.get('session_token_auth'):
        name = (app.token_reference(observed['objects']) if observed['config'].get('session_token_auth')
                else 'gateway-session-token-' + '0' * 24)
    return app.revision_objects(desired, observed['password'], session_token_secret=name)


def plan(app,c,args):
    print(reconcile.ALIGNMENT_NOTICE)
    observed=snapshot(app,c)
    selected=resolve(app,args.version,args.latest_stable)
    selection='latest-stable' if args.latest_stable else 'explicit-version' if args.version else 'tested-baseline'
    desired=candidate(app,c,observed,selected,selection)
    changes=[k for k in sorted(set(desired)|set(observed['config'])) if desired.get(k)!=observed['config'].get(k)]
    # Adding platform metadata alone does not require application restart.
    effective=[k for k in changes if k not in ('starter_role','image_amd64_digest','image_arm64_digest','oidc_registration')]
    defaults={'image':app.IMAGE,'skills_write_approval':True,'ansible_bootstrap':'disabled','ssh_keygen':'disabled','trusted_proxies':'127.0.0.1/32'}
    effective=[k for k in effective if desired.get(k,defaults.get(k)) != observed['config'].get(k,defaults.get(k))]
    # Reviewed predecessor bootstrap sources/launchers may differ even when
    # all saved selections match. Compare against today's source for the OLD
    # settings, so legacy auth-policy representation alone stays a no-op.
    source = planned_objects(app, observed['config'], observed)
    def bootstrap_state(objects):
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        policies = [o for o in objects if o['kind'] == 'ConfigMap'
                    and o['metadata']['name'].startswith(('gateway-ansible-', 'gateway-ssh-'))]
        return policies, pod['containers'][0].get('command'), pod['initContainers'][0].get('command')
    if bootstrap_state(source) != bootstrap_state(observed['objects']):
        effective.append('bootstrap/source policy')
    if not effective:
        print('Nothing to upgrade: selected image and managed settings match. No plan written.')
        return 0
    payload={'schema':1,'config':c,'selected':selected,'desired':desired,'stamps':observed['stamps'],
             'running_image':observed['config'].get('image',app.IMAGE),'baseline_hash':digest(observed['objects']),
             'desired_objects_hash':digest(planned_objects(app,desired,observed)),
             'selection':selection,
             'changes':effective}
    describe(payload)
    path=Path(args.output) if args.output else Path(args.config).parent/('upgrade-'+uuid.uuid4().hex+'.json')
    write_plan(app,path,payload)
    print('Protected plan: '+str(path))
    return 0


def wait_https(app, c):
    """Retry HTTPS/auth checks while ingress converges after rollout."""
    deadline = time.monotonic() + 120
    while True:
        try:
            app.probe_https(c)
            return
        except (app.InputError, OSError):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise
            time.sleep(min(2, remaining))


def upgrade(app,c,args):
    print(reconcile.ALIGNMENT_NOTICE)
    payload=read_plan(app,args.plan)
    app.require(payload.get('schema')==1 and payload.get('config')==c,'Plan configuration/installation identity is stale; recreate it.')
    return apply_revision(app, c, args, payload=payload)


def apply_revision(app, c, args, *, payload=None, token_action=None):
    config_path=Path(args.config)
    app.require(not any(p.is_symlink() for p in (config_path,*config_path.parents))
                and config_path.is_file() and config_path.stat().st_mode & 0o7777 == 0o600
                and config_path.parent.stat().st_mode & 0o7777 == 0o700
                and config_path.stat().st_uid == os.getuid()
                and os.access(config_path.parent,os.W_OK), 'Upgrade requires an operator-owned mode-600 config in a writable mode-700 directory before any cluster changes.')
    observed=snapshot(app,c)
    baseline = digest(observed['objects'])
    if token_action:
        app.require(token_action in ('rotate', 'disable') and observed['config'].get('session_token_auth'),
                    'No active session token. Enable via configure.sh and a reviewed upgrade plan.')
        app.require(digest(planned_objects(app, c, observed)) == baseline,
                    'Pending settings or policy changes: reconcile before changing credentials.')
        desired = dict(c)
        if token_action == 'disable':
            desired.pop('session_token_auth')
        objects = planned_objects(app, desired, observed)
        confirm(app, c, 'Session-token ' + token_action + ': gateway restart; existing token will stop working.')
    elif payload is not None:
        app.require(payload.get('stamps')==observed['stamps'] and payload.get('baseline_hash')==baseline, 'Plan deployment revision is stale; recreate it.')
        desired=candidate(app,c,observed,payload['selected'],payload.get('selection','recorded-plan'))
        app.require(desired==payload.get('desired'),'Plan desired configuration mismatch.')
        objects=planned_objects(app,desired,observed)
        app.require(digest(objects)==payload.get('desired_objects_hash'),'Installer policy/renderer changed since planning; recreate the plan.')
        describe(payload)
        confirm(app,c,'Confirm planned upgrade only after verifying backup coverage and release compatibility.')
    else:
        raise app.InputError('Missing upgrade plan or token action.')
    issue = desired.get('session_token_auth') and (token_action == 'rotate' or not observed['config'].get('session_token_auth'))
    if issue:
        session_token.confirm_private(app, desired)
        session_token.check_support(app, desired)
    # No resolver is called here: recorded immutable digest only.
    app.require(app.validate(app.load(args.config))==c,'Saved configuration changed during review.')
    current=snapshot(app,c)
    app.require(current['stamps']==observed['stamps'] and digest(current['objects'])==baseline, 'Resources changed during review; no changes made.')
    app.feature_preflight(desired)
    if desired['mode']=='oidc':
        reconcile.discovery(app,desired)
    previous=observed['objects']
    final_stamps=dict(observed['stamps'])
    changed=[]
    guard_revision(app,c,observed['stamps'])
    try:
        if issue:
            name = 'gateway-session-token-' + uuid.uuid4().hex[:24]
            objects = app.revision_objects(desired, observed['password'], session_token_secret=name)
            changed.append('Secret/' + name)
            token = session_token.provision(app, desired, name)
            final_stamps['secret/' + name] = session_token.verify(app, desired, name).split('|')
        for obj in objects:
            if obj['kind']!='ConfigMap':
                continue
            if not app.object_exists(c,obj):
                changed.append('ConfigMap/'+obj['metadata']['name'])
                app.kube(c,'create','-f','-','-o','name',data=json.dumps(obj))
            app.require(app.lookup(c,'configmap',obj['metadata']['name'],['metadata.labels.'+app.OWNER,'immutable']) == c['installation_id']+'|true' and json.loads(app.lookup(c,'configmap',obj['metadata']['name'],['data']))==obj['data'],'Planned policy verification failed.')
        # Immutable new policy creation is not authorization to overwrite a raced deployment.
        for key,before in final_stamps.items():
            app.require(reconcile.stamp(app,c,*key.split('/',1))==before,'Resource changed before patch; inspect retained policies and recreate plan.')
        for kind,path in [('Deployment','/spec/template/spec'),('Ingress','/spec')]:
            old=next(o for o in previous if o['kind']==kind)
            new=next(o for o in objects if o['kind']==kind)
            old_value=old['spec']['template']['spec'] if kind=='Deployment' else old['spec']
            value=new['spec']['template']['spec'] if kind=='Deployment' else new['spec']
            if value!=old_value:
                # Patch individual managed pod fields: preserve API defaults and unrelated pod settings.
                operations=[]
                if kind=='Deployment':
                    for group in ('containers','initContainers'):
                        for key in set(old_value[group][0])|set(value[group][0]):
                            a,b=old_value[group][0].get(key),value[group][0].get(key)
                            if a!=b:
                                operations.append({'op':'remove','path':path+'/'+group+'/0/'+key} if b is None else {'op':'add','path':path+'/'+group+'/0/'+key,'value':b})
                    if old_value['volumes']!=value['volumes']:
                        operations.append({'op':'replace','path':path+'/volumes','value':value['volumes']})
                else:
                    operations=[{'op':'replace','path':path,'value':value}]
                changed.append(kind+'/gateway')
                final_stamps[kind.lower()+'/gateway']=reconcile.patch_object(app,c,kind.lower(),'gateway',observed['stamps'][kind.lower()+'/gateway'],operations)
        print('Waiting for planned gateway rollout (300s).',flush=True)
        app.kube(c,'rollout','status','deployment/gateway','--timeout=300s')
        app.require(app.contains(app.deployment_spec(desired,objects),next(o for o in objects if o['kind']=='Deployment')['spec']['template']['spec']),'Post-upgrade template verification failed.')
        wait_https(app, desired)
        if issue:
            session_token.verify_access(app, desired, token)
        guard_revision(app,c,final_stamps,allow_rollout=True)
        ns=next(o for o in objects if o['kind']=='Namespace')
        changed.append('Namespace fingerprint')
        reconcile.patch_object(app,c,'namespace',c['namespace'],observed['stamps']['namespace/'+c['namespace']],
            [{'op':'replace','path':'/metadata/annotations/hermes-setup-config','value':ns['metadata']['annotations']['hermes-setup-config']}])
        app.verify_release(desired,objects)
        for key,before in observed['stamps'].items():
            if key.startswith(('persistentvolumeclaim/','secret/')):
                now=reconcile.stamp(app,c,*key.split('/',1))
                app.require(now==before if key.startswith('secret/') else now[0]==before[0], 'Protected resource changed during upgrade.')
        app.save_image_selection(args.config,c,desired)
    except BaseException:
        print('Upgrade incomplete. Changed/requested resources: '+(', '.join(changed) or 'none recorded')+'. Saved settings not advanced unless final persistence completed. Inspect gateway, retained policies and doctor.sh; no automatic image rollback or data restore.',flush=True)
        raise
    print('Planned upgrade verified; saved settings updated. Complete browser login; full restore remains a separate destructive operation.')
    if desired.get('session_token_auth'):
        command = './maintenance.sh'
        if config_path != Path(__file__).resolve().parents[1] / '.state/instance.json':
            command += ' --config ' + shlex.quote(str(config_path))
        print('Primary login:', desired['mode'], '| Session token:', 'verified' if issue else 'enabled (retained)')
        print('Display privately:', command, 'session-token show')
        print('Replace (restart):', command, 'session-token rotate')
        print('Revoke (restart):', command, 'session-token disable')
    return 0


def run(app,c,args):
    if args.command == 'session-token' and args.token_action == 'show':
        session_token.confirm_private(app, c, show=True)
        observed = snapshot(app, c)
        active = observed['config']
        app.require(active.get('session_token_auth'), 'No session token enabled on the deployed gateway.')
        app.require(active['public_url'] == c['public_url'], 'Deployed URL differs from confirmed target; token withheld.')
        name = app.token_reference(observed['objects'])
        app.require(name and 'secret/' + name in observed['stamps'], 'Active session-token reference not verified.')
        fields = ['metadata.generation', 'status.observedGeneration', 'spec.replicas', 'status.replicas',
                  'status.readyReplicas', 'status.updatedReplicas']
        state = app.lookup(c, 'deployment', 'gateway', fields).split('|')
        app.require(len(state) == 6 and state[0].isdigit() and state[0] == state[1] and state[2:] == ['1'] * 4,
                    'Gateway rollout not settled; token withheld.')
        token = session_token.read_active(app, active, name, observed['stamps']['secret/' + name])
        guard_revision(app, c, observed['stamps'])
        session_token.disclose(app, token)
        return 0
    if args.command=='session-token': return apply_revision(app, c, args, token_action=args.token_action)
    if args.command=='status': return status(app,c)
    if args.command=='restart': return restart(app,c)
    if args.command=='plan': return plan(app,c,args)
    if args.command=='upgrade': return upgrade(app,c,args)
    raise app.InputError('Unsupported maintenance command.')
