"""Offline review of a skill catalog. Never import or execute the files being checked."""
import argparse
import ipaddress
import re
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

CATALOG = Path(__file__).resolve().parents[1] / 'examples' / 'skills'
MAX_BYTES = 1024 * 1024
CREDENTIAL = re.compile(
    r'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|\b(?:gh[pousr]_|github_pat_|glpat-)[\w-]{16,}'
    r'|\bAKIA[A-Z0-9]{16}\b|\b[a-z][\w+.-]*://[^/\s@]+@'
    r'|\bBearer\s+[\w.-]{12,}'
    r'''|\b(?:\w+_)?(?:password|passwd|secret|token|api[_-]?key)["']?\s*[:=]\s*["']?[\w+/.-]{4,}''', re.I)
INTERNAL = re.compile(r'[\w-]\.(?:internal|localdomain|lan|corp|local)\b', re.I)
HOME = re.compile(r'/(?:home|Users)/[\w.-]+/|[A-Za-z]:\\Users\\[\w.-]+\\')
ADDRESS = re.compile(r'(?<!\w)(?:\d{1,3}(?:\.\d{1,3}){3}|[\da-fA-F:]{0,38}:[\da-fA-F:]{1,38})(?!\w)')
INSTALL_PATH = re.compile(r'/opt/data(?:/[\w.-]+)*')
ANSIBLE_PATH = re.compile(
    r'/opt/data(?:/\.ssh|/addon-venv(?:/bin/python)?|/home(?:/\.bash_profile|/\.ssh|/bin)?'
    r'|/ansible/bin(?:/ansible(?:-doc|-galaxy|-inventory|-playbook)?)?|/uv/(?:bin/uv|cache|python)'
    r'|/workspace/ansible(?:/README\.md|/collections(?:/requirements\.yml)?|/requirements\.txt)?)?')
PRIVATE = tuple(map(ipaddress.ip_network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16',
                                           '169.254.0.0/16', 'fc00::/7', 'fe80::/10')))
LINK = re.compile(r'\]\(\s*<?([^\s)>]+)|^\s*\[[^\]]+\]:\s*<?([^\s>]+)')


def private_address(line):
    for match in ADDRESS.finditer(line):
        try:
            address = ipaddress.ip_address(match.group())
        except ValueError:
            continue
        if any(address in network for network in PRIVATE):
            return True
    return False


def check(root):
    findings = []
    files = set()
    links = []

    def flag(path, number, category):
        label = path.relative_to(root).as_posix()
        if (CREDENTIAL.search(label) or INTERNAL.search(label) or private_address(label) or
                not re.fullmatch(r'[A-Za-z0-9_./-]+', label)):
            label = '[redacted path]'
        findings.append(f'{label}:{number}: {category}')

    def scan(path, skill):
        if path.stat().st_size > MAX_BYTES:
            flag(path, 1, 'file exceeds review limit')
            return
        text = path.read_text(encoding='utf-8')
        if '\x00' in text:
            flag(path, 1, 'binary file')
            return
        files.add(path)
        lines = text.splitlines()
        if path == skill / 'SKILL.md':
            header = lines[1:lines.index('---', 1)] if lines[:1] == ['---'] and '---' in lines[1:] else []
            names = [s for s in header if re.match(r'^name\s*:', s)]
            descriptions = [s.split(':', 1)[1].strip().strip('"\'').strip()
                            for s in header if re.match(r'^description\s*:', s)]
            if names != ['name: ' + skill.name]:
                flag(path, 1, 'missing, duplicate or inconsistent name')
            if len(descriptions) != 1 or not 1 <= len(descriptions[0]) <= 60:
                flag(path, 1, 'expected one short description')
        for number, line in enumerate(lines, 1):
            if CREDENTIAL.search(line):
                flag(path, number, 'possible credential')
            if INTERNAL.search(line) or private_address(line):
                flag(path, number, 'review internal address')
            if HOME.search(line) or any(skill.name != 'tbo-ansible' or not ANSIBLE_PATH.fullmatch(value)
                                        for value in INSTALL_PATH.findall(line)):
                flag(path, number, 'review installation path')
            if path.suffix.lower() == '.md':
                for match in LINK.finditer(line):
                    target = match.group(1) or match.group(2)
                    if target.lower().startswith(('https://', 'http://', 'mailto:', '#')):
                        continue
                    dest = unquote(target.split('#')[0].split('?')[0])
                    links.append((path, number, dest))

    def visit(path, skill):
        try:
            if path != root and (CREDENTIAL.search(path.name) or INTERNAL.search(path.name)
                                 or private_address(path.name)):
                flag(path, 1, 'review filename')
            if path.is_symlink():
                flag(path, 1, 'symlink not permitted')
            elif path != root and (path.name.startswith('.') or path.name == '__pycache__'):
                flag(path, 1, 'unexpected hidden or generated entry')
            elif path.is_dir():
                if path == skill and not re.fullmatch(r'tbo-[a-z0-9]+(?:-[a-z0-9]+)*', skill.name):
                    flag(path, 1, 'invalid skill directory')
                for child in sorted(path.iterdir()):
                    visit(child, child if path == root else skill)
                if path == skill and path / 'SKILL.md' not in files:
                    flag(path, 1, 'missing readable SKILL.md')
            elif path.is_file() and path != skill and path != root:
                scan(path, skill)
            else:
                flag(path, 1, 'unexpected entry')
        except (OSError, UnicodeError, RecursionError):
            flag(path, 1, 'cannot inspect as UTF-8')

    if any(parent.is_symlink() for parent in root.parents):
        return ['.:1: symlinked catalog parent']
    visit(root, None)
    if not files:
        flag(root, 1, 'no readable skill files')
    for path, number, dest in links:
        # Compare with the scanned inventory, never open a link target.
        if ('..' in PurePosixPath(dest).parts or '\\' in dest or ':' in dest or
                dest.startswith('/') or path.parent / dest not in files):
            flag(path, number, 'unsafe or missing local link')
    return findings


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog', type=Path, nargs='?', default=CATALOG)
    issues = check(parser.parse_args().catalog)
    for issue in issues:
        print(issue)
    print(f'{len(issues)} finding(s). Manual review still required.')
    raise SystemExit(int(bool(issues)))
