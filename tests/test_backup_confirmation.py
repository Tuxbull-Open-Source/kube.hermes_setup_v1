"""Backup confirmation wording; no cluster access."""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import maintenance_backup as backup


class ConfirmationTests(unittest.TestCase):
    def test_backup_prompt_separates_warning_and_names_action(self):
        output = io.StringIO()
        with patch.object(backup.sys.stdin, 'isatty', return_value=True), \
             patch('builtins.input', return_value='test') as ask, \
             contextlib.redirect_stdout(output):
            backup.confirm(None, 'Backup warning.', 'test', backup=True)
        self.assertEqual(output.getvalue(), 'Backup warning.\n\n')
        ask.assert_called_once_with(
            'Type "test" to backup hermes agent in namespace "test" to continue: ')
