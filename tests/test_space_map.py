import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from disk_diagnose import scan, DiagnosisError
from treemap_layout import layout, visible_children


class SpaceMapTests(unittest.TestCase):
    def test_index_includes_files_excluded_from_rankings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'nested').mkdir()
            (root / 'nested/a').write_bytes(b'a' * 30)
            (root / 'b').write_bytes(b'b' * 70)
            report = scan(root, top_n=1, min_size=999, metric='apparent', map_limit=100)
            tree = report['space_map']['root']
            self.assertEqual(report['top_files'], [])
            self.assertEqual(tree['bytes'], 100)
            self.assertEqual(sum(item['bytes'] for item in tree['children']), 100)
            directory = next(item for item in tree['children'] if item['kind'] == 'directory')
            self.assertEqual(directory['bytes'], 30)
            self.assertEqual(directory['children'][0]['bytes'], 30)

    def test_index_budget_preserves_remainder_and_default_stays_small(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for index in range(10):
                (root / str(index)).write_bytes(b'x' * 10)
            report = scan(root, metric='apparent', map_limit=3)
            self.assertTrue(report['space_map']['limited'])
            self.assertEqual(report['space_map']['nodes'], 3)
            children = visible_children(report['space_map']['root'])
            self.assertEqual(sum(item['bytes'] for item in children), 100)
            self.assertEqual(children[-1]['kind'], 'other')
            self.assertNotIn('space_map', scan(root))
            with self.assertRaises(DiagnosisError):
                scan(root, map_limit=True)

    def test_layout_areas_and_nonoverlap(self):
        items = [{'path': str(i), 'bytes': value, 'kind': 'file'} for i, value in enumerate([450, 350, 200, 1])]
        boxes = layout(items, 5, 9, 800, 500)
        total = sum(item['bytes'] for item in items)
        for item, (x, y, w, h) in boxes:
            self.assertAlmostEqual(w * h, 400000 * item['bytes'] / total)
            self.assertGreaterEqual(x, 5)
            self.assertGreaterEqual(y, 9)
            for other, (ox, oy, ow, oh) in boxes:
                if other is item:
                    continue
                self.assertLessEqual(min(x+w, ox+ow)-max(x, ox), 1e-8) if min(y+h, oy+oh) > max(y, oy)+1e-8 else None

    def test_display_limit_keeps_whole_total(self):
        root = {'bytes': 100, 'children': [{'path': str(i), 'bytes': 10} for i in range(10)]}
        selected = visible_children(root, 2)
        self.assertEqual([item['bytes'] for item in selected], [10, 10, 80])
