import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from src.integrations.filesystem.calendar_event_storage import CalendarEventStorage


class TestCalendarEventStorage(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)
        self.storage = CalendarEventStorage(settings=SimpleNamespace(data_path=self.tmpdir))
        self.file = self.tmpdir / 'existing_events.json'
        self.start = datetime(2024, 1, 10)
        self.end = datetime(2024, 1, 15)

    def tearDown(self):
        self._tmp.cleanup()

    def test_creates_empty_file(self):
        self.assertTrue(self.file.exists())
        self.assertEqual(json.loads(self.file.read_text(encoding='utf-8')), {})

    def test_add_and_get_event_id(self):
        added = self.storage.add_event(
            'mail-1', self.start, self.end, 'Отсутствие Иванов', 'event-1'
        )
        self.assertTrue(added)
        self.assertEqual(
            self.storage.get_event_id(
                'mail-1', self.start, self.end, 'Отсутствие Иванов'
            ),
            'event-1',
        )
    def test_add_duplicate_returns_false_and_keeps_id(self):
        self.storage.add_event('mail-1', self.start, self.end, 'subj', 'event-1')
        added = self.storage.add_event('mail-1', self.start, self.end, 'subj', 'event-2')
        self.assertFalse(added)
        self.assertEqual(
            self.storage.get_event_id('mail-1', self.start, self.end, 'subj'),
            'event-1',
        )

    def test_different_key_not_found(self):
        self.storage.add_event('mail-1', self.start, self.end, 'subj', 'event-1')
        self.assertIsNone(
            self.storage.get_event_id('mail-2', self.start, self.end, 'subj')
        )
        self.assertIsNone(
            self.storage.get_event_id('mail-1', self.start, self.end, 'other')
        )
        self.assertIsNone(
            self.storage.get_event_id(
                'mail-1', datetime(2024, 2, 1), self.end, 'subj'
            )
        )

    def test_clear(self):
        self.storage.add_event('mail-1', self.start, self.end, 'subj', 'event-1')
        self.storage.clear()
        self.assertIsNone(
            self.storage.get_event_id('mail-1', self.start, self.end, 'subj')
        )
        self.assertEqual(json.loads(self.file.read_text(encoding='utf-8')), {})

    def test_corrupted_json_treated_as_empty(self):
        self.file.write_text('broken', encoding='utf-8')
        self.assertIsNone(
            self.storage.get_event_id('mail-1', self.start, self.end, 'subj')
        )
        self.storage.add_event('mail-1', self.start, self.end, 'subj', 'event-1')
        self.assertEqual(
            self.storage.get_event_id('mail-1', self.start, self.end, 'subj'),
            'event-1',
        )


if __name__ == '__main__':
    unittest.main()
