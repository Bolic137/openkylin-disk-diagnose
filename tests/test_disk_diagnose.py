import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/disk_diagnose.py'
spec = importlib.util.spec_from_file_location('disk_diagnose', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, size):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'x' * size)
        return target

    def scan(self, **kwargs):
        return module.scan(self.root, metric='apparent', **kwargs)

    def test_aggregate_rank_types_and_nested_directories(self):
        self.write('a.bin', 20)
        self.write('子目录/one.TXT', 60)
        self.write('子目录/nested/two.txt', 40)
        report = self.scan(top_n=2)
        self.assertEqual(report['total_bytes'], 120)
        self.assertEqual(report['files'], 3)
        self.assertEqual([row['bytes'] for row in report['top_files']], [60, 40])
        self.assertEqual(report['top_directories'][0]['bytes'], 100)
        self.assertEqual(report['types'][0]['extension'], '.txt')
        self.assertEqual(report['types'][0]['files'], 2)
        self.assertAlmostEqual(report['types'][0]['percent'], 83.33)

    def test_threshold_filters_rankings_not_totals(self):
        self.write('a', 10)
        self.write('b', 30)
        report = self.scan(min_size=20)
        self.assertEqual(report['total_bytes'], 40)
        self.assertEqual(len(report['top_files']), 1)

    def test_empty_directory(self):
        self.assertEqual(self.scan()['total_bytes'], 0)
        self.assertEqual(self.scan()['status'], 'ok')

    def test_zero_byte_file(self):
        self.write('empty', 0)
        report = self.scan()
        self.assertEqual(report['files'], 1)
        self.assertEqual(report['types'][0]['percent'], 0)

    def test_hard_links_count_once(self):
        source = self.write('one', 75)
        try:
            os.link(source, self.root / 'two')
        except OSError as exc:
            self.skipTest(str(exc))
        report = self.scan()
        self.assertEqual(report['files'], 1)
        self.assertEqual(report['total_bytes'], 75)
        self.assertEqual(report['hardlinks_deduplicated'], 1)

    def test_symlink_cannot_escape_or_loop(self):
        self.write('inside', 10)
        try:
            (self.root / 'loop').symlink_to(self.root, target_is_directory=True)
            (self.root / 'outside').symlink_to(self.root.parent, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        report = self.scan()
        self.assertEqual(report['files'], 1)
        self.assertEqual(report['skipped_counts']['LINK_SKIPPED'], 2)

    def test_invalid_arguments(self):
        for kwargs in ({'top_n': 0}, {'top_n': True}, {'min_size': -1}, {'timeout': float('nan')}, {'max_entries': 0}, {'max_depth': 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(module.DiagnosisError):
                self.scan(**kwargs)

    def test_missing_path_and_non_directory(self):
        with self.assertRaises(module.DiagnosisError):
            module.scan(self.root / 'missing')
        file_path = self.write('file', 1)
        with self.assertRaises(module.DiagnosisError) as caught:
            module.scan(file_path)
        self.assertEqual(caught.exception.code, 'NOT_DIRECTORY')

    def test_allowed_root_boundary(self):
        folder = self.root / 'nested'
        folder.mkdir()
        self.assertEqual(module.scan(folder, allowed_root=self.root)['status'], 'ok')
        with self.assertRaises(module.DiagnosisError) as caught:
            module.scan(self.root, allowed_root=folder)
        self.assertEqual(caught.exception.code, 'OUTSIDE_ALLOWED_ROOT')

    def test_entry_limit_is_partial(self):
        for i in range(3):
            self.write(str(i), 4)
        report = self.scan(max_entries=1)
        self.assertEqual(report['status'], 'partial')
        self.assertEqual(report['files'], 1)
        self.assertIn('ENTRY_LIMIT', report['skipped_counts'])

    def test_depth_limit_is_partial(self):
        self.write('a/b/c/file', 4)
        report = self.scan(max_depth=1)
        self.assertEqual(report['status'], 'partial')
        self.assertIn('DEPTH_LIMIT', report['skipped_counts'])

    def test_timeout_is_partial(self):
        self.write('a', 1)
        with patch.object(module.time, 'monotonic', side_effect=[0, 50, 51]):
            report = self.scan(timeout=1)
        self.assertEqual(report['status'], 'partial')
        self.assertIn('TIME_LIMIT', report['skipped_counts'])

    def test_directory_error_is_recorded(self):
        with patch.object(module.os, 'scandir', side_effect=PermissionError('denied')):
            with self.assertRaises(module.DiagnosisError) as caught:
                self.scan()
        self.assertEqual(caught.exception.code, 'ROOT_UNREADABLE')

    def test_disappeared_file_is_partial(self):
        self.write('a', 3)
        class MissingEntry:
            name = 'a'
            def stat(self, **kwargs):
                raise FileNotFoundError('disappeared')
        class Iterator:
            def __init__(self):
                self.entries = iter([MissingEntry()])
            def __next__(self):
                return next(self.entries)
            def close(self):
                pass
        with patch.object(module.os, 'scandir', return_value=Iterator()):
            report = self.scan()
        self.assertEqual(report['status'], 'partial')
        self.assertIn('ENTRY_ERROR', report['skipped_counts'])

    @unittest.skipUnless(os.name == 'posix', 'Requires POSIX allocated-block accounting')
    def test_allocated_size_uses_stat_blocks(self):
        target = self.write('file', 13)
        report = module.scan(self.root, metric='allocated')
        self.assertEqual(report['total_bytes'], target.stat().st_blocks * 512)

    @unittest.skipUnless(os.name == 'posix', 'Requires POSIX FIFO')
    def test_special_files_skipped(self):
        os.mkfifo(self.root / 'fifo')
        report = self.scan()
        self.assertEqual(report['files'], 0)
        self.assertIn('SPECIAL_FILE', report['skipped_counts'])

    def test_cli_json_and_error_exit(self):
        self.write('file', 20)
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root), '--metric', 'apparent'], capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)['total_bytes'], 20)
        bad = subprocess.run([sys.executable, str(SCRIPT), str(self.root), '--top-n', '0'], capture_output=True, encoding='utf-8')
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(json.loads(bad.stdout)['error']['code'], 'INVALID_ARGUMENT')

    def test_cli_partial_exit(self):
        self.write('a', 1)
        self.write('b', 2)
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root), '--max-entries', '1'], capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 3)
        self.assertEqual(json.loads(result.stdout)['status'], 'partial')

    def test_chinese_report_and_readonly(self):
        target = self.write('中文文件.txt', 18)
        before = target.read_bytes(), target.stat().st_mtime_ns
        result = module.text_report(self.scan())
        self.assertIn('中文文件.txt', result)
        self.assertIn('大文件排行', result)
        self.assertEqual(before, (target.read_bytes(), target.stat().st_mtime_ns))


if __name__ == '__main__':
    unittest.main(verbosity=2)
