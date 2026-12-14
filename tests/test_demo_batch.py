import os
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from cleanup import CleanupStore, candidates
from cleanup_batch import run_batch
from make_demo import create_demo
from test_cleanup import FakeTrash


class DemoBatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name).resolve()
        self.demo = create_demo(self.home / 'Demo & samples', cleanup=True)
        self.preview = candidates(self.demo, home=self.home)
        self.store = CleanupStore(self.home / 'state.sqlite3', FakeTrash(self.home), self.home)
    def tearDown(self):
        self.temp.cleanup()
    def test_demo_has_two_old_candidates(self):
        self.assertEqual(len(self.preview['rows']), 2)
        self.assertEqual(sum(row['bytes'] for row in self.preview['rows']), 16 * 1048576)
        self.assertEqual(len(list(self.demo.rglob('*.*'))), 9)
    def test_existing_directory_never_overwritten(self):
        marker = self.demo / 'personal.txt'
        marker.write_text('keep')
        with self.assertRaises(FileExistsError):
            create_demo(self.demo, cleanup=True)
        self.assertEqual(marker.read_text(), 'keep')
    def test_mixed_outcomes_are_counted_from_records(self):
        rows = self.preview['rows']
        Path(rows[1]['path']).write_bytes(b'changed after preview')
        result = run_batch(rows, self.preview, self.store)
        self.assertEqual((result['succeeded'], result['failed'], result['cancelled']), (1, 1, 0))
        self.assertEqual(result['moved_bytes'], rows[0]['bytes'])
        self.assertIn(rows[1]['path'], result['details'][0])
    def test_failed_backend_not_reported_as_success(self):
        def failed(path):
            raise OSError('system Trash unavailable')
        self.store.backend.trash = failed
        result = run_batch(self.preview['rows'], self.preview, self.store)
        self.assertEqual((result['succeeded'], result['failed'], result['moved_bytes']), (0, 2, 0))
    def test_cancel_preserves_unprocessed_files(self):
        result = run_batch(self.preview['rows'], self.preview, self.store, cancelled=lambda: True)
        self.assertEqual(result['cancelled'], 2)
        self.assertFalse(self.store.records())
        self.assertTrue(all(Path(row['path']).exists() for row in self.preview['rows']))
    def test_cancel_after_first_move(self):
        calls = iter([False, True])
        result = run_batch(self.preview['rows'], self.preview, self.store, cancelled=lambda: next(calls))
        self.assertEqual((result['succeeded'], result['failed'], result['cancelled']), (1, 0, 1))


if __name__ == '__main__':
    unittest.main()
