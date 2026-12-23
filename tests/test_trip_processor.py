import unittest
from datetime import datetime
from unittest.mock import Mock, call

from src.processors.trip_processor import CommandTripProcessor
from src.models.dataclasses import CommandTrip, EmailData, LetterType


class TestCommandTripProcessor(unittest.TestCase):

    def setUp(self):
        self.dir_manager = Mock()
        self.reminder_calculator = Mock()
        self.reminder_manager = Mock()
        self.processor = CommandTripProcessor(
            dir_manager=self.dir_manager,
            reminder_calculator=self.reminder_calculator,
            reminder_manager=self.reminder_manager,
        )
        self.base_email = EmailData(
            message_id="test_id",
            subject="Test",
            sender="test@example.com",
            body="Test body",
            received_date=datetime(2024, 1, 1),
            msg_type="IPM.Note",
        )

    def _trip(
        self,
        message_id="id1",
        received=None,
        start=datetime(2024, 1, 10),
        end=datetime(2024, 1, 15),
        location="Москва",
        purpose="Цель 1",
        order_number="123",
        letter_type=LetterType.NEW,
    ):
        email = self.base_email.model_copy(update={
            "message_id": message_id,
            "received_date": received or datetime(2024, 1, 1),
        })
        return CommandTrip(
            email_data=email,
            start_date=start,
            end_date=end,
            order_date=datetime(2024, 1, 5),
            order_number=order_number,
            location=location,
            purpose=purpose,
            letter_type=letter_type,
        )

    def test_process_empty_list_returns_without_calls(self):
        self.processor.process([])
        self.dir_manager.run.assert_not_called()
        self.reminder_calculator.run.assert_not_called()
        self.reminder_manager.run.assert_not_called()

    def test_process_single_new_trip(self):
        trip = self._trip()
        reminders = [Mock(name="reminder")]
        self.reminder_calculator.run.return_value = reminders

        self.processor.process([trip])

        self.dir_manager.run.assert_called_once_with([trip])
        self.reminder_calculator.run.assert_called_once_with([trip])
        self.reminder_manager.run.assert_called_once_with(reminders=reminders)

    def test_process_sorts_by_received_date(self):
        late = self._trip(message_id="late", received=datetime(2024, 1, 3), order_number="1")
        early = self._trip(message_id="early", received=datetime(2024, 1, 1), order_number="2")
        self.reminder_calculator.run.return_value = []

        self.processor.process([late, early])

        passed = self.dir_manager.run.call_args.args[0]
        self.assertEqual([t.email_data.message_id for t in passed], ["early", "late"])
        self.reminder_calculator.run.assert_called_once_with(passed)
        self.reminder_manager.run.assert_called_once_with(reminders=[])

    def test_process_update_existing_trip(self):
        new_trip = self._trip()
        update_trip = self._trip(
            message_id="id2",
            received=datetime(2024, 1, 2),
            start=datetime(2024, 1, 12),
            end=datetime(2024, 1, 17),
            purpose="Обновленная цель",
            letter_type=LetterType.UPDATE,
        )
        self.reminder_calculator.run.return_value = []

        self.processor.process([new_trip, update_trip])

        self.dir_manager.run.assert_called_once()
        passed = self.dir_manager.run.call_args.args[0]
        self.assertEqual(passed, [new_trip])
        self.assertEqual(new_trip.start_date, datetime(2024, 1, 12))
        self.assertEqual(new_trip.end_date, datetime(2024, 1, 17))
        self.assertEqual(new_trip.purpose, "Обновленная цель")

    def test_process_update_without_new_is_ignored(self):
        update_trip = self._trip(letter_type=LetterType.UPDATE)
        self.reminder_calculator.run.return_value = []

        self.processor.process([update_trip])

        self.dir_manager.run.assert_called_once_with([])
        self.reminder_calculator.run.assert_called_once_with([])

    def test_process_different_locations_not_merged(self):
        trip1 = self._trip(location="Москва", order_number="123")
        trip2 = self._trip(
            message_id="id2",
            location="Санкт-Петербург",
            purpose="Цель 2",
            order_number="456",
            letter_type=LetterType.UPDATE,
        )
        self.reminder_calculator.run.return_value = []

        self.processor.process([trip1, trip2])

        self.dir_manager.run.assert_called_once_with([trip1])
        self.assertEqual(trip1.purpose, "Цель 1")

    def test_is_one_trip_same_location_overlapping_dates(self):
        trip1 = self._trip()
        trip2 = self._trip(start=datetime(2024, 1, 12), end=datetime(2024, 1, 17))
        self.assertTrue(self.processor._is_one_trip(trip2, trip1))

    def test_is_one_trip_different_locations(self):
        trip1 = self._trip()
        trip2 = self._trip(location="Санкт-Петербург")
        self.assertFalse(self.processor._is_one_trip(trip2, trip1))

    def test_is_one_trip_non_overlapping_dates(self):
        trip1 = self._trip()
        trip2 = self._trip(start=datetime(2024, 2, 10), end=datetime(2024, 2, 15))
        self.assertFalse(self.processor._is_one_trip(trip2, trip1))


if __name__ == "__main__":
    unittest.main()
