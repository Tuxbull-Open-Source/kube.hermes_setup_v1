"""Bounded public installer-release discovery; no credential lookup or Git writes."""
import http.client
import json
import re
import shlex
import subprocess

REPO = 'Tuxbull-Open-Source/kube.hermes_setup_v1'

def version(tag):
    if isinstance(tag, str) and re.fullmatch(r'v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', tag):
        return tuple(map(int, tag.lstrip('v').split('.')))
    return None

def git(root, *args):
    p = subprocess.run(['git', '--no-optional-locks', '-C', str(root), *args], input='', text=True, capture_output=True, timeout=15, check=False)
    return p.stdout.strip() if p.returncode == 0 else ''

def releases(app):
    results = []
    for page in range(1, 101):
        conn = http.client.HTTPSConnection('api.github.com', timeout=20)
        try:
            conn.request('GET', '/repos/' + REPO + '/releases?per_page=100&page=' + str(page),
                         headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'hermes-setup-maintenance'})
            response = conn.getresponse()
            raw = response.read(4*1024*1024+1)
            app.require(response.status == 200 and len(raw) <= 4*1024*1024, 'Installer release data unavailable/incomplete (public GitHub API).')
            batch = json.loads(raw)
            app.require(isinstance(batch, list) and all(isinstance(item, dict) for item in batch), 'Malformed installer release data.')
            results.extend(batch)
            if len(batch) < 100:
                return results
        finally:
            conn.close()
    raise app.InputError('Installer release pagination limit: listing incomplete; cannot claim current.')

def clean(text):
    # Release notes are untrusted terminal text, never executable instructions.
    return ''.join(ch for ch in str(text) if ch in '\n\t' or ord(ch) >= 32 and ord(ch) != 127).replace('\x1b', '')

def check_release(app, root):
    commit = git(root, 'rev-parse', 'HEAD')
    tag = git(root, 'describe', '--tags', '--abbrev=0')
    dirty = bool(git(root, 'status', '--porcelain'))
    print('Installer checkout: ' + clean(tag or 'unknown') + ' / ' + clean(commit or 'unknown'))
    print('Local modifications: ' + ('yes' if dirty else 'no'))
    print('Preserve local modifications before alignment. Switching installer source does not upgrade the application.')
    if not version(tag) or not re.fullmatch('[a-f0-9]{40,64}', commit):
        print('Current checkout version is unidentifiable; newer-release comparison unavailable.')
        return 1
    remote = None
    for candidate in git(root, 'remote').splitlines():
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', candidate):
            continue
        url = git(root, 'remote', 'get-url', candidate)
        if url in ('https://github.com/'+REPO, 'https://github.com/'+REPO+'.git', 'git@github.com:'+REPO+'.git'):
            remote = candidate
            break
    app.require(remote is not None, 'No verified installer GitHub remote; no alignment hint can be generated.')
    items = releases(app)
    newer = {}
    for item in items:
        t = item.get('tag_name')
        if not item.get('draft') and not item.get('prerelease') and version(t) and version(t) > version(tag):
            newer[t] = item
    if not newer:
        print('No newer stable installer release found (complete release listing).')
    for t in sorted(newer, key=version):
        print('\n' + t + '\n' + clean(newer[t].get('body') or '[Changelog unavailable for this release.]'))
        print('git fetch ' + shlex.quote(remote) + ' tag ' + shlex.quote(t) + ' && git switch --detach ' + shlex.quote(t))
    return 0
