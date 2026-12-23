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

    def test_creates_empty_json_on_init(self):
        self.assertTrue(self.file.exists())
        self.assertEqual(json.loads(self.file.read_text(encoding='utf-8')), {})

    def test_filter_new_returns_all_when_no_history(self):
        messages = [self._msg('1'), self._msg('2')]
        self.assertEqual(self.storage.filter_new(messages, 'Parser'), messages)

    def test_mark_as_processed_and_filter_new(self):
        messages = [self._msg('1'), self._msg('2')]
        self.storage.mark_as_processed(messages, 'Parser')
        self.assertEqual(self.storage.filter_new(messages, 'Parser'), [])
        new_message = self._msg('3')
        self.assertEqual(self.storage.filter_new([messages[0], new_message], 'Parser'), [new_message])
        self.assertEqual(self.storage.filter_new(messages, 'OtherParser'), messages)

    def test_mark_same_message_by_two_modules_keeps_both(self):
        self.storage.mark_as_processed([self._msg('1')], 'ParserA')
        self.storage.mark_as_processed([self._msg('1')], 'ParserB')
        self.assertEqual(
            json.loads(self.file.read_text(encoding='utf-8')),
            {'1': ['ParserA', 'ParserB']},
        )

    def test_mark_same_module_twice_does_not_duplicate(self):
        msg = self._msg('1')
        self.storage.mark_as_processed([msg], 'Parser')
        self.storage.mark_as_processed([msg], 'Parser')
        self.assertEqual(
            json.loads(self.file.read_text(encoding='utf-8')),
            {'1': ['Parser']},
        )

    def test_mark_empty_list_does_not_create_entries(self):
        self.storage.mark_as_processed([], 'Parser')
        self.assertEqual(json.loads(self.file.read_text(encoding='utf-8')), {})

    def test_corrupted_json_treated_as_empty(self):
        self.file.write_text('not-json', encoding='utf-8')
        messages = [self._msg('1')]
        self.assertEqual(self.storage.filter_new(messages, 'Parser'), messages)
        self.storage.mark_as_processed(messages, 'Parser')
        self.assertEqual(
            json.loads(self.file.read_text(encoding='utf-8')),
            {'1': ['Parser']},
        )


if __name__ == '__main__':
    unittest.main()
