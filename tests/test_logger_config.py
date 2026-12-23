import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.utils.logger_config import setup_logging


class TestLoggerConfig(unittest.TestCase):

    @patch('src.utils.logger_config.logging.info')
    @patch('src.utils.logger_config.logging.StreamHandler')
    @patch('src.utils.logger_config.logging.FileHandler')
    @patch('src.utils.logger_config.logging.basicConfig')
    def test_setup_logging(self, mock_basic, mock_file_handler, mock_stream_handler, mock_info):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            setup_logging(app_root=root)
            log_dir = root / 'logs'
            self.assertTrue(log_dir.is_dir())
        mock_file_handler.assert_called_once_with(
            log_dir / 'app.log', encoding='utf-8'
        )
        mock_stream_handler.assert_called_once()
        mock_basic.assert_called_once()
        kwargs = mock_basic.call_args.kwargs
        self.assertEqual(kwargs['level'], logging.INFO)
        self.assertEqual(
            kwargs['handlers'],
            [mock_file_handler.return_value, mock_stream_handler.return_value],
        )
        mock_info.assert_called_once()


if __name__ == '__main__':
    unittest.main()
