"""Presentation contracts with isolated Velero observations only."""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import maintenance_backup as b


class ListTableTests(unittest.TestCase):
    def render(self, backups):
        class Fake:
            def get(self, kind, selector=None):
                return {'items': backups if kind == 'backups.velero.io' else []}
        output = io.StringIO()
        with redirect_stdout(output):
            b.list_backups(Fake(), {'context': 'ctx', 'namespace': 'test', 'installation_id': 'id'})
        return output.getvalue().splitlines()

    def test_dynamic_columns_preserve_full_names_and_newest_first(self):
        names = ['older-' + 'long-name-' * 15, 'newer', 'middle-length-name']
        backups = [
            {'metadata': {'name': name, 'creationTimestamp': date,
                          'annotations': {b.PREFIX+'mode': mode}},
             'status': {'phase': phase, 'warnings': warnings, 'errors': errors}}
            for name, date, mode, phase, warnings, errors in [
                (names[0], '2020-01-01', 'offline', 'Completed', 12345, 0),
                (names[1], '2022-01-01', 'online', 'PartiallyFailed', 0, 123456),
                (names[2], '2021-01-01', 'online', 'Failed', 12, 1),
            ]
        ]
        lines = self.render(backups)
        header, separator, *rows = lines[1:6]
        self.assertNotIn('|', header)
        self.assertEqual(set(separator), {'-', ' '})
        columns = ['NAME', 'CREATED', 'MODE', 'CONSISTENCY', 'STATUS', 'VOLUMES',
                   'PROCESSED SIZE', 'EXPIRES', 'NOTE', 'WARN', 'ERROR']
        starts = [header.index(column) for column in columns]
        widths = [len(part) for part in separator.split('  ')]
        self.assertEqual(len(widths), len(columns))
        cells = [[row[start:start+width].strip() for start, width in zip(starts, widths)] for row in rows]
        self.assertEqual([row[0] for row in cells], [names[1], names[2], names[0]])
        self.assertEqual([row[3] for row in cells], ['dirty/unverified', 'dirty/unverified', 'offline / writers stopped'])
        self.assertEqual([row[-2:] for row in cells], [['0', '123456'], ['12', '1'], ['12345', '0']])
        self.assertTrue(all(row[8] == '' for row in cells))
        for row in rows:
            for index in (5, 6, 9, 10):
                self.assertNotEqual(row[starts[index]+widths[index]-1], ' ')
        self.assertEqual(widths[0], len(names[0]))

    def test_missing_counts_are_distinct_from_reported_zero(self):
        for counts, expected in [({}, ['-', '-']),
                                 ({'warnings': None, 'errors': None}, ['-', '-']),
                                 ({'warnings': 0, 'errors': 0}, ['0', '0']),
                                 ({'warnings': 0, 'errors': 7}, ['0', '7'])]:
            with self.subTest(counts=counts):
                backup = {'metadata': {'name': 'backup'}, 'status': counts}
                self.assertEqual(b.backup_row(backup, [])[-2:], expected)
                lines = self.render([backup])
                self.assertEqual(lines[3].split()[-2:], expected)
                self.assertIn('WARN/ERROR: - = not reported by Velero; 0 = reported zero.', lines)

    def test_empty_list_keeps_header_and_separator(self):
        lines = self.render([])
        self.assertTrue(lines[1].startswith('NAME  CREATED'))
        self.assertEqual(set(lines[2]), {'-', ' '})
        self.assertIn('Size:', lines[3])


class ProgressTests(unittest.TestCase):
    def test_backup_progress_deduplicates_and_formats_bytes(self):
        client = b.Client(type('App', (), {'InputError': ValueError}), {'namespace': 'test'}, 'velero')
        states = iter([
            {'phase': 'InProgress'}, {'phase': 'InProgress'},
            {'phase': 'InProgress', 'progress': {'itemsBackedUp': 0, 'totalItems': 11}},
            {'phase': 'InProgress', 'progress': {'itemsBackedUp': 0, 'totalItems': 11}},
            {'phase': 'Completed', 'progress': {'itemsBackedUp': 11, 'totalItems': 11}},
        ])
        observations = iter([{}, {}, {'phase': 'InProgress', 'progress': {'bytesDone': 0, 'totalBytes': 2097152}},
                             {'phase': 'InProgress', 'progress': {'bytesDone': 1048576, 'totalBytes': 2097152}},
                             {'phase': 'Completed', 'progress': {'bytesDone': 2097152, 'totalBytes': 2097152}}])
        def get(kind, *args, **kwargs):
            if kind == 'backups.velero.io':
                return {'status': next(states)}
            return {'items': [{'metadata': {'uid': 'volume-id'}, 'spec': {'volume': 'payload'}, 'status': next(observations)}]}
        output = io.StringIO()
        with patch.object(client, 'get', side_effect=get), patch.object(b.time, 'sleep'), redirect_stdout(output):
            result = client.wait('backups.velero.io', 'backup-name')
        text = output.getvalue()
        self.assertEqual(result['status']['phase'], 'Completed')
        self.assertEqual(text.count('Resources: InProgress; not yet reported'), 1)
        self.assertEqual(text.count('Resources: InProgress; 0/11'), 1)
        self.assertEqual(text.count('payload: waiting; not yet reported'), 1)
        self.assertIn('payload: InProgress; 0.0 B/2.0 MiB', text)
        self.assertIn('payload: InProgress; 1.0 MiB/2.0 MiB', text)
        self.assertIn('payload: Completed; 2.0 MiB/2.0 MiB', text)
        self.assertNotIn('unknown', text)
        self.assertNotIn('backup-name', text)

    def test_wait_failure_reports_missing_counts_without_inventing_zero(self):
        client = b.Client(type('App', (), {'InputError': ValueError}), {'namespace': 'test'}, 'velero')
        for counts in ({}, {'errors': None}, {'errors': 0}, {'errors': 2}):
            with self.subTest(counts=counts):
                def get(kind, *args, counts=counts, **kwargs):
                    return {'items': []} if kind.startswith('podvolume') else {'status': dict(phase='Failed', **counts)}
                expected = str(counts['errors']) if counts.get('errors') is not None else 'not reported by Velero'
                with patch.object(client, 'get', side_effect=get), redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, 'errors='+expected):
                        client.wait('backups.velero.io', 'failed-backup')
                    self.assertEqual(client.wait('backups.velero.io', 'failed-backup', accept_failure=True)['status']['phase'], 'Failed')

    def test_restore_progress_preserves_selector_items_and_failure_gate(self):
        client = b.Client(type('App', (), {'InputError': ValueError}), {'namespace': 'test'}, 'velero')
        calls = []
        def get(kind, name=None, selector=None):
            calls.append((kind, name, selector))
            if kind == 'restores.velero.io':
                return {'status': {'phase': 'Completed', 'errors': 0, 'progress': {'itemsRestored': 4, 'totalItems': 4}}}
            return {'items': [{'spec': {'volume': 'payload'}, 'status': {'phase': 'Completed', 'progress': {'bytesDone': 1048576, 'totalBytes': 1048576}}}]}
        output = io.StringIO()
        with patch.object(client, 'get', side_effect=get), redirect_stdout(output):
            self.assertEqual(client.wait('restores.velero.io', 'restore-name')['status']['phase'], 'Completed')
        self.assertIn(('podvolumerestores.velero.io', None, 'velero.io/restore-name=restore-name'), calls)
        self.assertIn('restore-name: Completed; 4/4', output.getvalue())
        self.assertIn('payload: Completed; 1.0 MiB/1.0 MiB', output.getvalue())
        with patch.object(client, 'get', return_value={'status': {'phase': 'Completed', 'errors': 1}}), redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, 'errors=1'):
            client.wait('restores.velero.io', 'restore-name')


if __name__ == '__main__':
    unittest.main()
