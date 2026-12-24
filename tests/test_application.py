import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from src.application import Application


class ParserA:
    name = 'ParserA'

    def run(self, messages):
        return ["parsed-a"]


class ParserB:
    name = 'ParserB'

    def run(self, messages):
        return ["parsed-b"]


class TestApplication(unittest.TestCase):

    def _make_routes(self):
        proc_a = Mock()
        proc_a.name = 'proc_a'
        proc_b = Mock()
        proc_b.name = 'proc_b'
        route_a = SimpleNamespace(query="query-a", parser=ParserA(), processor=proc_a)
        route_b = SimpleNamespace(query="query-b", parser=ParserB(), processor=proc_b)
        return [route_a, route_b]

    def _msg(self, message_id):
        return SimpleNamespace(message_id=message_id)

    @patch('src.application.ErrorArchive')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_init(self, mock_connector, mock_reader, mock_storage,
                  mock_logging, mock_error_archive):
        app = Application()
        mock_logging.assert_called_once()
        mock_connector.assert_called_once_with()
        self.assertEqual(app.outlook, mock_connector.return_value)
        mock_reader.assert_called_once_with(outlook=app.outlook)
        mock_storage.assert_called_once()
        self.assertEqual(app.mail_reader, mock_reader.return_value)
        self.assertEqual(app.processed_storage, mock_storage.return_value)
        mock_error_archive.assert_called_once()

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_processes_new_messages_and_marks_handlers(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.logger = Mock()

        msg_a = self._msg("msg-a")
        msg_b = self._msg("msg-b")
        app.mail_reader.run.side_effect = [[msg_a], [msg_b]]
        app.processed_storage.filter_pending.side_effect = [[msg_a], []]
        routes[0].parser.run = Mock(return_value=["parsed-a"])
        routes[1].parser.run = Mock(return_value=["parsed-b"])

        self.assertTrue(app.run())

        app.mail_reader.run.assert_has_calls([
            call(query="query-a"),
            call(query="query-b"),
        ])
        app.processed_storage.filter_pending.assert_has_calls([
            call([msg_a], ["ParserA", "proc_a"], terminal_failed_handlers=("ParserA",)),
            call([msg_b], ["ParserB", "proc_b"], terminal_failed_handlers=("ParserB",)),
        ])
        routes[0].parser.run.assert_called_once_with([msg_a])
        routes[0].processor.process.assert_called_once_with(["parsed-a"])
        routes[1].parser.run.assert_not_called()
        routes[1].processor.process.assert_not_called()
        self.assertEqual(
            app.processed_storage.mark_ok.call_args_list,
            [
                call([msg_a], "ParserA"),
                call([msg_a], "proc_a"),
            ],
        )
        app.processed_storage.mark_failed.assert_not_called()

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
        app.mail_reader.run.side_effect = [RuntimeError("exchange error"), []]
        app.processed_storage.filter_pending.return_value = []
        app.logger = Mock()

        self.assertFalse(app.run())

        self.assertEqual(app.mail_reader.run.call_count, 2)
        app.processed_storage.mark_ok.assert_not_called()
        app.logger.error.assert_called_once()

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_parser_returns_empty_archives_and_marks_failed(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()[:1]
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.error_archive = Mock()
        app.logger = Mock()
        msg = self._msg("msg")
        app.mail_reader.run.return_value = [msg]
        app.processed_storage.filter_pending.return_value = [msg]
        routes[0].parser.run = Mock(return_value=[])

        self.assertFalse(app.run())

        routes[0].processor.process.assert_not_called()
        app.error_archive.save.assert_called_once_with(
            "ParserA", msg, "Парсер не вернул результат (письмо не распознано)"
        )
        app.processed_storage.mark_failed.assert_called_once_with(
            [msg],
            "ParserA",
            "Парсер не вернул результат (письмо не распознано)",
            terminal=True,
        )
        app.processed_storage.mark_ok.assert_not_called()

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_processor_reports_item_failures_archived_and_terminal(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()[:1]
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.error_archive = Mock()
        app.logger = Mock()
        good = self._msg("good")
        bad = self._msg("bad")
        app.mail_reader.run.return_value = [good, bad]
        app.processed_storage.filter_pending.return_value = [good, bad]
        routes[0].parser.run = Mock(return_value=[
            SimpleNamespace(email_id="good"),
            SimpleNamespace(email_id="bad"),
        ])
        routes[0].processor.failures = {
            "bad": "Не найден период отсутствия для создания события календаря"
        }

        self.assertFalse(app.run())

        app.error_archive.save.assert_called_once_with(
            "proc_a",
            bad,
            "Не найден период отсутствия для создания события календаря",
        )
        app.processed_storage.mark_failed.assert_called_once_with(
            [bad],
            "proc_a",
            "Не найден период отсутствия для создания события календаря",
            terminal=True,
        )
        self.assertIn(call([good, bad], "ParserA"), app.processed_storage.mark_ok.call_args_list)
        self.assertIn(call([good], "proc_a"), app.processed_storage.mark_ok.call_args_list)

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
        self.assertTrue(app.run())
        mock_get_routes.assert_called_once()
        _, kwargs = mock_get_routes.call_args
        self.assertIs(kwargs['outlook_connector'], app.outlook)
        self.assertIn('settings', kwargs)

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_processor_error_marks_failed_and_continues_other_routes(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.logger = Mock()
        msg_a = self._msg("msg-a")
        msg_b = self._msg("msg-b")
        app.mail_reader.run.side_effect = [[msg_a], [msg_b]]
        app.processed_storage.filter_pending.side_effect = [[msg_a], [msg_b]]
        routes[0].parser.run = Mock(return_value=["bad-parsed"])
        routes[0].processor.process.side_effect = RuntimeError("processor error")
        routes[1].parser.run = Mock(return_value=["good-parsed"])

        self.assertFalse(app.run())

        routes[0].processor.process.assert_called_once_with(["bad-parsed"])
        routes[1].processor.process.assert_called_once_with(["good-parsed"])
        self.assertIn(call([msg_a], "ParserA"), app.processed_storage.mark_ok.call_args_list)
        self.assertIn(call([msg_b], "ParserB"), app.processed_storage.mark_ok.call_args_list)
        self.assertIn(call([msg_b], "proc_b"), app.processed_storage.mark_ok.call_args_list)
        app.processed_storage.mark_failed.assert_called_once_with(
            [msg_a], "proc_a", "RuntimeError: processor error"
        )
        app.logger.error.assert_called_once()

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_returns_false_on_mark_ok_error(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()[:1]
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.logger = Mock()
        msg = self._msg("msg")
        app.mail_reader.run.return_value = [msg]
        app.processed_storage.filter_pending.return_value = [msg]
        routes[0].parser.run = Mock(return_value=["parsed"])
        app.processed_storage.mark_ok.side_effect = OSError("disk full")

        self.assertFalse(app.run())
        self.assertGreaterEqual(app.logger.error.call_count, 1)

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_parser_partial_failure_archived_and_marked_failed(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()[:1]
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.error_archive = Mock()
        app.logger = Mock()
        good = self._msg("good")
        bad = self._msg("bad")
        app.mail_reader.run.return_value = [good, bad]
        app.processed_storage.filter_pending.return_value = [good, bad]
        routes[0].parser.failures = {"bad": "ValueError: broken"}
        routes[0].parser.run = Mock(return_value=["parsed-good"])

        self.assertFalse(app.run())

        app.error_archive.save.assert_called_once_with(
            "ParserA", bad, "ValueError: broken"
        )
        app.processed_storage.mark_failed.assert_called_once_with(
            [bad], "ParserA", "ValueError: broken", terminal=True
        )
        routes[0].processor.process.assert_called_once_with(["parsed-good"])
        self.assertEqual(
            [c for c in app.processed_storage.mark_ok.call_args_list],
            [call([good], "ParserA"), call([good], "proc_a")],
        )

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_parser_exception_archives_all_and_skips_processor(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()[:1]
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.error_archive = Mock()
        app.logger = Mock()
        msg1, msg2 = self._msg("1"), self._msg("2")
        app.mail_reader.run.return_value = [msg1, msg2]
        app.processed_storage.filter_pending.return_value = [msg1, msg2]
        routes[0].parser.run = Mock(side_effect=RuntimeError("parser crash"))

        self.assertFalse(app.run())

        self.assertEqual(app.error_archive.save.call_count, 2)
        self.assertEqual(app.processed_storage.mark_failed.call_count, 2)
        for msg in (msg1, msg2):
            app.processed_storage.mark_failed.assert_any_call(
                [msg], "ParserA", "RuntimeError: parser crash", terminal=True
            )
        app.processed_storage.mark_ok.assert_not_called()
        routes[0].processor.process.assert_not_called()

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_run_fails_on_duplicate_handler_names(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()
        routes[0].processor.name = 'ParserA'
        mock_get_routes.return_value = routes
        app = Application()
        app.logger = Mock()
        app.mail_reader = Mock()
        app.processed_storage = Mock()

        self.assertFalse(app.run())
        app.logger.error.assert_called_once()
        app.mail_reader.run.assert_not_called()

    @patch('src.application.get_routes')
    @patch('src.application.setup_logging')
    @patch('src.application.ProcessedMessagesStorage')
    @patch('src.application.EmailReader')
    @patch('src.application.OutlookConnector')
    def test_archive_failure_does_not_mark_parser_failed(
        self, mock_connector, mock_reader, mock_storage, mock_logging, mock_get_routes
    ):
        routes = self._make_routes()[:1]
        mock_get_routes.return_value = routes
        app = Application()
        app.mail_reader = Mock()
        app.processed_storage = Mock()
        app.error_archive = Mock()
        app.error_archive.save.side_effect = OSError("disk error")
        app.logger = Mock()
        bad = self._msg("bad")
        app.mail_reader.run.return_value = [bad]
        app.processed_storage.filter_pending.return_value = [bad]
        routes[0].parser.failures = {"bad": "ValueError: broken"}
        routes[0].parser.run = Mock(return_value=[])

        self.assertFalse(app.run())

        app.processed_storage.mark_failed.assert_not_called()
        self.assertGreaterEqual(app.logger.error.call_count, 1)


if __name__ == '__main__':
    unittest.main()

