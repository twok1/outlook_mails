import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.integrations.outlook.calendar_manager import OutlookCalendarManager


class TestOutlookCalendarManager(unittest.TestCase):

    def setUp(self):
        self.account = Mock()
        self.account.default_timezone = timezone.utc
        self.account.calendar = Mock()
        self.outlook = SimpleNamespace(outlook=self.account)
        self.manager = OutlookCalendarManager(outlook=self.outlook)

    @patch('src.integrations.outlook.calendar_manager.EWSDateTime')
    @patch('src.integrations.outlook.calendar_manager.Body')
    @patch('src.integrations.outlook.calendar_manager.CalendarItem')
    def test_create_all_day_event(self, mock_item_cls, mock_body, mock_ews_dt):
        mock_ews_dt.from_datetime.side_effect = lambda dt: dt
        event = Mock()
        event.id = 'event-1'
        mock_item_cls.return_value = event

        result = self.manager.create_all_day_event(
            subject='Отсутствие Иванов Иван',
            text='Замещают:\n- Петров Пётр',
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
        )

        self.assertEqual(result, 'event-1')
        mock_body.assert_called_once_with('Замещают:\n- Петров Пётр')
        kwargs = mock_item_cls.call_args.kwargs
        self.assertEqual(kwargs['subject'], 'Отсутствие Иванов Иван')
        self.assertEqual(kwargs['start'], datetime(2024, 1, 10, tzinfo=timezone.utc))
        self.assertEqual(kwargs['end'], datetime(2024, 1, 16, tzinfo=timezone.utc))
        self.assertTrue(kwargs['is_all_day'])
        self.assertFalse(kwargs['reminder_is_set'])
        self.assertEqual(kwargs['legacy_free_busy_status'], 'Free')
        event.save.assert_called_once_with(send_meeting_invitations='SendToNone')

    @patch('src.integrations.outlook.calendar_manager.EWSDateTime')
    @patch('src.integrations.outlook.calendar_manager.Body')
    @patch('src.integrations.outlook.calendar_manager.CalendarItem')
    def test_create_all_day_event_preserves_aware_dates(self, mock_item_cls, mock_body, mock_ews_dt):
        mock_ews_dt.from_datetime.side_effect = lambda dt: dt
        event = Mock()
        event.id = 'event-2'
        mock_item_cls.return_value = event
        start = datetime(2024, 1, 10, tzinfo=timezone.utc)
        end = datetime(2024, 1, 15, tzinfo=timezone.utc)

        result = self.manager.create_all_day_event('s', 't', start, end)

        self.assertEqual(result, 'event-2')
        kwargs = mock_item_cls.call_args.kwargs
        self.assertEqual(kwargs['start'], start)
        self.assertEqual(kwargs['end'], end + timedelta(days=1))

    @patch('src.integrations.outlook.calendar_manager.EWSDateTime')
    @patch('src.integrations.outlook.calendar_manager.Body')
    @patch('src.integrations.outlook.calendar_manager.CalendarItem')
    def test_create_all_day_event_returns_empty_string_on_error(
        self, mock_item_cls, mock_body, mock_ews_dt
    ):
        mock_ews_dt.from_datetime.side_effect = lambda dt: dt
        mock_item_cls.side_effect = RuntimeError('exchange error')

        result = self.manager.create_all_day_event(
            's', 't', datetime(2024, 1, 10), datetime(2024, 1, 15)
        )

        self.assertEqual(result, '')


if __name__ == '__main__':
    unittest.main()
