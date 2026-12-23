import os
import unittest
from unittest.mock import Mock, patch

from src.integrations.outlook.outlook_connector import OutlookConnector


class TestOutlookConnector(unittest.TestCase):

    @patch('src.integrations.outlook.outlook_connector.Account')
    @patch('src.integrations.outlook.outlook_connector.Configuration')
    @patch('src.integrations.outlook.outlook_connector.Credentials')
    @patch('src.integrations.outlook.outlook_connector.BaseProtocol')
    def test_connect_to_exchange(self, mock_base_protocol, mock_credentials,
                                  mock_configuration, mock_account):
        mock_credentials.return_value = 'credentials-object'
        mock_configuration.return_value = 'config-object'
        mock_account.return_value = 'account-object'

        with patch.dict(os.environ, {
            'EMAIL': 'user@example.com',
            'PASS': 'secret',
            'SERV': 'mail.example.com',
        }, clear=False):
            connector = OutlookConnector()

        self.assertEqual(connector.outlook, 'account-object')
        mock_credentials.assert_called_once_with(
            username='user@example.com', password='secret'
        )
        mock_configuration.assert_called_once_with(
            server='mail.example.com', credentials='credentials-object'
        )
        mock_account.assert_called_once_with(
            primary_smtp_address='user@example.com',
            config='config-object',
            autodiscover=False,
            access_type=unittest.mock.ANY,
        )
        self.assertIsNotNone(mock_base_protocol.HTTP_ADAPTER_CLS)

    @patch('src.integrations.outlook.outlook_connector.Account')
    @patch('src.integrations.outlook.outlook_connector.Credentials')
    @patch('src.integrations.outlook.outlook_connector.BaseProtocol')
    def test_missing_env_raises_runtime_error(
        self, mock_base_protocol, mock_credentials, mock_account
    ):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                OutlookConnector()
        mock_credentials.assert_not_called()
        mock_account.assert_not_called()

    @patch('src.integrations.outlook.outlook_connector.Account')
    @patch('src.integrations.outlook.outlook_connector.Credentials')
    @patch('src.integrations.outlook.outlook_connector.BaseProtocol')
    def test_partial_env_raises_runtime_error(
        self, mock_base_protocol, mock_credentials, mock_account
    ):
        with patch.dict(os.environ, {'EMAIL': 'user@example.com', 'PASS': 'secret'}, clear=True):
            with self.assertRaises(RuntimeError):
                OutlookConnector()
        mock_credentials.assert_not_called()


if __name__ == '__main__':
    unittest.main()
