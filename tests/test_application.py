import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.application import Application


class ParserA:
    def run(self, messages):
        return ["parsed-a"]


class ParserB:
    def run(self, messages):
        return ["parsed-b"]


class TestApplication(unittest.TestCase):

    def _make_routes(self):
        route_a = SimpleNamespace(query="query-a", parser=ParserA(), processor=Mock())
        route_b = SimpleNamespace(query="query-b", parser=ParserB(), processor=Mock())
        return [route_a, route_b]

    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_init(self, mock_connector, mock_reader, mock_storage, mock_logging):
        app = Application()
        mock_logging.assert_called_once()
        mock_connector.assert_called_once_with()
        app.outlook = mock_connector.return_value
        mock_reader.assert_called_once_with(outlook=app.outlook)
        mock_storage.assert_called_once()
        self.assertEqual(app.mail_reader, mock_reader.return_value)
        self.assertEqual(app.processed_storage, mock_storage.return_value)

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_processes_new_messages_and_marks_them(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()

        messages_a = [Mock(name="msg-a"), Mock(name="msg-b")]
        messages_b = [Mock(name="msg-b2")]
        app.mail_reader.run.side_effect = [messages_a, messages_b]
        app.processed_storage.filter_new.side_effect = [[messages_a[0]], []]
        routes[0].parser.run = Mock(return_value=["parsed-a"])
        routes[1].parser.run = Mock(return_value=["parsed-b"])

        app.run()

        app.mail_reader.run.assert_has_calls([
            unittest.mock.call(query="query-a"),
            unittest.mock.call(query="query-b"),
        ])
        app.processed_storage.filter_new.assert_has_calls([
            unittest.mock.call(messages_a, "ParserA"),
            unittest.mock.call(messages_b, "ParserB"),
        ])
        routes[0].parser.run.assert_called_once_with([messages_a[0]])
        routes[0].processor.process.assert_called_once_with(["parsed-a"])
        routes[1].parser.run.assert_not_called()
        routes[1].processor.process.assert_not_called()
        app.processed_storage.mark_as_processed.assert_called_once_with(
            [messages_a[0]], "ParserA"
        )

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_continues_after_reader_error(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.mail_reader.run.side_effect = [RuntimeError("exchange error"), [Mock(name="msg-b")]]
        app.processed_storage.filter_new.return_value = []
        app.logger = Mock()

        app.run()

        self.assertEqual(app.mail_reader.run.call_count, 2)
        app.processed_storage.mark_as_processed.assert_not_called()
        app.logger.error.assert_called_once()

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_skips_processor_when_parser_returns_empty_but_marks_processed(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()[:1]
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        messages = [Mock(name="msg")]
        app.mail_reader.run.return_value = messages
        app.processed_storage.filter_new.return_value = messages
        routes[0].parser.run = Mock(return_value=[])

        app.run()

        routes[0].processor.process.assert_not_called()
        app.processed_storage.mark_as_processed.assert_called_once_with(messages, "ParserA")

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_passes_connector_and_settings_to_get_routes(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        mock_get_routes.return_value = []
        app = Application()
        app.run()
        mock_get_routes.assert_called_once()
        _, kwargs = mock_get_routes.call_args
        self.assertIs(kwargs['outlook_connector'], app.outlook)
        self.assertIn('settings', kwargs)


if __name__ == '__main__':
    unittest.main()
