import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
import installer as app


class Images(unittest.TestCase):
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
