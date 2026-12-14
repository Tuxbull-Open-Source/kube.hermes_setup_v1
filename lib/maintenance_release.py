"""Read-only public release discovery and explicit installer source switching."""
import http.client
import json
import re
import subprocess
import sys

REPO = 'Tuxbull-Open-Source/kube.hermes_setup_v1'

def version(tag):
    match = re.fullmatch(r'v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-rc\.(0|[1-9]\d*))?', tag, re.ASCII) if isinstance(tag, str) else None
    if match:
        major, minor, patch, rc = match.groups()
        return (int(major), int(minor), int(patch), rc is None, int(rc or 0))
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

def verified_remote(app, root):
    for name in git(root, 'remote').splitlines():
        if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) and git(root, 'remote', 'get-url', name) in (
                'https://github.com/'+REPO, 'https://github.com/'+REPO+'.git', 'git@github.com:'+REPO+'.git'):
            return name
    raise app.InputError('No verified installer GitHub remote.')


def published(app):
    items = {}
    for item in releases(app):
        tag = item.get('tag_name')
        key = version(tag)
        if key and item.get('draft') is False and item.get('prerelease') is (not key[3]):
            items[tag] = item
    return items


def check_release(app, root):
    commit = git(root, 'rev-parse', 'HEAD')
    tag = git(root, 'describe', '--tags', '--exact-match')
    print('Installer checkout: ' + clean(tag or 'untagged') + ' / ' + clean(commit or 'unknown'))
    dirty = bool(git(root, 'status', '--porcelain'))
    print('Local modifications: ' + ('yes' if dirty else 'no'))
    if dirty:
        print('Preserve local modifications before switching installer source.')
    if not re.fullmatch('[a-f0-9]{40,64}', commit):
        print('Current checkout commit is unidentifiable.')
        return 1
    verified_remote(app, root)
    items = published(app)
    stable = sorted((t for t in items if version(t)[3]),key=version)
    print('Latest stable: ' + (stable[-1] if stable else 'none published'))
    rcs = [t for t in items if not version(t)[3] and (not stable or version(t) > version(stable[-1]))]
    if rcs:
        rc = max(rcs,key=version)
        print('Release candidate: ' + rc + (' (current checkout)' if rc == tag else ' (testing only)'))
    for t in stable:
        if version(tag) and version(t) > version(tag):
            print('\n' + t + '\n' + clean(items[t].get('body') or '[Changelog unavailable for this release.]'))
    print('Choose an installer release: bash maintenance.sh switch-release')
    return 0


def switch_release(app, root, tag=None):
    remote = verified_remote(app,root)
    items = published(app)
    if tag is None:
        choices = sorted(items,key=version,reverse=True)
        print('Published installer releases (switches source only):')
        for i,t in enumerate(choices,1):
            print(f'  {i}. {t}  ({"stable" if version(t)[3] else "release candidate"})')
        if not sys.stdin.isatty():
            print('No change. Select explicitly with --release TAG.')
            return 0
        answer = input('Release number or exact tag (Enter cancels): ').strip()
        if not answer:
            print('Cancelled; checkout unchanged.')
            return 0
        tag = choices[int(answer)-1] if answer in {str(i) for i in range(1,len(choices)+1)} else answer
    app.require(tag in items,'Not an exact published stable or RC release tag; nothing switched.')
    def checked(*args):
        result = subprocess.run(['git','--no-optional-locks','-C',str(root),*args],capture_output=True,text=True,
                                timeout=120,check=False)
        app.require(result.returncode == 0,'Git '+args[0]+' failed. Inspect the checkout; no force or automatic cleanup.')
        return result.stdout.strip()
    def clean_checkout():
        app.require(not checked('status','--porcelain','--untracked-files=all','--ignore-submodules=none'),
                    'Local modifications or untracked files: preserve your work first; nothing switched.')
    clean_checkout()
    # Fetch exactly the advertised release tag; never force-replace a conflicting local tag.
    checked('fetch','--no-tags',remote,'refs/tags/'+tag+':refs/tags/'+tag)
    sha = checked('rev-parse','--verify','refs/tags/'+tag+'^{commit}')
    clean_checkout()
    checked('switch','--detach','--no-overwrite-ignore',sha)
    app.require(checked('rev-parse','HEAD') == sha,'Checkout verification failed.')
    print(f'Installer checkout: {tag} / {sha}. Running application unchanged.')
    return 0
