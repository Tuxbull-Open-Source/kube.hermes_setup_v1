"""Opt-in network smoke: real pinned installs in a disposable local sandbox."""
import hashlib
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import ansible_bootstrap as addon


def snapshot(root):
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
            for p in root.rglob('*') if p.is_file() and not p.is_symlink()}


def main():
    assert os.getuid() == os.getgid() == 10000
    with tempfile.TemporaryDirectory(prefix='ansible-smoke-') as tmp:
        addon.HOME = Path(tmp)
        addon.WORK = addon.HOME / 'workspace/ansible'
        addon.VENV = addon.HOME / 'addon-venv'
        addon.UV_BIN = addon.HOME / 'uv/bin/uv'
        addon.ENV.update(UV_PYTHON_INSTALL_DIR=str(addon.HOME / 'uv/python'),
                         UV_CACHE_DIR=str(addon.HOME / 'uv/cache'))
        import installer
        from test_ms1 import CONFIG
        objects = installer.render(dict(CONFIG, workspace_size='10Gi', ansible_bootstrap='enabled'))
        import json
        templates = json.loads(next(o['data']['templates.json'] for o in objects
                                    if o['metadata']['name'].startswith('gateway-ansible-')))
        addon.bootstrap(templates)
        pins = addon.requirement_pins()
        import subprocess
        metadata = addon.run([addon.VENV / 'bin/python', '-I', '-B', '-c',
            'import importlib.metadata as m,json,sys; print(json.dumps({p:m.version(p) for p in json.loads(sys.argv[1])}))',
            json.dumps(list(pins))], capture_output=True).stdout
        assert json.loads(metadata) == pins
        print('Resolved/installed pins:', metadata.strip())
        assert 'pyvim' in addon.IMPORTS
        addon.run([addon.VENV / 'bin/pyvim', '--help'], capture_output=True)
        # All actual import spellings are checked by existing_environment().
        addon.existing_environment()
        project_requirements = addon.WORK / 'requirements.txt'
        project_requirements.write_text('requests==2.34.2\n')
        plan = addon.run([addon.UV_BIN, 'pip', 'install', '--dry-run', '--python',
                          addon.VENV / 'bin/python', '-c', addon.REQUIREMENTS, '-r', project_requirements],
                         capture_output=True)
        assert plan.returncode == 0
        incompatible = subprocess.run([str(addon.UV_BIN), 'pip', 'install', '--dry-run', '--python',
            str(addon.VENV / 'bin/python'), '-c', str(addon.REQUIREMENTS), 'ansible-core==2.21.0'],
            env=addon.ENV, capture_output=True, text=True, check=False)
        assert incompatible.returncode != 0, 'Conflicting core pin must be refused'
        # No Galaxy install and no remote execution: docs resolution and localhost only.
        fixture_cfg = addon.HOME / 'fixture.cfg'
        fixture_cfg.write_text('[defaults]\nlocal_tmp=' + str(addon.HOME / 'ansible/tmp') + '\n')
        addon.ENV.update(ANSIBLE_CONFIG=str(fixture_cfg), ANSIBLE_NOCOLOR='1')
        resolved = addon.run([addon.VENV / 'bin/ansible-doc', '-t', 'module', '-j', 'ansible.builtin.ping'], capture_output=True)
        assert 'ansible.builtin.ping' in json.loads(resolved.stdout)
        unresolved = addon.run([addon.VENV / 'bin/ansible-doc', '-t', 'module', '-j', 'fixture.missing.not_a_module'], capture_output=True)
        assert json.loads(unresolved.stdout) == {}, 'Unresolved FQCN is a collection/name problem, not a pip instruction'
        collections = addon.run([addon.VENV / 'bin/ansible-galaxy', 'collection', 'list'], capture_output=True)
        assert 'Collection' in collections.stdout
        for name in ('ansible', 'ansible-doc', 'ansible-galaxy', 'ansible-playbook'):
            wrapper = addon.HOME / 'ansible/bin' / name
            assert os.access(wrapper, os.X_OK)
            assert '/opt/data/addon-venv/bin/' + name in wrapper.read_text()
        local = [addon.VENV / 'bin/ansible', 'localhost', '-i', 'localhost,', '-c', 'local',
                 '-e', 'ansible_python_interpreter=' + str(addon.VENV / 'bin/python')]
        ping = addon.run([*local, '-m', 'ansible.builtin.ping'], capture_output=True)
        assert 'pong' in ping.stdout
        library = addon.HOME / 'fixture-library'
        library.mkdir()
        (library / 'fixture_missing_import.py').write_text(
            '#!/usr/bin/python\nfrom ansible.module_utils.basic import AnsibleModule\n'
            'm=AnsibleModule(argument_spec={})\n'
            'try: import hermes_fixture_nonexistent_library\n'
            'except ImportError: m.fail_json(msg="fixture managed-interpreter missing library; not a collection resolution error")\n')
        failed = subprocess.run([str(x) for x in [*local, '-M', library, '-m', 'fixture_missing_import']],
                                env=addon.ENV, capture_output=True, text=True, check=False)
        assert failed.returncode != 0 and 'managed-interpreter missing library' in failed.stdout
        executable = (addon.VENV / 'bin/python').resolve()
        assert executable.is_relative_to(addon.HOME / 'uv/python'), str(executable)
        # A user edit must survive, too.
        sentinel = addon.WORK / 'roles/requirements.yml'
        sentinel.write_text('# operator-owned\nroles: []\n')
        before = snapshot(addon.HOME)
        addon.bootstrap(templates)
        assert snapshot(addon.HOME) == before, 'Second bootstrap modified files'
        assert (addon.HOME / 'ansible/tmp').stat().st_mode & 0o777 == 0o700
        print('PASS: requested imports/exact distribution pins including pyvim, real fresh install and pip check, constrained dry-run/conflict refusal, known/missing FQCN diagnostics, synthetic managed-library failure, localhost ping, wrapper paths, second bootstrap byte/mtime equality and user manifest preservation')


if __name__ == '__main__':
    main()
