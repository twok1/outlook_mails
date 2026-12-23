import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.utils.config import Config, get_app_root


class TestConfig(unittest.TestCase):

    def test_get_app_root_non_frozen(self):
        root = get_app_root()
        self.assertEqual(root.name, 'mails')
        self.assertTrue((root / 'run.py').exists())

    def test_get_app_root_frozen_uses_executable_dir(self):
        with patch('src.utils.config.sys.frozen', True, create=True), \
             patch('src.utils.config.sys.executable', r'C:\app\folder\mails.exe'):
            self.assertEqual(get_app_root(), Path(r'C:\app\folder'))

    def test_load_reads_ini(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'config_mails.ini').write_text(
                '[mails]\n'
                'START_LOCK = 25\n'
                'END_LOCK = 5\n'
                'START_NOTIFICATION = -7, -3, -1\n'
                'END_NOTIFICATION = -1, -2\n'
                '\n'
                '[files]\n'
                'TRIPS_BASE_PATH = C:\\Trips\\Base\n',
                encoding='utf-8',
            )
            with patch('src.utils.config.get_app_root', return_value=root):
                config = Config.load()

        self.assertEqual(config.app_root, root)
        self.assertEqual(config.data_path, root / 'data')
        self.assertEqual(config.trips_base_path, Path(r'C:\Trips\Base'))
        self.assertEqual(config.start_lock, 25)
        self.assertEqual(config.end_lock, 5)
        self.assertEqual(config.start_notification_offsets, [-7, -3, -1])
        self.assertEqual(config.end_notification_offsets, [-1, -2])

    def test_load_missing_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('src.utils.config.get_app_root', return_value=Path(tmp)):
                with self.assertRaises(FileNotFoundError):
                    Config.load()

    def test_config_is_frozen(self):
        config = Config(
            app_root=Path('a'),
            trips_base_path=Path('b'),
            data_path=Path('c'),
            start_lock=25,
            end_lock=5,
            start_notification_offsets=[],
            end_notification_offsets=[],
        )
        with self.assertRaises(Exception):
            config.start_lock = 1


if __name__ == '__main__':
    unittest.main()
