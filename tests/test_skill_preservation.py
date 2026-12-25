"""Exercise the gateway writer against synthetic local directories only."""
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_skill_live  # Establish the installer import path.
import skill_writer
from skill_catalog import digest


class Preservation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        (self.home / '.hermes-setup-id').write_text('fixture')
        self.name = 'tbo-example'
        self.folder = self.home / 'skills' / self.name
        self.folder.mkdir(parents=True)
        self.reference = {'SKILL.md': b'---\nname: tbo-example\n---\nupdated'}
        self.marker = self.folder / 'SKILL.md'
        self.marker.write_bytes(b'---\nname: tbo-example\n---\nold')

    def update(self):
        prior = digest({p.relative_to(self.folder).as_posix(): p.read_bytes()
                        for p in self.folder.rglob('*') if p.is_file()})
        row = dict(action='Update', known=sorted(self.reference), before=prior,
                   after=prior | digest(self.reference),
                   files={k: base64.b64encode(v).decode() for k, v in self.reference.items()})
        skill_writer.execute(self.home, 'fixture', dict(batch={self.name: row}, catalog=[self.name]))

    def rejected_before_stage(self):
        original = self.marker.read_bytes()
        with self.assertRaises(ValueError):
            self.update()
        self.assertEqual(self.marker.read_bytes(), original)
        self.assertFalse(list(self.home.glob('.skill-stage-*')))

    def test_update_preserves_safe_executable_modes(self):
        scripts = self.folder / 'scripts'
        scripts.mkdir()
        for mode in (0o700, 0o750, 0o755):
            path = scripts / str(mode)
            path.write_bytes(b'local')
            path.chmod(mode)
        self.update()
        for mode in (0o700, 0o750, 0o755):
            path = scripts / str(mode)
            self.assertEqual(path.read_bytes(), b'local')
            self.assertEqual(path.stat().st_mode & 0o7777, mode)

    def test_unsafe_addition_mode_rejected_before_stage(self):
        script = self.folder / 'local'
        script.touch()
        for mode in (0o4755, 0o2755, 0o777):
            script.chmod(mode)
            self.rejected_before_stage()

    def test_mode_only_stage_change_blocks_exchange(self):
        script = self.folder / 'local'
        script.touch(mode=0o700)
        original = self.marker.read_bytes()
        scan = skill_writer.scan

        def tamper(*args):
            for stage in self.home.glob('.skill-stage-*'):
                (stage / self.name / 'local').chmod(0o600)
            return scan(*args)

        with patch.object(skill_writer, 'scan', tamper), self.assertRaises(ValueError):
            self.update()
        self.assertEqual(self.marker.read_bytes(), original)

    def test_foreign_marker_even_with_exact_before_hash(self):
        self.marker.write_bytes(b'---\nname: other\n---')
        self.rejected_before_stage()

    def test_combined_bytes_rejected_before_stage(self):
        for i in range(3):
            (self.folder / str(i)).write_bytes(bytes(4194304))
        self.reference['new'] = bytes(4194304)
        self.rejected_before_stage()

    def test_combined_count_includes_parent_directories(self):
        (self.folder / 'extra').touch()
        self.reference.update({f'scripts/{i}': b'' for i in range(2046)})
        self.rejected_before_stage()