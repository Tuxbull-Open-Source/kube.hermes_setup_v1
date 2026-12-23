"""Real filesystem fixtures, never live cluster data."""
import importlib.util
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))


class PayloadTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('HERMES_LARGE_BACKUP_TEST') == '1', 'opt-in large disk fixture')
    def test_large_home(self):
        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root:
            for index in range(100000):
                (Path(root)/str(index)).touch()
            for capture in (p.pack, p.pack_online):
                with tempfile.TemporaryDirectory() as stage, tempfile.TemporaryDirectory() as dest:
                    evidence = capture(root, stage, 10 * 1024**3)
                    self.assertEqual(evidence['entries'], 100001)
                    self.assertTrue(p.restore(dest, stage, evidence)['verified'])

    def test_inventory_diagnostic(self):
        import maintenance_backup_payload as p
        self.assertGreaterEqual(p.MAX_ENTRIES, 1000000)
        self.assertIn(str(p.MAX_ENTRIES), p.ERROR_MESSAGES['inventory_limit'])

    def test_inventory_counts_links_without_following_them(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            home = Path(root)
            (home/'data').write_bytes(b'x'*100)
            os.link(home/'data', home/'second')
            (home/'link').symlink_to(home)
            with patch.object(p, 'MAX_ENTRIES', 4):
                result = p.estimate_home(home, stage, 1024**2)
                self.assertEqual(result['entries'], 4)
                self.assertEqual(result['estimated_bytes'], 4*4096 + 512*1024 + 100)
                with self.assertRaisesRegex(p.PayloadError, 'capacity'):
                    p.estimate_home(home, stage, 1024)
                (home/'extra').touch()
                with self.assertRaisesRegex(p.PayloadError, 'limit'):
                    p.estimate_home(home, stage, 1024**2)

    def test_cold_stopped_sockets_roundtrip_with_private_provenance(self):
        import json
        import socket
        import subprocess
        import tarfile

        import maintenance_backup_payload as p
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              tempfile.TemporaryDirectory() as dest):
            root, stage, dest = Path(root), Path(stage), Path(dest)
            (root/'nested').mkdir()
            for name in ('private-socket', 'nested/private-socket'):
                with socket.socket(socket.AF_UNIX) as sock:
                    sock.bind(str(root/name))
            (root/'nested/CACHEDIR.TAG').write_bytes(b'Signature: 8a477f597d28d172789f06886806bc55')
            (root/'.kopiaignore').write_text('*\n')
            (root/'nested/data').write_bytes(b'captured')
            os.setxattr(root/'nested/data', 'user.synthetic', b'metadata')
            os.link(root/'nested/data', root/'hardlink')
            (root/'external').symlink_to('/outside/never-read')
            os.mkfifo(root/'pipe', 0o600)
            command = [sys.executable, '-I', '-c', Path(p.__file__).read_text(),
                       '--structured-result', 'pack', str(root), str(stage), str(1024*1024)]
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            evidence = json.loads(result.stdout)
            self.assertEqual(evidence.get('capture_mode'), 'offline')
            self.assertEqual(evidence['consistency'], 'cold-runtime-exclusions')
            self.assertEqual(evidence['omitted_entries'], 2)
            self.assertEqual(evidence['changed_entries'], 0)
            self.assertNotIn('private-socket', result.stdout+result.stderr)
            with tarfile.open(stage/p.PAYLOAD) as archive:
                names = archive.getnames()
                report = json.loads(archive.pax_headers['hermes.capture'])
                self.assertEqual({i['path'] for i in report['issues']},
                                 {'private-socket', 'nested/private-socket'})
                self.assertEqual({i['code'] for i in report['issues']}, {'unix_socket'})
                self.assertNotIn('private-socket', names)
                self.assertNotIn('nested/private-socket', names)
            with self.assertRaisesRegex(ValueError, 'provenance'):
                p.restore(dest, stage, dict(evidence, omitted_entries=0))
            self.assertEqual(list(dest.iterdir()), [])
            self.assertTrue(p.restore(dest, stage, evidence)['verified'])
            self.assertEqual((dest/'nested/data').read_bytes(), b'captured')
            self.assertEqual(os.getxattr(dest/'nested/data', 'user.synthetic'), b'metadata')
            self.assertEqual((dest/'hardlink').stat().st_ino, (dest/'nested/data').stat().st_ino)
            self.assertEqual((dest/'.kopiaignore').read_text(), '*\n')
            self.assertTrue((dest/'nested/CACHEDIR.TAG').is_file())
            self.assertEqual(os.readlink(dest/'external'), '/outside/never-read')
            self.assertFalse((dest/'private-socket').exists())
            self.assertFalse((dest/'nested/private-socket').exists())
            self.assertTrue((root/'private-socket').is_socket())
            self.assertTrue((root/'nested/private-socket').is_socket())

    def test_cold_socket_report_is_bounded_and_inventory_limit_includes_omissions(self):
        import json
        import socket
        import tarfile
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            for i in range(105):
                with socket.socket(socket.AF_UNIX) as sock:
                    sock.bind(str(Path(root)/str(i)))
            with patch.object(p, 'MAX_ENTRIES', 100), self.assertRaisesRegex(ValueError, 'limit'):
                p.pack(Path(root), Path(stage), 1024*1024)
            self.assertEqual(list(Path(stage).iterdir()), [])
            evidence = p.pack(Path(root), Path(stage), 1024*1024)
            self.assertEqual(evidence['omitted_entries'], 105)
            self.assertEqual(evidence['entries'], 1)
            self.assertEqual((Path(stage)/p.PAYLOAD).stat().st_mode & 0o777, 0o600)
            with tarfile.open(Path(stage)/p.PAYLOAD) as archive:
                report = json.loads(archive.pax_headers['hermes.capture'])
                self.assertEqual(len(report['issues']), 100)
                self.assertTrue(report['issues_truncated'])

    def test_cold_socket_replacement_and_regular_changes_still_fail(self):
        import socket
        from unittest.mock import patch

        import maintenance_backup_payload as p
        for change in ('socket', 'regular'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
                root, stage = Path(root), Path(stage)
                with socket.socket(socket.AF_UNIX) as sock:
                    sock.bind(str(root/'runtime'))
                (root/'file').write_bytes(b'original')
                original_add = p.tarfile.TarFile.addfile
                def change_after_read(archive, info, stream=None, *, original_add=original_add, change=change, root=root):
                    original_add(archive, info, stream)
                    if info.name == 'file':
                        if change == 'socket':
                            # Bind while the original still exists to guarantee distinct inodes.
                            with socket.socket(socket.AF_UNIX) as sock:
                                sock.bind(str(root/'replacement'))
                            (root/'replacement').replace(root/'runtime')
                        else:
                            (root/'file').write_bytes(b'modified')
                with patch.object(p.tarfile.TarFile, 'addfile', change_after_read), self.assertRaisesRegex(ValueError, 'changed'):
                    p.pack(root, stage, 1024*1024)
                self.assertEqual(list(stage.iterdir()), [])

    def test_cold_unknown_type_still_refused(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            os.mkfifo(Path(root)/'unknown')
            with patch.object(p.stat, 'S_ISFIFO', return_value=False), self.assertRaisesRegex(ValueError, 'unknown'):
                p.pack(Path(root), Path(stage), 1024*1024)
            self.assertEqual(list(Path(stage).iterdir()), [])

    def test_historical_cold_archive_without_provenance_restores(self):
        import base64
        import json
        import tarfile

        import maintenance_backup_payload as p
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              tempfile.TemporaryDirectory() as dest):
            root, stage, dest = Path(root), Path(stage), Path(dest)
            (root/'file').write_bytes(b'historical')
            evidence = dict(p.scan(root), format=p.FORMAT)
            # Original cold format: ordinary PAX members, no global capture header.
            with tarfile.open(stage/p.PAYLOAD, 'w:', format=tarfile.PAX_FORMAT) as archive:
                for item in p.entries(root):
                    info = archive.gettarinfo(str(item), item.relative_to(root).as_posix())
                    s = item.lstat()
                    info.pax_headers = {'hermes.mtime_ns': str(s.st_mtime_ns),
                                        'hermes.atime_ns': str(s.st_atime_ns),
                                        'hermes.xattrs': json.dumps({k: base64.b64encode(os.getxattr(item, k)).decode()
                                                                    for k in os.listxattr(item)})}
                    if info.isfile():
                        with open(item, 'rb') as stream:
                            archive.addfile(info, stream)
                    else:
                        archive.addfile(info)
            evidence.update(archive_bytes=(stage/p.PAYLOAD).stat().st_size, archive_sha256=p.digest_file(stage/p.PAYLOAD))
            self.assertTrue(p.restore(dest, stage, evidence)['verified'])
            self.assertEqual((dest/'file').read_bytes(), b'historical')

    def test_online_socket_roundtrip_and_private_persistent_report(self):
        import json
        import socket
        import subprocess
        import tarfile

        import maintenance_backup_payload as p
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              tempfile.TemporaryDirectory() as dest, socket.socket(socket.AF_UNIX) as sock):
            sock.bind(str(Path(root)/'private-socket'))
            (Path(root)/'file').write_bytes(b'captured')
            (Path(root)/'external').symlink_to('/outside/never-read')
            command = [sys.executable, '-I', '-c', Path(p.__file__).read_text(),
                       '--structured-result', 'pack-online', root, stage, str(1024*1024)]
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            evidence = json.loads(result.stdout)
            self.assertEqual(evidence.get('capture_mode'), 'online')
            self.assertEqual(evidence['consistency'], 'best-effort')
            self.assertEqual(evidence['omitted_entries'], 1)
            self.assertEqual(evidence['changed_entries'], 0)
            self.assertNotIn('private-socket', result.stdout+result.stderr)
            report = json.loads((Path(stage)/'capture-report.json').read_text())
            self.assertEqual(report['issues'][0]['path'], 'private-socket')
            with tarfile.open(Path(stage)/p.PAYLOAD) as archive:
                list(archive)
                self.assertEqual(json.loads(archive.pax_headers['hermes.capture']), report)
            self.assertTrue(p.restore(Path(dest), Path(stage), evidence)['verified'])
            self.assertEqual((Path(dest)/'file').read_bytes(), b'captured')
            self.assertEqual(os.readlink(Path(dest)/'external'), '/outside/never-read')
            self.assertFalse((Path(dest)/'private-socket').exists())

    def test_online_shrinking_file_uses_captured_bytes_and_reports_change(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              tempfile.TemporaryDirectory() as dest):
            source = Path(root)/'file'
            source.write_bytes(b'original long contents')
            original_read = os.read
            changed = False
            def shrink(fd, size):
                nonlocal changed
                if not changed:
                    changed = True
                    source.write_bytes(b'short')
                return original_read(fd, size)
            with patch.object(p.os, 'read', shrink):
                evidence = p.pack_online(Path(root), Path(stage), 1024*1024)
            self.assertTrue(changed)
            self.assertGreaterEqual(evidence['changed_entries'], 1)
            p.restore(Path(dest), Path(stage), evidence)
            self.assertEqual((Path(dest)/'file').read_bytes(), b'short')
            self.assertEqual(evidence['logical_bytes'], 5)

    def test_online_disappearing_entry_is_reported_not_fatal(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            source = Path(root)/'vanishing'
            source.write_bytes(b'gone')
            original_listdir = os.listdir
            def removing_listdir(fd):
                names = original_listdir(fd)
                if 'vanishing' in names:
                    source.unlink(missing_ok=True)
                return names
            with patch.object(p.os, 'listdir', removing_listdir):
                evidence = p.pack_online(Path(root), Path(stage), 1024*1024)
            self.assertEqual(evidence['omitted_entries'], 1)
            self.assertEqual(evidence['entries'], 1)

    def test_online_read_errors_and_capacity_are_failures(self):
        import errno
        from unittest.mock import patch

        import maintenance_backup_payload as p
        for number in (errno.EIO, errno.ENOSPC, errno.EACCES, errno.ENOENT):
            with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
                (Path(root)/'private').write_bytes(b'data')
                with patch.object(p.os, 'read', side_effect=OSError(number, 'private')), self.assertRaises(OSError):
                    p.pack_online(Path(root), Path(stage), 1024*1024)
                self.assertEqual(list(Path(stage).iterdir()), [])
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            with self.assertRaises(ValueError):
                p.pack_online(Path(root), Path(stage), 1)
            self.assertEqual(list(Path(stage).iterdir()), [])

    def test_online_integrity_provenance_and_nonempty_checks(self):
        import maintenance_backup_payload as p
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              tempfile.TemporaryDirectory() as dest):
            (Path(root)/'file').write_bytes(b'actual')
            evidence = p.pack_online(Path(root), Path(stage), 1024*1024)
            self.assertEqual(evidence['consistency'], 'best-effort')
            with self.assertRaisesRegex(ValueError, 'provenance'):
                p.restore(Path(dest), Path(stage), dict(evidence, omitted_entries=123))
            self.assertEqual(list(Path(dest).iterdir()), [])
            (Path(dest)/'keep').write_bytes(b'keep')
            with self.assertRaisesRegex(ValueError, 'empty'):
                p.restore(Path(dest), Path(stage), evidence)
            (Path(dest)/'keep').unlink()
            with open(Path(stage)/p.PAYLOAD, 'r+b') as output:
                output.seek(4000)
                output.write(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'corrupted'):
                p.restore(Path(dest), Path(stage), evidence)
            self.assertEqual(list(Path(dest).iterdir()), [])

    def test_online_directory_swap_never_follows_external_symlink(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              tempfile.TemporaryDirectory() as outside):
            (Path(root)/'directory').mkdir()
            (Path(outside)/'secret').write_bytes(b'NEVER CAPTURE')
            original_open = os.open
            def swapping_open(path, flags, *args, **kwargs):
                if path == 'directory':
                    (Path(root)/'directory').rmdir()
                    (Path(root)/'directory').symlink_to(outside)
                return original_open(path, flags, *args, **kwargs)
            with patch.object(p.os, 'open', swapping_open):
                evidence = p.pack_online(Path(root), Path(stage), 1024*1024)
            self.assertEqual(evidence['omitted_entries'], 1)
            self.assertNotIn(b'NEVER CAPTURE', (Path(stage)/p.PAYLOAD).read_bytes())

    def test_online_bounded_omission_report(self):
        import json
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            # FIFO is normally supported; stand in for unsupported devices here.
            for i in range(105):
                os.mkfifo(Path(root)/str(i))
            with patch.object(p.stat, 'S_ISFIFO', return_value=False):
                evidence = p.pack_online(Path(root), Path(stage), 1024*1024)
            report = json.loads((Path(stage)/'capture-report.json').read_text())
            self.assertEqual(evidence['omitted_entries'], 105)
            self.assertEqual(len(report['issues']), 100)
            self.assertTrue(report['issues_truncated'])

    def test_standalone_unexpected_payload_error_is_redacted(self):
        import io
        from contextlib import redirect_stderr
        from unittest.mock import patch

        import maintenance_backup_payload as p
        errors = io.StringIO()
        with (patch.object(sys, 'argv', ['payload', 'pack', '/root', '/stage', '1']),
              patch.object(p, 'pack', side_effect=p.PayloadError('private dynamic filename')),
              redirect_stderr(errors), self.assertRaises(SystemExit)):
            p.main()
        self.assertNotIn('private', errors.getvalue())

    def test_online_staging_budget_includes_spool_and_archive(self):
        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            (Path(root)/'file').write_bytes(b'x'*(600*1024))
            with self.assertRaisesRegex(ValueError, 'capacity'):
                p.pack_online(Path(root), Path(stage), 1024*1024)
            self.assertEqual(list(Path(stage).iterdir()), [])

    def test_online_postread_changes_and_hardlink_materialization_reported(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              tempfile.TemporaryDirectory() as dest):
            source = Path(root)/'a'
            source.write_bytes(b'old')
            os.link(source, Path(root)/'b')
            original_add = p.tarfile.TarFile.addfile
            def change_after_read(archive, info, stream=None):
                original_add(archive, info, stream)
                if info.name == 'a':
                    source.write_bytes(b'new')
            with patch.object(p.tarfile.TarFile, 'addfile', change_after_read):
                evidence = p.pack_online(Path(root), Path(stage), 1024*1024)
            self.assertGreaterEqual(evidence['changed_entries'], 2)
            p.restore(Path(dest), Path(stage), evidence)
            self.assertEqual((Path(dest)/'a').read_bytes(), b'old')
            self.assertEqual((Path(dest)/'b').read_bytes(), b'new')

    def test_online_directory_change_is_recorded(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            (Path(root)/'old').write_bytes(b'old')
            original_listdir = os.listdir
            def adding_listdir(fd):
                names = original_listdir(fd)
                if 'old' in names:
                    (Path(root)/'new').write_bytes(b'new')
                    # Directory size and filesystem timestamp ticks can both coincide.
                    os.utime(fd, ns=(1, 1))
                return names
            with patch.object(p.os, 'listdir', adding_listdir):
                evidence = p.pack_online(Path(root), Path(stage), 1024*1024)
            self.assertGreaterEqual(evidence['changed_entries'], 1)

    def test_structured_real_device_failure_and_standalone_nonzero(self):
        import json
        import subprocess

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as stage:
            # CAP_MKNOD is unavailable in unprivileged QA; inspect an existing
            # real device instead. It must fail before staging/source writes.
            root = '/dev/null'
            command = [sys.executable, '-I', '-c', Path(p.__file__).read_text()]
            args = ['pack', root, stage, str(1024*1024)]
            result = subprocess.run(command+['--structured-result']+args, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout), {'payload_error': 'unsupported_file_type'})
            self.assertEqual(result.stderr, '')
            standalone = subprocess.run(command+args, capture_output=True, text=True, check=False)
            self.assertNotEqual(standalone.returncode, 0)
            self.assertIn('Socket/device/unknown', standalone.stderr)
            for private in (root, stage):
                self.assertNotIn(private, result.stdout+result.stderr+standalone.stderr)
            self.assertEqual(list(Path(stage).iterdir()), [])

    def test_structured_unexpected_failure_is_redacted(self):
        import io
        import json
        from contextlib import redirect_stderr, redirect_stdout
        from unittest.mock import patch

        import maintenance_backup_payload as p
        for error in (OSError('/private/path: secret bytes'), p.PayloadError('private dynamic message')):
            output, errors = io.StringIO(), io.StringIO()
            with (patch.object(sys, 'argv', ['payload', '--structured-result', 'pack', '/root', '/stage', '1']),
                  patch.object(p, 'pack', side_effect=error), redirect_stdout(output), redirect_stderr(errors)):
                p.main()
            self.assertEqual(json.loads(output.getvalue()), {'payload_error': 'operation_failed'})
            self.assertEqual(errors.getvalue(), '')

    def test_change_during_copy_even_if_reverted_fails_closed(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            source = Path(root)/'file'
            source.write_bytes(b'original')
            original_stat = source.stat()
            addfile = p.tarfile.TarFile.addfile

            def changing_addfile(archive, info, stream=None):
                if info.name == 'file':
                    source.write_bytes(b'modified')
                    addfile(archive, info, stream)
                    source.write_bytes(b'original')
                    os.utime(source, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
                else:
                    addfile(archive, info, stream)

            with patch.object(p.tarfile.TarFile, 'addfile', changing_addfile), self.assertRaisesRegex(ValueError, 'changed|tree'):
                p.pack(Path(root), Path(stage), 1024*1024)
            self.assertEqual(source.read_bytes(), b'original')
            self.assertEqual(list(Path(stage).iterdir()), [])

    def test_reverted_write_before_copy_is_still_detected(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            source = Path(root)/'file'
            source.write_bytes(b'original')
            previous = source.stat()
            gettarinfo = p.tarfile.TarFile.gettarinfo

            def change_then_revert(archive, name, arcname):
                if arcname == 'file':
                    # Cross a filesystem timestamp tick before the reverted write.
                    time.sleep(0.02)
                    source.write_bytes(b'modified')
                    source.write_bytes(b'original')
                    os.utime(source, ns=(previous.st_atime_ns, previous.st_mtime_ns))
                return gettarinfo(archive, name, arcname)

            with patch.object(p.tarfile.TarFile, 'gettarinfo', change_then_revert), self.assertRaisesRegex(ValueError, 'changed'):
                p.pack(Path(root), Path(stage), 1024*1024)
            self.assertEqual(list(Path(stage).iterdir()), [])

    def test_restore_flushes_data_before_reporting_verified(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage, tempfile.TemporaryDirectory() as dest:
            (Path(root)/'file').write_bytes(b'durable')
            evidence = p.pack(Path(root), Path(stage), 1024*1024)
            with patch.object(p.os, 'fsync', wraps=os.fsync) as flushed:
                self.assertTrue(p.restore(Path(dest), Path(stage), evidence)['verified'])
                self.assertGreaterEqual(flushed.call_count, 2)

    def test_logical_size_mismatch_refused_before_extraction(self):
        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage, tempfile.TemporaryDirectory() as dest:
            (Path(root)/'file').write_bytes(b'x'*1024)
            evidence = p.pack(Path(root), Path(stage), 1024*1024)
            evidence['logical_bytes'] = 0
            with self.assertRaises(ValueError):
                p.restore(Path(dest), Path(stage), evidence)
            self.assertEqual(list(Path(dest).iterdir()), [])

    def test_isolated_python_entrypoint_and_private_error_output(self):
        import json
        import subprocess

        import maintenance_backup_payload as p
        source = Path(p.__file__).read_text()
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage, tempfile.TemporaryDirectory() as dest:
            (Path(root)/'private-name').write_text('private-content')
            capture = subprocess.run([sys.executable, '-I', '-c', source, 'pack', root, stage, str(1024*1024)], capture_output=True, text=True, check=True)
            evidence = json.loads(capture.stdout)
            restored = subprocess.run([sys.executable, '-I', '-c', source, 'restore', dest, stage, json.dumps(evidence)], capture_output=True, text=True, check=True)
            self.assertTrue(json.loads(restored.stdout)['verified'])
            self.assertEqual((Path(dest)/'private-name').read_text(), 'private-content')
            repeated = subprocess.run([sys.executable, '-I', '-c', source, 'restore', dest, stage, json.dumps(evidence)], check=False, capture_output=True, text=True)
            self.assertNotEqual(repeated.returncode, 0)
            self.assertNotIn('private-name', capture.stdout+capture.stderr+restored.stdout+restored.stderr+repeated.stderr)
            self.assertNotIn('private-content', capture.stdout+capture.stderr+restored.stdout+restored.stderr+repeated.stderr)

    def test_unrestorable_extended_metadata_refused_before_writes(self):
        from unittest.mock import patch

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage:
            with (patch.object(p.os, 'listxattr', return_value=['trusted.private']),
                  patch.object(p.os, 'getxattr', return_value=b'private'),
                  self.assertRaisesRegex(ValueError, 'metadata')):
                p.pack(Path(root), Path(stage), 1024*1024)
            self.assertEqual(list(Path(stage).iterdir()), [])

    def test_external_hardlink_refused_before_staging_writes(self):
        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, stage = base/'source', base/'stage'
            root.mkdir()
            stage.mkdir()
            (base/'outside').write_text('external inode')
            os.link(base/'outside', root/'inside')
            with self.assertRaisesRegex(ValueError, 'hardlink'):
                p.pack(root, stage, 1024*1024)
            self.assertEqual(list(stage.iterdir()), [])

    def test_capacity_and_collision_fail_without_source_changes(self):
        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, stage = base/'source', base/'stage'
            root.mkdir()
            stage.mkdir()
            (root/'private').write_bytes(b'unchanged')
            with self.assertRaises(ValueError):
                p.pack(root, stage, 1)
            self.assertEqual(list(stage.iterdir()), [])
            (stage/'existing').write_text('preserve')
            with self.assertRaises(ValueError):
                p.pack(root, stage, 1024*1024)
            self.assertEqual((stage/'existing').read_text(), 'preserve')
            (stage/'existing').unlink()
            self.assertEqual((root/'private').read_bytes(), b'unchanged')
            self.assertEqual(list(stage.iterdir()), [])

    def test_checksum_and_nonempty_destination_fail_before_extraction(self):
        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, stage, dest = (base/n for n in ('root', 'stage', 'dest'))
            for path in (root, stage, dest):
                path.mkdir()
            (root/'file').write_bytes(b'private bytes')
            evidence = p.pack(root, stage, 1024*1024)
            (dest/'existing').write_text('do not overwrite')
            with self.assertRaisesRegex(ValueError, 'empty'):
                p.restore(dest, stage, evidence)
            self.assertEqual((dest/'existing').read_text(), 'do not overwrite')
            (dest/'existing').unlink()
            with open(stage/p.PAYLOAD, 'r+b') as stream:
                stream.seek(4000)
                stream.write(b'corrupted')
            with self.assertRaisesRegex(ValueError, 'corrupted'):
                p.restore(dest, stage, evidence)
            self.assertEqual(list(dest.iterdir()), [])

    def test_malicious_member_graph_rejected_without_writes(self):
        import io
        import tarfile

        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            stage, dest = base/'stage', base/'dest'
            stage.mkdir()
            dest.mkdir()
            for bad_name, link in (('../escape', None), ('/absolute', None), ('x/y', None), ('x', '../outside')):
                with tarfile.open(stage/p.PAYLOAD, 'w:') as tar:
                    root = tarfile.TarInfo('.')
                    root.type = tarfile.DIRTYPE
                    root.pax_headers = {'hermes.mtime_ns': '0', 'hermes.atime_ns': '0', 'hermes.xattrs': '{}'}
                    tar.addfile(root)
                    member = tarfile.TarInfo(bad_name)
                    member.pax_headers = dict(root.pax_headers)
                    if link:
                        member.type = tarfile.LNKTYPE
                        member.linkname = link
                    tar.addfile(member, io.BytesIO())
                evidence = {'format': p.FORMAT, 'archive_bytes': (stage/p.PAYLOAD).stat().st_size,
                            'archive_sha256': p.digest_file(stage/p.PAYLOAD), 'entries': 2}
                with self.subTest(path=bad_name), self.assertRaises(ValueError):
                    p.restore(dest, stage, evidence)
                self.assertEqual(list(dest.iterdir()), [])
            self.assertFalse((base/'escape').exists())

    def test_tagged_tree_roundtrip(self):
        self.assertIsNotNone(importlib.util.find_spec('maintenance_backup_payload'), 'full-fidelity payload implementation missing')
        import maintenance_backup_payload as p
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'addon-venv').mkdir()
            (root/'addon-venv/CACHEDIR.TAG').write_bytes(b'Signature: 8a477f597d28d172789f06886806bc55\nprivate marker')
            (root/'addon-venv/private').write_bytes(bytes(range(256))*50)
            os.link(root/'addon-venv/private', root/'hardlink')
            (root/'symlink').symlink_to('/outside/do-not-follow')
            (root/'.kopiaignore').write_text('*\n')
            (root/'CACHEDIR.TAG').write_bytes(b'Signature: 8a477f597d28d172789f06886806bc55')
            os.chmod(root/'addon-venv/private', 0o640)
            os.setxattr(root/'addon-venv/private', 'user.synthetic', b'\x00metadata\xff')
            os.mkfifo(root/'pipe', 0o600)
            os.utime(root/'addon-venv/private', ns=(1234567890123456789, 1234567890123456789))
            baseline = p.scan(root)
            with tempfile.TemporaryDirectory() as stage, tempfile.TemporaryDirectory() as destination:
                evidence = p.pack(root, Path(stage), 1024*1024)
                self.assertEqual(p.scan(root), baseline)
                p.restore(Path(destination), Path(stage), evidence)
                restored = Path(destination)
                self.assertEqual(p.scan(restored), baseline)
                self.assertEqual((restored/'hardlink').stat().st_ino, (restored/'addon-venv/private').stat().st_ino)


if __name__ == '__main__':
    unittest.main()
