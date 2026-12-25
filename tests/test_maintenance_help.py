"""Top-level help exposes nested options without accessing configuration."""
import subprocess
import unittest
from pathlib import Path


class MaintenanceHelp(unittest.TestCase):
    def test_skill_management_is_discoverable(self):
        root = Path(__file__).resolve().parents[1]
        for args in ([], ['skill'], ['skill', 'manage']):
            with self.subTest(args=args):
                result = subprocess.run([root / 'maintenance.sh', *args, '--help'],
                                        capture_output=True, text=True, check=True)
                self.assertIn('Select initial skills or plan live changes', result.stdout)
                if not args:
                    self.assertIn('  skill manage\n', result.stdout)
                    self.assertIn('  skill manage --initial', result.stdout)

    def test_release_commands_are_grouped_in_help(self):
        root = Path(__file__).resolve().parents[1]
        for args in ([], ['release']):
            with self.subTest(args=args):
                result = subprocess.run(
                    ['bash', 'maintenance.sh', *args, '--help'],
                    cwd=root, capture_output=True, text=True, check=True,
                )
                for text in ('release check', 'release switch\n', 'release switch --release TAG',
                             'Read-only installer GitHub releases', 'Choose a published installer tag'):
                    self.assertIn(text, result.stdout)
                self.assertNotIn('check-release', result.stdout)
                self.assertNotIn('switch-release', result.stdout)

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
        for command in ('upgrade PLAN', 'backup create --online', 'backup list',
                        'backup delete BACKUP', 'restore BACKUP', 'rotate-passwords --prompt'):
            self.assertIn('\n\n  ' + command, result.stdout)
        for option in ('plan --latest-stable', 'plan --version VERSION', 'plan --output OUTPUT',
                       'backup create --offline', 'restore --accept-data-loss',
                       'rotate-passwords --generate', 'rotate-passwords --from-env'):
            self.assertNotIn('\n\n  ' + option, result.stdout)
