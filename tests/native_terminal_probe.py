"""Credential-free actual v1.0.2 terminal_tool probe; run in a disposable home.

Not an authenticated session. Never import this against an unguarded user home.
Pass --live only with the audit blocker below and an isolated terminal temp directory.
"""
import json
import os
import sys
from pathlib import Path

blocked = []

def guard(event, args):
    if event != 'open' or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    p = Path(os.fsdecode(args[0])).absolute()
    name = p.name
    if (name in ('auth.json', '.env', 'credentials.json', 'config.yaml', 'config.yml')
            or '.codex' in p.parts or '.ssh' in p.parts and not name.endswith('.pub')):
        blocked.append(name)
        raise PermissionError('Probe blocks credential/config/private-key reads')

sys.addaudithook(guard)
sys.path.insert(0, '/opt/hermes')
from hermes_constants import get_subprocess_home
from tools.terminal_tool import terminal_tool

assert os.getuid() == 10000
print('Native helper HOME:', get_subprocess_home())
command = '''printf 'HOME=%s\nPATH=%s\n' "$HOME" "$PATH"
printf 'shell flags=%s\n' "$-"
set -e
command -v ssh ansible uv python pyvim
alias ll vim cda
cda
pwd
ll -d .
vim --help
ssh -G example.com | /usr/bin/awk '$1 == "identityfile" || $1 == "userknownhostsfile" {print}'
'''
result = json.loads(terminal_tool(command=command, timeout=60, task_id='installer-native-probe'))
print(json.dumps(result, indent=2))
print('Blocked protected open attempts:', len(blocked))
if result.get('exit_code') != 0:
    raise SystemExit(1)
