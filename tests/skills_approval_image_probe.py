"""Run only in disposable image fixture; exercises actual native skill_manage gate."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, '/opt/hermes')
home = Path('/opt/data')
import subprocess

subprocess.run(['/opt/hermes/bin/hermes', 'config', 'set', 'skills.write_approval', 'true'], check=True, timeout=30)
from hermes_cli.config import load_config

assert load_config()['skills']['write_approval'] is True
print('PASS: native hermes config set skills.write_approval true writes a boolean.')
managed = home / 'managed-fixture'
managed.mkdir()
os.environ['HERMES_MANAGED_DIR'] = str(managed)
(home / 'config.yaml').write_text('skills:\n  write_approval: false\n')
(managed / 'config.yaml').write_text('skills:\n  write_approval: true\n')
blocked = []
def audit(event, args):
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        p = Path(os.fsdecode(args[0]))
        if p.name in ('auth.json', '.env', 'credentials.json') or '.ssh' in p.parts or '.codex' in p.parts:
            blocked.append(p.name)
            raise PermissionError('Fixture denies credential opens')
sys.addaudithook(audit)
from approval.write_approval import write_approval_enabled
from tools.skill_manager_tool import skill_manage

assert write_approval_enabled('skills') is True
content = '---\nname: approval-fixture\ndescription: "Use when validating a harmless fixture."\n---\n\n# Fixture\n\nReport the fixture name.\n'
r = json.loads(skill_manage(action='create', name='approval-fixture', content=content))
assert r.get('staged') is True, r
assert not (home / 'skills/approval-fixture/SKILL.md').exists()
assert list((home / 'pending/skills').glob('*'))
print('PASS: managed true overrides home false; actual native skill_manage stages create and leaves skill absent.')
(managed / 'config.yaml').write_text('skills:\n  write_approval: false\n')
assert write_approval_enabled('skills') is False
r = json.loads(skill_manage(action='create', name='approval-fixture', content=content))
assert r.get('success') is True and not r.get('staged'), r
assert (home / 'skills/approval-fixture/SKILL.md').is_file()
print('PASS: explicit false permits native create; protected credential open attempts blocked:', len(blocked))
