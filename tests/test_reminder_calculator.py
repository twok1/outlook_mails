import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.services.reminder_calculator import ReminderCalculator
from src.models.dataclasses import CommandTrip, EmailData, LetterType


class TestReminderCalculator(unittest.TestCase):

    def setUp(self):
        self.settings = SimpleNamespace(
            app_root=Mock(),
            data_path=Mock(),
            trips_base_path=Mock(),
            start_lock=25,
            end_lock=5,
            start_notification_offsets=[-3, -1],
            end_notification_offsets=[-1],
        )
        with patch('src.services.reminder_calculator.RussianCalendar') as mock_calendar_cls:
            self.mock_calendar = mock_calendar_cls.return_value
            self.calculator = ReminderCalculator(settings=self.settings)
        mock_calendar_cls.assert_called_once_with(settings=self.settings)

        self.base_email = EmailData(
            message_id="test_id",
            subject="Test",
            sender="test@example.com",
            body="Test body",
            received_date=datetime(2024, 1, 1),
            msg_type="IPM.Note",
        )

    def _trip(self, location="Москва", order_number="123", purpose="Встреча",
              start=datetime(2024, 1, 10), end=datetime(2024, 1, 15)):
        return CommandTrip(
            email_data=self.base_email,
            start_date=start,
            end_date=end,
            order_date=datetime(2024, 1, 5),
            order_number=order_number,
            location=location,
            purpose=purpose,
            letter_type=LetterType.NEW,
        )

    def test_run_empty_list(self):
        self.assertEqual(self.calculator.run([]), [])
        self.mock_calendar.dates_for_remind.assert_not_called()

    def test_dates_for_remind_mocked(self):
        self.mock_calendar.dates_for_remind.return_value = [
            datetime(2024, 1, 8),
            datetime(2024, 1, 13),
        ]
        trip = self._trip()
        result = self.calculator.run([trip])
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].reminder_date, datetime(2024, 1, 8))
        self.assertEqual(result[1].reminder_date, datetime(2024, 1, 13))
        self.mock_calendar.dates_for_remind.assert_called_once_with(trip)

    def test_reminder_duplicate_dates_removed_within_trip(self):
        self.mock_calendar.dates_for_remind.return_value = [
            datetime(2024, 1, 8),
            datetime(2024, 1, 8),
            datetime(2024, 1, 13),
            datetime(2024, 1, 13),
        ]
        result = self.calculator.run([self._trip()])
        self.assertEqual(len(result), 2)
        self.assertEqual(
            [r.reminder_date for r in result],
            [datetime(2024, 1, 8), datetime(2024, 1, 13)],
        )

    def test_reminder_subject_and_text(self):
        self.mock_calendar.dates_for_remind.return_value = [datetime(2024, 1, 8)]
        trip = self._trip(
            order_number="Приказ №123",
            purpose="Деловая встреча",
        )
        result = self.calculator.run([trip])
        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0].subject,
            "[командировка] Приказ №123 05.01.2024 10.01.2024 - 15.01.2024",
        )
        self.assertEqual(
            result[0].text,
            "Деловая встреча\nМосква\n10.01.2024 - 15.01.2024\n"
            "/ Приказ №123 от 05.01.2024",
        )

    def test_multiple_trips(self):
        def side_effect(trip):
            if trip.location == "Москва":
                return [datetime(2024, 1, 8)]
            if trip.location == "Санкт-Петербург":
                return [datetime(2024, 2, 8)]
            return []

        self.mock_calendar.dates_for_remind.side_effect = side_effect
        trips = [
            self._trip(location="Москва"),
            self._trip(
                location="Санкт-Петербург",
                order_number="456",
                purpose="Встреча 2",
                start=datetime(2024, 2, 10),
                end=datetime(2024, 2, 15),
            ),
        ]
        result = self.calculator.run(trips)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].reminder_date, datetime(2024, 1, 8))
        self.assertEqual(result[1].reminder_date, datetime(2024, 2, 8))

    def test_same_dates_of_different_trips_are_not_deduplicated_across_trips(self):
        self.mock_calendar.dates_for_remind.return_value = [datetime(2024, 1, 8)]
        result = self.calculator.run([
            self._trip(order_number="1"),
            self._trip(order_number="2"),
        ])
        self.assertEqual(len(result), 2)


if __name__ == "__main__":
    unittest.main()
