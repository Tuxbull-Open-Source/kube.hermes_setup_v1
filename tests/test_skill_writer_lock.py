"""A lock acquired after planning must still protect the live package."""
import fcntl
import hashlib
import json
import unittest

from test_skill_live import LiveFixture
import skill_writer


class WriterLock(LiveFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.sidecar = self.home / 'skills/.usage.json'
        self.before = {str(f.relative_to(self.directory)): hashlib.sha256(f.read_bytes()).hexdigest()
                       for f in self.directory.rglob('*') if f.is_file()}
        self.payload = {'catalog': [self.name], 'batch': {self.name: {
            'before': self.before, 'known': list(self.before), 'files': None, 'after': None}}}

    def assert_blocked(self):
        with self.assertRaises((ValueError, OSError)):
            skill_writer.execute(self.home, self.c['installation_id'], self.payload)
        self.assertTrue((self.directory / 'SKILL.md').is_file())
        self.assertFalse(list(self.home.glob('.skill-stage-*')))

    def test_locked_after_planning(self):
        self.sidecar.write_text(json.dumps({self.name: {'locked': True}}))
        self.assert_blocked()

    def test_unreliable_lock_metadata(self):
        for value in ('{', '[]', '{"%s":{"locked":"false"}}' % self.name,
                      '{"%s":{"locked":true,"locked":false}}' % self.name):
            with self.subTest(value=value):
                self.sidecar.write_text(value)
                self.assert_blocked()

    def test_concurrent_native_change(self):
        with self.sidecar.with_suffix('.json.lock').open('a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            self.assert_blocked()

    def test_other_lock_and_usage_are_untouched(self):
        content = json.dumps({'another': {'locked': True}, self.name: {'use_count': 11}})
        self.sidecar.write_text(content)
        skill_writer.execute(self.home, self.c['installation_id'], self.payload)
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.sidecar.read_text(), content)
