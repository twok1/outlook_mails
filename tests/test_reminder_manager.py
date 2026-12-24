import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from src.integrations.outlook.reminder_manager_outlook import ReminderManager
from src.models import Reminder


class TestReminderManager(unittest.TestCase):

    def setUp(self):
        self.account = Mock()
        self.account.default_timezone = timezone.utc
        self.account.calendar = Mock()
        self.outlook = SimpleNamespace(outlook=self.account)
        self.storage = Mock()
        self.storage.add_reminders.return_value = 1
        with patch('src.integrations.outlook.reminder_manager_outlook.ReminderStorage',
                   return_value=self.storage) as mock_storage_cls:
            self.manager = ReminderManager(outlook=self.outlook)
        self.mock_storage_cls = mock_storage_cls

    def _reminder(self, date=datetime(2024, 1, 8), subject='subject', text='text'):
        return Reminder(reminder_date=date, subject=subject, text=text)

    def test_init_creates_storage(self):
        self.assertIs(self.manager.account, self.account)
        self.assertIs(self.manager.storage, self.storage)
        self.mock_storage_cls.assert_called_once()

    @patch('src.integrations.outlook.reminder_manager_outlook.EWSDateTime')
    @patch('src.integrations.outlook.reminder_manager_outlook.Body')
    @patch('src.integrations.outlook.reminder_manager_outlook.CalendarItem')
    def test_make_reminds_creates_events_and_stores_ids(
        self, mock_item_cls, mock_body, mock_ews_dt
    ):
        mock_ews_dt.from_datetime.side_effect = lambda dt: dt
        events = [Mock(), Mock()]
        events[0].id = 'id-1'
        events[1].id = 'id-2'
        mock_item_cls.side_effect = events

        reminders = [
            self._reminder(date=datetime(2024, 1, 8)),
            self._reminder(date=datetime(2024, 1, 9, tzinfo=timezone.utc)),
        ]
        self.manager._make_reminds(reminders)

        self.assertEqual(mock_item_cls.call_count, 2)
        first_kwargs = mock_item_cls.call_args_list[0].kwargs
        self.assertEqual(first_kwargs['start'], datetime(2024, 1,8, tzinfo=timezone.utc))
        self.assertTrue(first_kwargs['is_all_day'])
        self.assertTrue(first_kwargs['reminder_is_set'])
        self.assertEqual(first_kwargs['reminder_minutes_before_start'], 15)
        self.assertEqual(first_kwargs['subject'], 'subject')
        mock_body.assert_called()
        for event in events:
            event.save.assert_called_once_with(send_meeting_invitations='SendToNone')
        self.assertEqual(reminders[0].reminder_id, 'id-1')
        self.assertEqual(reminders[1].reminder_id, 'id-2')
        self.assertEqual(
            self.storage.add_reminder.call_args_list,
            [call(reminders[0]), call(reminders[1])],
        )
        self.storage.add_reminders.assert_not_called()
        self.storage.add_reminder.assert_has_calls([call(reminders[0]), call(reminders[1])])

    @patch('src.integrations.outlook.reminder_manager_outlook.EWSDateTime')
    @patch('src.integrations.outlook.reminder_manager_outlook.Body')
    @patch('src.integrations.outlook.reminder_manager_outlook.CalendarItem')
    def test_make_reminds_continues_after_error(self, mock_item_cls, mock_body, mock_ews_dt):
        mock_ews_dt.from_datetime.side_effect = lambda dt: dt
        good_event = Mock()
        good_event.id = 'id-good'
        mock_item_cls.side_effect = [RuntimeError('fail'), good_event]
        reminders = [
            self._reminder(subject='broken'),
            self._reminder(subject='good', date=datetime(2024, 1, 10)),
        ]

        with self.assertRaises(RuntimeError):
            self.manager._make_reminds(reminders)

        self.assertIsNone(reminders[0].reminder_id)
        self.assertEqual(reminders[1].reminder_id, 'id-good')
        self.storage.add_reminder.assert_called_once_with(reminders[1])

    @patch('src.integrations.outlook.reminder_manager_outlook.EWSDateTime')
    @patch('src.integrations.outlook.reminder_manager_outlook.Body')
    @patch('src.integrations.outlook.reminder_manager_outlook.CalendarItem')
    def test_make_reminds_empty_storage_not_called(
        self, mock_item_cls, mock_body, mock_ews_dt
    ):
        self.manager._make_reminds([])
        mock_item_cls.assert_not_called()
        self.storage.add_reminder.assert_not_called()

    def test_remove_reminds_deletes_from_calendar_and_storage(self):
        item = Mock()
        self.account.calendar.get.return_value = item
        reminder = self._reminder()
        reminder.reminder_id = 'id-1'

        self.manager._remove_reminds([reminder])

        self.account.calendar.get.assert_called_once_with(id='id-1')
        item.delete.assert_called_once_with()
        self.storage.remove_reminder.assert_called_once_with(reminder)

    def test_remove_reminds_without_id_only_removes_from_storage(self):
        reminder = self._reminder()
        self.manager._remove_reminds([reminder])
        self.account.calendar.get.assert_not_called()
        self.storage.remove_reminder.assert_called_once_with(reminder)

    def test_remove_reminds_calendar_error_still_removes_from_storage(self):
        self.account.calendar.get.side_effect = RuntimeError('not found')
        reminder = self._reminder()
        reminder.reminder_id = 'missing-id'

        with self.assertRaises(RuntimeError):
            self.manager._remove_reminds([reminder])

        self.storage.remove_reminder.assert_called_once_with(reminder)

    def test_run_synchronizes_add_and_remove(self):
        reminder = self._reminder()
        self.storage.get_reminders_to_add.return_value = [reminder]
        self.storage.get_reminders_to_remove.return_value = [reminder]
        self.manager._make_reminds = Mock()
        self.manager._remove_reminds = Mock()

        self.manager.run([reminder])

        self.storage.get_reminders_to_add.assert_called_once_with([reminder])
        self.storage.get_reminders_to_remove.assert_called_once_with([reminder])
        self.manager._make_reminds.assert_called_once_with([reminder])
        self.manager._remove_reminds.assert_called_once_with([reminder])

    def test_run_does_nothing_when_empty_diff(self):
        self.storage.get_reminders_to_add.return_value = []
        self.storage.get_reminders_to_remove.return_value = []
        self.manager._make_reminds = Mock()
        self.manager._remove_reminds = Mock()

        self.manager.run([])

        self.manager._make_reminds.assert_not_called()
        self.manager._remove_reminds.assert_not_called()

    def test_run_propagates_storage_error(self):
        self.storage.get_reminders_to_add.side_effect = RuntimeError('storage error')
        with self.assertRaises(RuntimeError):
            self.manager.run([self._reminder()])

    def test_make_reminds_propagates_storage_error(self):
        with patch('src.integrations.outlook.reminder_manager_outlook.EWSDateTime') as mock_ews_dt, \
             patch('src.integrations.outlook.reminder_manager_outlook.Body'), \
             patch('src.integrations.outlook.reminder_manager_outlook.CalendarItem') as mock_item_cls:
            mock_ews_dt.from_datetime.side_effect = lambda dt: dt
            event = Mock()
            event.id = 'id-1'
            mock_item_cls.return_value = event
            self.storage.add_reminder.side_effect = OSError('disk error')
            with self.assertRaises(RuntimeError):
                self.manager._make_reminds([self._reminder()])


if __name__ == '__main__':
    unittest.main()
