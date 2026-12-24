import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.integrations.filesystem.processed_messages import ProcessedMessagesStorage


class TestProcessedMessagesStorage(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)
        self.storage = ProcessedMessagesStorage(settings=SimpleNamespace(data_path=self.tmpdir))
        self.file = self.tmpdir / 'processed_messages.json'

    def tearDown(self):
        self._tmp.cleanup()

    def _msg(self, message_id):
        return SimpleNamespace(message_id=message_id)

    def _raw(self):
        return json.loads(self.file.read_text(encoding='utf-8'))

    def test_creates_empty_json_on_init(self):
        self.assertTrue(self.file.exists())
        self.assertEqual(self._raw(), {})

    def test_mark_ok_stores_status_by_handler_name(self):
        self.storage.mark_ok([self._msg('1')], 'TripEmailParser')
        raw = self._raw()
        self.assertEqual(raw['1']['TripEmailParser']['status'], 'ok')
        self.assertIn('updated_at', raw['1']['TripEmailParser'])
        self.assertEqual(self.storage.get_handler_status('1', 'TripEmailParser'), 'ok')
        self.assertEqual(
            self.storage.get_message_status('1')['TripEmailParser']['status'], 'ok'
        )

    def test_mark_failed_stores_error(self):
        self.storage.mark_failed([self._msg('1')], 'TripEmailParser', 'ValueError: bad')
        raw = self._raw()
        self.assertEqual(raw['1']['TripEmailParser']['status'], 'failed')
        self.assertEqual(raw['1']['TripEmailParser']['error'], 'ValueError: bad')
        entry = self.storage.get_handler_entry('1', 'TripEmailParser')
        self.assertEqual(entry['error'], 'ValueError: bad')

    def test_mark_as_processed_alias(self):
        self.storage.mark_as_processed([self._msg('1')], 'TripEmailParser')
        self.assertEqual(self.storage.get_handler_status('1', 'TripEmailParser'), 'ok')

    def test_mark_keeps_other_handlers_statuses(self):
        msg = self._msg('1')
        self.storage.mark_ok([msg], 'TripEmailParser')
        self.storage.mark_failed([msg], 'CommandTripProcessor', 'ExchangeError')
        self.assertEqual(self.storage.get_handler_status('1', 'TripEmailParser'), 'ok')
        self.assertEqual(self.storage.get_handler_status('1', 'CommandTripProcessor'), 'failed')

    def test_filter_new_returns_missing_and_failed(self):
        msg_ok = self._msg('ok')
        msg_failed = self._msg('failed')
        msg_new = self._msg('new')
        self.storage.mark_ok([msg_ok], 'parser')
        self.storage.mark_failed([msg_failed], 'parser', 'err')
        result = self.storage.filter_new([msg_ok, msg_failed, msg_new], 'parser')
        self.assertEqual(result, [msg_failed, msg_new])

    def test_filter_pending_all_ok_excluded(self):
        msg = self._msg('1')
        self.storage.mark_ok([msg], 'parser')
        self.storage.mark_ok([msg], 'processor')
        self.assertEqual(self.storage.filter_pending([msg], ['parser', 'processor']), [])

    def test_filter_pending_processor_missing_or_failed_included(self):
        msg = self._msg('1')
        self.storage.mark_ok([msg], 'parser')
        self.assertEqual(
            self.storage.filter_pending([msg], ['parser', 'processor']),
            [msg],
        )
        self.storage.mark_failed([msg], 'processor', 'err')
        self.assertEqual(
            self.storage.filter_pending([msg], ['parser', 'processor']),
            [msg],
        )

    def test_filter_pending_terminal_parser_failure_skipped(self):
        msg = self._msg('1')
        self.storage.mark_failed([msg], 'parser', 'parse error')
        self.assertEqual(
            self.storage.filter_pending(
                [msg],
                ['parser', 'processor'],
                terminal_failed_handlers=('parser',),
            ),
            [],
        )
        # Если обработчик не terminal, письмо остаётся в очереди на повтор
        self.assertEqual(
            self.storage.filter_pending([msg], ['parser', 'processor']),
            [msg],
        )

    def test_mark_same_module_twice_keeps_single_status(self):
        msg = self._msg('1')
        self.storage.mark_ok([msg], 'Parser')
        self.storage.mark_ok([msg], 'Parser')
        self.assertEqual(list(self._raw()['1'].keys()), ['Parser'])
        self.assertEqual(self._raw()['1']['Parser']['status'], 'ok')

    def test_mark_empty_list_does_not_create_entries(self):
        self.storage.mark_ok([], 'Parser')
        self.assertEqual(self._raw(), {})

    def test_legacy_list_format_is_migrated_on_read(self):
        self.file.write_text(
            json.dumps({
                'm1': ['TripEmailParser'],
                'm2': ['AbsenceMailParser'],
                'm3': ['VacationMailParser'],
            }),
            encoding='utf-8',
        )
        msg1, msg2, msg3 = self._msg('m1'), self._msg('m2'), self._msg('m3')
        self.assertEqual(
            self.storage.filter_pending([msg1], ['TripEmailParser', 'CommandTripProcessor']), []
        )
        self.assertEqual(
            self.storage.filter_pending([msg2], ['AbsenceMailParser', 'VacationProcessor']), []
        )
        self.assertEqual(
            self.storage.filter_pending([msg3], ['VacationMailParser']), []
        )

    def test_intermediate_handler_names_are_migrated(self):
        self.file.write_text(
            json.dumps({
                'm1': {
                    'trip_parser': {'status': 'ok'},
                    'trip_processor': {'status': 'ok'},
                }
            }),
            encoding='utf-8',
        )
        self.assertEqual(
            self.storage.filter_pending(
                [self._msg('m1')],
                ['TripEmailParser', 'CommandTripProcessor'],
            ),
            [],
        )

    def test_new_format_after_mark_on_legacy_file(self):
        self.file.write_text(json.dumps({'m1': ['TripEmailParser']}), encoding='utf-8')
        self.storage.mark_failed([self._msg('m1')], 'CommandTripProcessor', 'err')
        raw = self._raw()
        self.assertEqual(raw['m1']['TripEmailParser']['status'], 'ok')
        self.assertEqual(raw['m1']['CommandTripProcessor']['status'], 'failed')

    def test_corrupted_json_treated_as_empty(self):
        self.file.write_text('not-json', encoding='utf-8')
        messages = [self._msg('1')]
        self.assertEqual(
            self.storage.filter_pending(messages, ['parser']), messages
        )
        self.storage.mark_ok(messages, 'parser')
        self.assertEqual(self._raw()['1']['parser']['status'], 'ok')

    def test_get_unknown_status_returns_none(self):
        self.assertIsNone(self.storage.get_handler_status('missing', 'parser'))
        self.assertIsNone(self.storage.get_handler_entry('missing', 'parser'))
        self.assertEqual(self.storage.get_message_status('missing'), {})

    def test_terminal_failed_status_skips_handler_on_next_run(self):
        msg = self._msg('1')
        self.storage.mark_failed([msg], 'VacationProcessor', 'err', terminal=True)
        self.assertEqual(
            self.storage.filter_pending([msg], ['AbsenceMailParser', 'VacationProcessor']),
            [],
        )

    def test_remove_message(self):
        msg = self._msg('1')
        self.storage.mark_ok([msg], 'parser')
        self.assertTrue(self.storage.remove_message('1'))
        self.assertFalse(self.storage.remove_message('1'))
        self.assertEqual(self.storage.get_message_status('1'), {})


if __name__ == '__main__':
    unittest.main()
