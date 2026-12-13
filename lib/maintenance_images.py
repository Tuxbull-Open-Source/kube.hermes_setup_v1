"""Explicit tested baseline and stable 1.x immutable image resolution."""
import hashlib
import json
import re

# Tested release contract, not the current installation's saved pin.
TESTED_IMAGE = 'docker.io/nousresearch/hermes-agent:v1.0.2@sha256:08cb9e4a747055943ab6e7d9c3940c1a622cd032e7bf2f0c63cf9afcb080158a'

def registry_document(app, raw):
    try:
        document = json.loads(raw)
    except (ValueError, UnicodeError):
        raise app.InputError('Malformed public registry JSON; no image selected.') from None
    app.require(isinstance(document, dict), 'Malformed public registry document; expected an object.')
    return document


def resolve(app, requested=None, latest=False):
    if latest:
        return app.resolve_image()
    tag = requested or TESTED_IMAGE.split(':')[-2].split('@')[0]
    if requested and not requested.startswith('v'):
        tag = 'v' + requested
    app.require(re.fullmatch(r'v1\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', tag), 'Select a stable official 1.x version; prereleases and other majors are unsupported.')
    raw, _ = app.public_get('auth.docker.io', '/token?service=registry.docker.io&scope=repository:nousresearch/hermes-agent:pull')
    token = registry_document(app, raw).get('token')
    app.require(isinstance(token, str) and token, 'Public registry token unavailable.')
    reference = tag if requested else TESTED_IMAGE.split('@')[1]
    raw, headers = app.public_get('registry-1.docker.io', '/v2/nousresearch/hermes-agent/manifests/' + reference,
        {'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json'})
    digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
    app.require(headers.get('docker-content-digest') == digest and (requested or digest == reference), 'Selected image digest verification failed.')
    platforms = {}
    manifests = registry_document(app, raw).get('manifests', [])
    app.require(isinstance(manifests, list), 'Malformed public registry manifest list.')
    for item in manifests:
        app.require(isinstance(item, dict), 'Malformed public registry manifest entry.')
        p = item.get('platform', {})
        app.require(isinstance(p, dict), 'Malformed public registry platform entry.')
        arch = p.get('architecture')
        if p.get('os') == 'linux' and arch in ('amd64','arm64'):
            app.require(arch not in platforms and isinstance(item.get('digest'), str) and re.fullmatch('sha256:[a-f0-9]{64}', item['digest']), 'Invalid/ambiguous platform digest.')
            platforms[arch] = item['digest']
    app.require(set(platforms) == {'amd64','arm64'}, 'Selected image requires Linux amd64 and arm64 manifests.')
    return {'image': 'docker.io/nousresearch/hermes-agent:' + tag + '@' + digest,
            **{'image_'+arch+'_digest': value for arch,value in platforms.items()}}
