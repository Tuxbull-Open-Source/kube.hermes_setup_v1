"""Top-level help exposes nested options without accessing configuration."""
import subprocess
import unittest
from pathlib import Path


class MaintenanceHelp(unittest.TestCase):
    def test_top_level_lists_subcommand_options_offline(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            ['bash', 'maintenance.sh', '--config', '/nonexistent/instance.json', '--help'],
            cwd=root, capture_output=True, text=True, check=True,
        )
        for text in ('plan --latest-stable', 'plan --version VERSION',
                     'plan --output', 'backup list', 'backup create --online',
                     'backup create --offline', 'restore --accept-data-loss',
                     'rotate-passwords --prompt', 'rotate-passwords --generate',
                     'rotate-passwords --from-env', 'tested baseline'):
            self.assertIn(text, result.stdout)
