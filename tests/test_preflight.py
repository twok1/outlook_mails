import os
import unittest
from unittest.mock import patch

from src.preflight import check_server_available, load_mail_server


class TestPreflight(unittest.TestCase):

    @patch('src.preflight.socket.create_connection')
    def test_server_available(self, mock_connect):
        mock_connect.return_value.__enter__.return_value = object()
        self.assertTrue(check_server_available('10.0.0.1'))
        mock_connect.assert_called_once_with(('10.0.0.1', 443), timeout=3.0)

    @patch('src.preflight.socket.create_connection', side_effect=OSError('timeout'))
    def test_server_unavailable(self, mock_connect):
        self.assertFalse(check_server_available('10.0.0.1'))
        mock_connect.assert_called_once()

    @patch('src.preflight.load_dotenv')
    def test_load_mail_server_from_env(self, mock_load_dotenv):
        with patch.dict(os.environ, {'SERV': ' mail.example.local '}, clear=False):
            self.assertEqual(load_mail_server(), 'mail.example.local')

    @patch('src.preflight.load_dotenv')
    def test_load_mail_server_missing_raises(self, mock_load_dotenv):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                load_mail_server()


if __name__ == '__main__':
    unittest.main()
