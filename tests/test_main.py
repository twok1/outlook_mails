import importlib
import unittest
from unittest.mock import Mock, patch

main_module = importlib.import_module('src.main')


class TestMain(unittest.TestCase):

    @patch.object(main_module, '_setup_early_logging')
    @patch('src.preflight.load_mail_server', return_value='195.146.84.67')
    @patch('src.preflight.check_server_available', return_value=True)
    @patch('src.application.Application')
    def test_success_flow(self, mock_app_cls, mock_check, mock_load, mock_logging):
        app = mock_app_cls.return_value
        result = main_module.main()
        self.assertEqual(result, 0)
        mock_check.assert_called_once_with('195.146.84.67')
        mock_app_cls.assert_called_once_with()
        app.run.assert_called_once_with()

    @patch.object(main_module, '_setup_early_logging')
    @patch('src.preflight.load_mail_server', return_value='195.146.84.67')
    @patch('src.preflight.check_server_available', return_value=False)
    @patch('src.application.Application')
    def test_unavailable_server_returns_1_without_application(
        self, mock_app_cls, mock_check, mock_load, mock_logging
    ):
        self.assertEqual(main_module.main(), 1)
        mock_check.assert_called_once_with('195.146.84.67')
        mock_app_cls.assert_not_called()

    @patch.object(main_module, '_setup_early_logging')
    @patch('src.preflight.load_mail_server', side_effect=RuntimeError('no SERV'))
    @patch('src.preflight.check_server_available')
    @patch('src.application.Application')
    def test_missing_server_config_returns_1(
        self, mock_app_cls, mock_check, mock_load, mock_logging
    ):
        self.assertEqual(main_module.main(), 1)
        mock_check.assert_not_called()
        mock_app_cls.assert_not_called()

    @patch.object(main_module, '_setup_early_logging')
    @patch('src.preflight.load_mail_server', return_value='195.146.84.67')
    @patch('src.preflight.check_server_available', return_value=True)
    @patch('src.application.Application')
    def test_application_error_returns_1(self, mock_app_cls, mock_check, mock_load, mock_logging):
        mock_app_cls.return_value.run.side_effect = RuntimeError('boom')
        self.assertEqual(main_module.main(), 1)

    @patch.object(main_module, '_setup_early_logging')
    @patch('src.preflight.load_mail_server', return_value='195.146.84.67')
    @patch('src.preflight.check_server_available', return_value=True)
    @patch('src.application.Application')
    def test_partial_application_failure_returns_1(
        self, mock_app_cls, mock_check, mock_load, mock_logging
    ):
        mock_app_cls.return_value.run.return_value = False
        self.assertEqual(main_module.main(), 1)

    @patch('src.main.logging.basicConfig')
    @patch('src.main.logging.FileHandler')
    def test_setup_early_logging_creates_log_dir_and_configures_handlers(
        self, mock_file_handler, mock_basic
    ):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(main_module, 'APP_ROOT', Path(tmp)):
                main_module._setup_early_logging()
            self.assertTrue((Path(tmp) / 'logs').is_dir())
        mock_file_handler.assert_called_once()
        mock_basic.assert_called_once()
        kwargs = mock_basic.call_args.kwargs
        self.assertEqual(kwargs['level'], 20)
        self.assertGreaterEqual(len(kwargs['handlers']), 1)


if __name__ == '__main__':
    unittest.main()
