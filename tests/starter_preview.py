"""Operator QA: run the real MS4 composer and copier against a new local directory."""
import argparse
import secrets
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))
import starter
import starter_copy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('role', choices=['stock', 'architect', 'administrator'])
    args = parser.parse_args()
    role = {'stock': 'none', 'architect': starter.ARCHITECT, 'administrator': starter.ADMINISTRATOR}[args.role]
    files = starter.resolve(ROOT, role)
    home = Path(tempfile.mkdtemp(prefix='ms4-preview-'))
    if files:
        starter_copy.deliver(home, 'offline-review', secrets.token_hex(16), role, files)
    assert all((home / path).read_text(encoding='utf-8') == content for path, content in files.items())
    print(f'{role}: {len(files)} verified starter files. Local preview: {home}')
    if files:
        print((home / 'SOUL.md').read_text(encoding='utf-8'))
        print('Skills:', ', '.join(sorted(p.parent.name for p in (home / 'skills').glob('*/SKILL.md'))))
    else:
        assert not list(home.iterdir())
        print('Stock: no starter content.')
    print('No cluster access. Remove this preview directory when finished.')


if __name__ == '__main__':
    main()
