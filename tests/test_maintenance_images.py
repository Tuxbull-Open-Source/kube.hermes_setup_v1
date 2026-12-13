import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
import installer as app


class Images(unittest.TestCase):
    def test_malformed_registry_documents_fail_with_actionable_input_error(self):
        import maintenance_images as m
        for token in (b'null', b'[]', b'{"token":null}', b'not-json'):
            with self.subTest(token_shape=token), patch.object(app, 'public_get', return_value=(token, {})), \
                 self.assertRaises(app.InputError):
                m.resolve(app, 'v1.0.3')
        for index in (None, [], {'manifests': None}, {'manifests': [None]},
                      {'manifests': [{'platform': None}]},
                      {'manifests': [{'platform': {'os': 'linux', 'architecture': 'amd64'}, 'digest': None}]}):
            raw = json.dumps(index).encode()
            digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
            with self.subTest(index=index), patch.object(app, 'public_get', side_effect=[
                    (b'{"token":"synthetic"}', {}), (raw, {'docker-content-digest': digest})]), \
                 self.assertRaises(app.InputError):
                m.resolve(app, 'v1.0.3')

    def test_default_resolves_pinned_digest_and_rejects_mismatch(self):
        import maintenance_images as m
        with patch.object(app, 'public_get', side_effect=[(b'{"token":"synthetic"}', {}),
                 (b'{}', {'docker-content-digest': 'sha256:' + 'f' * 64})]) as get, \
             self.assertRaisesRegex(app.InputError, 'digest verification'):
            m.resolve(app)
        self.assertTrue(get.call_args.args[1].endswith(m.TESTED_IMAGE.split('@')[1]))

    def test_missing_duplicate_platforms_and_digest_mismatch_fail_closed(self):
        import maintenance_images as m
        amd64 = {'platform': {'os': 'linux', 'architecture': 'amd64'}, 'digest': 'sha256:' + 'a' * 64}
        arm64 = {'platform': {'os': 'linux', 'architecture': 'arm64'}, 'digest': 'sha256:' + 'b' * 64}
        for manifests, matching_digest in (([amd64], True), ([amd64, amd64, arm64], True),
                                             ([amd64, arm64], False)):
            raw = json.dumps({'manifests': manifests}).encode()
            digest = 'sha256:' + hashlib.sha256(raw).hexdigest() if matching_digest else 'sha256:' + 'f' * 64
            with self.subTest(manifests=manifests, digest=matching_digest), patch.object(app, 'public_get', side_effect=[
                    (b'{"token":"synthetic"}', {}), (raw, {'docker-content-digest': digest})]), \
                 self.assertRaises(app.InputError):
                m.resolve(app, 'v1.0.3')

    def test_exact_version_resolves_and_rejects_nonstable(self):
        import maintenance_images as m
        raw = json.dumps({'manifests': [{'platform': {'os':'linux','architecture': a}, 'digest':'sha256:'+d*64} for a,d in [('amd64','a'),('arm64','b')]]}).encode()
        digest = 'sha256:'+hashlib.sha256(raw).hexdigest()
        with patch.object(app, 'public_get', side_effect=[(b'{"token":"synthetic"}', {}), (raw, {'docker-content-digest':digest})]) as get:
            result = m.resolve(app, 'v1.0.3')
            self.assertIn('v1.0.3@'+digest, result['image'])
            self.assertTrue(get.call_args.args[1].endswith('/v1.0.3'))
        for version in ['v2.0.0','v1.0.3-rc1','latest','v1.01.0']:
            with patch.object(app, 'public_get') as get, self.assertRaises(app.InputError):
                m.resolve(app, version)
            get.assert_not_called()
