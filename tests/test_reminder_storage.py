import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from src.integrations.filesystem.reminder_storage import ReminderStorage
from src.models import Reminder


class TestReminderStorage(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)
        self.storage = ReminderStorage(settings=SimpleNamespace(data_path=self.tmpdir))
        self.file = self.tmpdir / 'existing_reminds.json'

    def tearDown(self):
        self._tmp.cleanup()

    def _rem(self, date=datetime(2024, 1, 8), subject='subject', text='text'):
        return Reminder(reminder_date=date, subject=subject, text=text)

    def test_creates_empty_storage_on_init(self):
        self.assertTrue(self.file.exists())
        self.assertEqual(json.loads(self.file.read_text(encoding='utf-8')), [])

    def test_add_and_get_reminder(self):
        reminder = self._rem()
        reminder.reminder_id = 'event-1'
        self.assertTrue(self.storage.add_reminder(reminder))
        loaded = self.storage.get_all_reminders()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].reminder_date, datetime(2024, 1, 8))
        self.assertEqual(loaded[0].subject, 'subject')
        self.assertEqual(loaded[0].text, 'text')
        self.assertEqual(loaded[0].reminder_id, 'event-1')

    def test_add_duplicate_returns_false(self):
        self.assertTrue(self.storage.add_reminder(self._rem()))
        self.assertFalse(self.storage.add_reminder(self._rem(text='other text')))
        self.assertEqual(len(self.storage.get_all_reminders()), 1)

    def test_same_subject_different_date_allowed(self):
        self.assertTrue(self.storage.add_reminder(self._rem(date=datetime(2024, 1, 8))))
        self.assertTrue(self.storage.add_reminder(self._rem(date=datetime(2024, 1, 9))))
        self.assertEqual(len(self.storage.get_all_reminders()), 2)

    def test_same_date_different_subject_allowed(self):
        self.assertTrue(self.storage.add_reminder(self._rem(subject='a')))
        self.assertTrue(self.storage.add_reminder(self._rem(subject='b')))
        self.assertEqual(len(self.storage.get_all_reminders()), 2)

    def test_add_reminders_returns_added_count(self):
        reminders = [self._rem(subject='a'), self._rem(subject='b'), self._rem(subject='a')]
        self.assertEqual(self.storage.add_reminders(reminders), 2)

    def test_remove_reminder(self):
        reminder = self._rem()
        self.storage.add_reminder(reminder)
        self.assertTrue(self.storage.remove_reminder(reminder))
        self.assertFalse(self.storage.remove_reminder(reminder))
        self.assertEqual(self.storage.get_all_reminders(), [])

    def test_remove_reminders_returns_removed_count(self):
        self.storage.add_reminders([self._rem(subject='a'), self._rem(subject='b')])
        removed = self.storage.remove_reminders([
            self._rem(subject='a'),
            self._rem(subject='missing'),
        ])
        self.assertEqual(removed, 1)
        self.assertEqual([r.subject for r in self.storage.get_all_reminders()], ['b'])

    def test_clear(self):
        self.storage.add_reminder(self._rem())
        self.storage.clear()
        self.assertEqual(self.storage.get_all_reminders(), [])

    def test_get_reminder_key(self):
        self.assertEqual(
            self.storage.get_reminder_key(self._rem()),
            ('2024-01-08', 'subject'),
        )

    def test_get_reminders_to_add(self):
        existing = self._rem(subject='existing')
        self.storage.add_reminder(existing)
        new = self._rem(subject='new')
        to_add = self.storage.get_reminders_to_add([existing, new])
        self.assertEqual(to_add, [new])

    def test_get_reminders_to_remove(self):
        existing = self._rem(subject='existing')
        current = self._rem(subject='current')
        self.storage.add_reminder(existing)
        to_remove = self.storage.get_reminders_to_remove([current])
        self.assertEqual([r.subject for r in to_remove], ['existing'])

    def test_corrupted_json_returns_empty_list(self):
        self.file.write_text('broken', encoding='utf-8')
        self.assertEqual(self.storage.get_all_reminders(), [])

    def test_invalid_record_is_skipped(self):
        self.file.write_text(
            json.dumps([
                {'date': 'not-a-date', 'subject': 'bad', 'text': 'x'},
                {'date': '2024-01-08', 'subject': 'good', 'text': 'x'},
            ]),
            encoding='utf-8',
        )
        loaded = self.storage.get_all_reminders()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].subject, 'good')


if __name__ == '__main__':
    unittest.main()
