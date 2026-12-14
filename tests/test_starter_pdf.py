"""Text-first report contract; optional packages are not installer dependencies."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RENDER = (Path(__file__).resolve().parents[1] / 'examples/bootstrap-shared/skills'
          / 'tbo-markdown-pdf/scripts/render.py')
REPORT = ('# Queue decision\n\n'
          + ('## Alternative\n\nKeep synchronous delivery for the first release.\n\n'
             '| Option | Recovery |\n|---|---|\n| Small queue | Replay |\n\n'
             '```sh\ncheck-status\n```\n\n[Source](https://example.org/design)\n\n' * 12)
          + 'Final decision: retain the simpler path.\n')


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ('fpdf', 'markdown', 'pypdf')),
                     'optional approved PDF toolchain missing')
class PDFReport(unittest.TestCase):
    def test_selectable_pages_link_and_safeguards(self):
        from pypdf import PdfReader
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'decision.md'
            out = Path(tmp) / 'decision.pdf'
            src.write_text(REPORT)
            cmd = [sys.executable, str(RENDER), str(src), str(out), '--title', 'Queue decision']
            subprocess.run(cmd, check=True, capture_output=True)
            original = out.read_bytes()
            reader = PdfReader(out)
            self.assertGreater(len(reader.pages), 1)
            self.assertEqual(reader.metadata.title, 'Queue decision')
            text = ' '.join(page.extract_text() for page in reader.pages)
            for marker in ('Queue decision', 'Small queue', 'check-status', 'Final decision'):
                self.assertIn(marker, text)
            links = [ann.get_object().get('/A', {}).get('/URI') for page in reader.pages
                     for ann in page.get('/Annots', [])]
            self.assertIn('https://example.org/design', links)
            self.assertNotEqual(subprocess.run(cmd, capture_output=True, check=False).returncode, 0)
            self.assertEqual(out.read_bytes(), original)
            out.unlink()
            src.write_text('![unapproved](https://example.invalid/image.png)')
            err = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertNotEqual(err.returncode, 0)
            self.assertIn('Unsupported print element', err.stderr)
            self.assertFalse(out.exists())
