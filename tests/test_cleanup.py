import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from cleanup import CleanupStore, candidates
from disk_diagnose import scan
from html_report import render_html


class FakeTrash:
    def __init__(self, home):
        self.root = home / '.fake-trash'
        self.root.mkdir()
        self.entries = {}
    def trash(self, path):
        target = self.root / str(len(self.entries))
        Path(path).rename(target)
        uri = 'trash:///' + target.name
        self.entries[uri] = target
        return uri
    def restore(self, uri, path, size):
        if Path(path).exists():
            raise ValueError('exists')
        self.entries.pop(uri).rename(path)


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name).resolve()
        self.downloads = self.home / 'Downloads'
        self.downloads.mkdir()
        self.backend = FakeTrash(self.home)
        self.store = CleanupStore(self.home / 'state/operations.sqlite3', self.backend, self.home)
    def tearDown(self):
        self.temp.cleanup()
    def file(self, name='old.deb', age=40):
        path = self.downloads / name
        path.write_bytes(b'x' * 4096)
        old = time.time() - age * 86400
        os.utime(path, (old, old))
        return path
    def preview(self):
        return candidates(self.downloads, home=self.home)
    def test_clear_all_records_keeps_original_and_trash_files(self):
        original = self.file()
        row = self.preview()['rows'][0]
        record_id = self.store.trash(row, self.downloads, 30)
        kept = self.file('keep.deb')
        trash_files = list(self.backend.root.iterdir())
        with self.store.connect() as db:
            db.executemany('INSERT INTO operations VALUES (?,?,?,?,?,?,?)', [('history-' + str(i), str(kept), 4096, '', 'restored', i, '') for i in range(505)])
        self.assertEqual(len(self.store.records()), 500)
        self.assertEqual(self.store.clear_records(), 506)
        self.assertEqual(self.store.records(), [])
        self.assertIsNone(self.store.record(record_id))
        self.assertEqual(kept.read_bytes(), b'x' * 4096)
        self.assertFalse(original.exists())
        self.assertEqual(list(self.backend.root.iterdir()), trash_files)
        self.assertEqual(trash_files[0].read_bytes(), b'x' * 4096)
        self.assertEqual(self.store.clear_records(), 0)
    def test_candidates_only_old_allowed_extensions(self):
        for name, age in [('old.deb', 40), ('old.iso', 31), ('new.rpm', 1), ('app.AppImage', 40), ('photo.zip', 40), ('future.deb', -1)]:
            self.file(name, age)
        self.assertEqual({Path(r['path']).name for r in self.preview()['rows']}, {'old.deb', 'old.iso'})
    def test_protected_and_outside_roots_rejected(self):
        (self.home / '.config').mkdir()
        for root in (self.home, self.home / '.config', self.home.parent):
            with self.assertRaises(ValueError):
                candidates(root, home=self.home)
    def test_hardlinks_excluded(self):
        file = self.file()
        os.link(file, self.downloads / 'second.deb')
        self.assertEqual(self.preview()['rows'], [])
    def test_changed_file_refused(self):
        file = self.file()
        row = self.preview()['rows'][0]
        file.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.store.trash(row, self.downloads, 30)
        self.assertTrue(file.exists())
    def test_trash_restore_and_audit(self):
        file = self.file()
        record = self.store.trash(self.preview()['rows'][0], self.downloads, 30)
        self.assertFalse(file.exists())
        self.assertEqual(self.store.records()[0]['state'], 'trashed')
        self.store.restore(record)
        self.assertEqual(file.read_bytes(), b'x' * 4096)
        self.assertEqual(self.store.records()[0]['state'], 'restored')
    def test_restore_refuses_collision(self):
        file = self.file()
        record = self.store.trash(self.preview()['rows'][0], self.downloads, 30)
        file.write_bytes(b'new content')
        with self.assertRaises(ValueError):
            self.store.restore(record)
        self.assertEqual(file.read_bytes(), b'new content')
    def test_failure_is_recorded(self):
        self.file()
        def failed(path):
            raise OSError('Trash unavailable')
        self.backend.trash = failed
        self.store.trash(self.preview()['rows'][0], self.downloads, 30)
        self.assertEqual(self.store.records()[0]['state'], 'failed')
    def test_pending_record_committed_before_trash(self):
        self.file()
        original = self.backend.trash
        def observe(path):
            self.assertEqual(self.store.records()[0]['state'], 'pending')
            return original(path)
        self.backend.trash = observe
        self.store.trash(self.preview()['rows'][0], self.downloads, 30)
    def test_candidate_cancel_is_partial(self):
        self.file()
        self.assertTrue(candidates(self.downloads, cancel=lambda: True, home=self.home)['partial'])
    def test_scan_cancel_retains_partial_results(self):
        self.file()
        report = scan(self.downloads, cancel=lambda: True)
        self.assertEqual(report['status'], 'partial')
        self.assertIn('CANCELLED', report['skipped_counts'])
    def test_html_escapes_paths(self):
        self.file('evil&file.deb')
        report = scan(self.downloads)
        report['root'] = '<script>alert(1)</script>ROOT'
        text = render_html(report)
        self.assertNotIn('<script>', text)
        self.assertIn('&lt;script&gt;', text)
        self.assertIn('evil&amp;file.deb', text)
    def test_symlink_excluded(self):
        target = self.file()
        try:
            (self.downloads / 'link.deb').symlink_to(target)
        except OSError:
            self.skipTest('Symlink permission unavailable')
        self.assertEqual(len(self.preview()['rows']), 1)
    def test_restore_parent_link_refused(self):
        file = self.file()
        record = self.store.trash(self.preview()['rows'][0], self.downloads, 30)
        self.downloads.rmdir()
        other = self.home / 'Other'
        other.mkdir()
        try:
            self.downloads.symlink_to(other, target_is_directory=True)
        except OSError:
            self.skipTest('Symlink permission unavailable')
        with self.assertRaises(ValueError):
            self.store.restore(record)
