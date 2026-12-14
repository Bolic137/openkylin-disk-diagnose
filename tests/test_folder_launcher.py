from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from folder_launcher import directory_command


class FolderLauncherTests(unittest.TestCase):
    def test_peony_separate_arguments_preserve_special_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / '中文 folder & $(test)'
            folder.mkdir()
            with patch('folder_launcher.shutil.which', return_value='/usr/bin/peony'):
                program, args = directory_command(folder)
            self.assertEqual(program, '/usr/bin/peony')
            self.assertEqual(args, [str(folder.resolve())])

    def test_xdg_fallback_and_missing_launcher(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch('folder_launcher.shutil.which', side_effect=[None, '/usr/bin/xdg-open']):
                self.assertEqual(directory_command(temporary)[0], '/usr/bin/xdg-open')
            with patch('folder_launcher.shutil.which', return_value=None):
                with self.assertRaises(RuntimeError):
                    directory_command(temporary)
            with self.assertRaises((ValueError, OSError)):
                directory_command(Path(temporary) / 'missing')
            file = Path(temporary) / 'file'
            file.write_text('test')
            with self.assertRaises(ValueError):
                directory_command(file)
