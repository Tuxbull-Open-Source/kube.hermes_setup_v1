"""Synthetic offline Persona Manager for tui_driver; never use the caller's stores."""
import os
import sys
import tempfile
from pathlib import Path


def offline(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.exec', 'os.spawn')) or event == 'os.system':
        raise AssertionError('Unexpected external action: ' + event)


class LocalOnly:
    class InputError(Exception):
        pass

    @staticmethod
    def require(condition, message):
        if not condition:
            raise AssertionError(message)


if __name__ == '__main__':
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix='persona-') as tmp:
        os.environ['HOME'] = tmp
        if os.environ.get('PERSONA_FIXTURE_LINE'):
            os.environ['TERM'] = 'dumb'
        root = Path(tmp) / 'installer'
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
        import persona_manager
        import persona_snapshot as ps

        for number in range(1, 17):
            name = f'lab-{number:02}'
            doc = ps.new_snapshot(name, exported_at='2026-03-04T05:06:07Z', note='training',
                                  components=[ps.file_record('SOUL.md', f'synthetic body {name}\n'.encode())],
                                  skills=[{'path': 'tools/example', 'source': 'Custom', 'enabled': True,
                                           'files': [ps.file_record('SKILL.md', b'synthetic skill text')],
                                           'omissions': []}])
            ps.write_snapshot(doc, root=root, global_store=number == 16)
        result = persona_manager.manage(LocalOnly, root, root / 'absent')
    print('OFFLINE: closed')
    sys.exit(result)
