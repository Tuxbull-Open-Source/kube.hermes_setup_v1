"""Run the actual isolated exec command only against a disposable skill home."""
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import native_fixture
from urllib.parse import urlencode

from test_skill_live import LiveFixture, ROOT, app
import skill_apply
import skill_live


def unpack(case, args, data):
    case.assertLess(len(urlencode([('command', arg) for arg in args])), 2048)
    case.assertEqual(args[:-1], ('exec', '-i', 'deployment/gateway', '-c', 'gateway', '--',
                                 '/opt/hermes/.venv/bin/python', '-I', '-S', '-B', '-c'))
    case.assertEqual(int(data[:8], 16), len(data[8:]))
    source, argv, body = json.loads(data[8:])
    return native_fixture.native_source(source), argv, body


class Transport(LiveFixture, unittest.TestCase):
    def gateway(self, config, *args, data=None, timeout):
        source, argv, body = unpack(self, args, data)
        self.assertIn('    drop_privileges()', source)
        source = source.replace("'/opt/data'", repr(str(self.home))).replace(
            "'/opt/hermes/skills'", repr(str(self.home / 'image')))
        if os.geteuid() != 10000:
            source = source.replace('    drop_privileges()', '    pass')
        from skill_transport import frame
        result = subprocess.run([sys.executable, *args[7:]], input=frame(source, argv, body),
                                cwd=self.home, env={'HOME': str(self.home), 'HERMES_HOME': str(self.home)},
                                text=True, capture_output=True, timeout=timeout)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_invalid_frame_never_runs_source(self):
        from skill_transport import BOOTSTRAP, LIMIT, frame
        packet = frame('print("should not run")', [], '')
        for invalid in (packet[:-1], f'{LIMIT + 1:08x}' + packet[8:], '+' + packet[1:]):
            with self.subTest(header=invalid[:8]):
                result = subprocess.run([sys.executable, '-I', '-S', '-B', '-c', BOOTSTRAP],
                                        input=invalid, text=True, capture_output=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, '')

    def test_inventory_and_writer(self):
        with patch('skill_live.identity', return_value=(['ns', '', '', self.receipt], ['dep'], 'vol')), \
                patch.object(app, 'kube', side_effect=self.gateway):
            view = skill_live.load_view(app, ROOT, self.c)
            name = 'tbo-installer-testing'
            self.assertIn('Install', view.choices(name), 'Check native lock qualification before dispatch')
            view.choose(name, 'Install')
            skill_apply.dispatch(app, self.c, view)
            self.assertEqual((self.home / 'skills' / name / 'SKILL.md').read_bytes(),
                             view.entries[name].files['SKILL.md'])