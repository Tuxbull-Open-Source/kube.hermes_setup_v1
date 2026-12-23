"""Text-first report contract; optional packages are not installer dependencies."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PREPARE = (Path(__file__).resolve().parents[1] / 'examples/skills'
          / 'tbo-document-publishing/scripts/prepare.py')
REPORT = ('# Queue decision\n\n'
          + ('## Alternative\n\nKeep synchronous delivery for the first release.\n\n'
             '| Option | Recovery |\n|---|---|\n| Small queue | Replay |\n\n'
             '```sh\ncheck-status\n```\n\n[Source](https://example.org/design)\n\n' * 12)
          + 'Final decision: retain the simpler path.\n')


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ('markdown',)),
                     'optional Markdown missing')
class PDFReport(unittest.TestCase):
    def test_prepare_and_guard_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'decision.md'
            spec = Path(tmp) / 'decision.json'
            cmd = [sys.executable, str(PREPARE), str(src), str(spec)]
            src.write_text(REPORT)
            subprocess.run(cmd, check=True, capture_output=True)
            original = spec.read_bytes()
            self.assertEqual(json.loads(original)['page_size'], 'A4')
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(spec.read_bytes(), original)
            spec.unlink()
            for invalid in ('![image](local.png)', '[link](file:///invalid)', '<img src="local.png">'):
                src.write_text(invalid)
                self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
                self.assertFalse(spec.exists())

    @unittest.skipUnless(os.environ.get('PDF_CREATE'), 'set PDF_CREATE to trusted native pdf_create.py')
    def test_selectable_pages_link_and_safeguards(self):
        from pypdf import PdfReader
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'decision.md'
            out = Path(tmp) / 'decision.pdf'
            src.write_text(REPORT)
            spec = Path(tmp) / 'decision.json'
            cmd = [sys.executable, str(PREPARE), str(src), str(spec), '--title', 'Queue decision']
            subprocess.run(cmd, check=True, capture_output=True)
            subprocess.run([sys.executable, os.environ['PDF_CREATE'], str(spec), '-o', str(out)],
                           check=True, capture_output=True)
            reader = PdfReader(out)
            self.assertGreater(len(reader.pages), 1)
            self.assertEqual(reader.metadata.title, 'Queue decision')
            text = ' '.join(page.extract_text() for page in reader.pages)
            for marker in ('Queue decision', 'Small queue', 'check-status', 'Final decision'):
                self.assertIn(marker, text)
            links = [ann.get_object().get('/A', {}).get('/URI') for page in reader.pages
                     for ann in page.get('/Annots', [])]
            self.assertIn('https://example.org/design', links)
