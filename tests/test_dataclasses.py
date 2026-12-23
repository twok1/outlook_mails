import unittest
from datetime import datetime
from pydantic import ValidationError

from src.models.dataclasses import (
    FORMAT_DATE,
    AbsenceData,
    AbsencePeriod,
    AbsenceSubstitute,
    CommandTrip,
    EmailData,
    LetterType,
    Reminder,
    VacationData,
    VacationSubstitute,
)


class TestDataclasses(unittest.TestCase):

    def _email(self):
        return EmailData(
            message_id="test_id",
            subject="Test Subject",
            sender="test@example.com",
            body="Test body",
            received_date=datetime(2024, 1, 1, 10, 30, 0),
            msg_type="IPM.Note",
        )

    def test_email_data_creation(self):
        email_data = self._email()
        self.assertEqual(email_data.message_id, "test_id")
        self.assertEqual(email_data.subject, "Test Subject")
        self.assertEqual(email_data.sender, "test@example.com")
        self.assertEqual(email_data.body, "Test body")
        self.assertEqual(email_data.received_date, datetime(2024, 1, 1, 10, 30, 0))
        self.assertEqual(email_data.msg_type, "IPM.Note")

    def test_email_data_is_frozen(self):
        email_data = self._email()
        with self.assertRaises(ValidationError):
            email_data.subject = "Другая тема"

    def test_command_trip_creation(self):
        command_trip = CommandTrip(
            email_data=self._email(),
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
            order_date=datetime(2024, 1, 5),
            order_number="123",
            location="Москва",
            purpose="Деловая встреча",
            letter_type=LetterType.NEW,
        )
        self.assertEqual(command_trip.start_date, datetime(2024, 1, 10))
        self.assertEqual(command_trip.end_date, datetime(2024, 1, 15))
        self.assertEqual(command_trip.order_date, datetime(2024, 1, 5))
        self.assertEqual(command_trip.order_number, "123")
        self.assertEqual(command_trip.location, "Москва")
        self.assertEqual(command_trip.purpose, "Деловая встреча")
        self.assertEqual(command_trip.letter_type, LetterType.NEW)
        self.assertIsNone(command_trip.sequence_number)

    def test_command_trip_duration_days(self):
        trip = CommandTrip(
            email_data=self._email(),
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
            order_date=datetime(2024, 1, 5),
            order_number="123",
            location="Москва",
            purpose="Встреча",
            letter_type=LetterType.NEW,
        )
        self.assertEqual(trip.duration_days, 5)

    def test_command_trip_empty_order_number_raises(self):
        with self.assertRaises(ValidationError):
            CommandTrip(
                email_data=self._email(),
                start_date=datetime(2024, 1, 10),
                end_date=datetime(2024, 1, 15),
                order_date=datetime(2024, 1, 5),
                order_number="   ",
                location="Москва",
                purpose="Встреча",
                letter_type=LetterType.NEW,
            )

    def test_command_trip_start_after_end_raises(self):
        with self.assertRaises(ValidationError):
            CommandTrip(
                email_data=self._email(),
                start_date=datetime(2024, 1, 16),
                end_date=datetime(2024, 1, 15),
                order_date=datetime(2024, 1, 5),
                order_number="123",
                location="Москва",
                purpose="Встреча",
                letter_type=LetterType.NEW,
            )

    def test_command_trip_get_subject(self):
        command_trip = CommandTrip(
            email_data=self._email(),
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
            order_date=datetime(2024, 1, 5),
            order_number="Приказ №123",
            location="Москва",
            purpose="Деловая встреча",
            letter_type=LetterType.NEW,
        )
        self.assertEqual(
            command_trip.get_subject(),
            "[командировка] Приказ №123 05.01.2024 10.01.2024 - 15.01.2024",
        )

    def test_command_trip_get_text(self):
        command_trip = CommandTrip(
            email_data=self._email(),
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
            order_date=datetime(2024, 1, 5),
            order_number="Приказ №123",
            location="Москва",
            purpose="Деловая встреча",
            letter_type=LetterType.NEW,
        )
        self.assertEqual(
            command_trip.get_text(),
            "Деловая встреча\nМосква\n10.01.2024 - 15.01.2024\n"
            "/ Приказ №123 от 05.01.2024",
        )

    def test_letter_type_enum(self):
        self.assertEqual(LetterType.NEW.value, "new")
        self.assertEqual(LetterType.UPDATE.value, "update")
        self.assertEqual(LetterType.CANCELLATION.value, "cancellation")

    def test_reminder_defaults_and_id(self):
        reminder = Reminder(
            reminder_date=datetime(2024, 1, 8),
            subject="subject",
            text="text",
        )
        self.assertIsNone(reminder.reminder_id)
        reminder.reminder_id = "event-id"
        self.assertEqual(reminder.reminder_id, "event-id")

    def test_vacation_models(self):
        sub = VacationSubstitute(person="Петров Пётр", dates=["с 10.01.2024 по 15.01.2024"])
        vacation = VacationData(
            email_id="mail-1",
            main_person="Иванов Иван",
            main_position="Инженер",
            main_dates=["с 10.01.2024 по 15.01.2024"],
            substitutes=[sub],
        )
        self.assertEqual(vacation.substitutes[0].person, "Петров Пётр")
        self.assertEqual(vacation.model_dump()["email_id"], "mail-1")

    def test_absence_models(self):
        period = AbsencePeriod(
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
        )
        sub = AbsenceSubstitute(person="Петров Пётр", dates=[period])
        absence = AbsenceData(
            email_id="mail-2",
            main_person="Иванов Иван",
            main_position="Инженер",
            main_dates=[period],
            substitutes=[sub],
        )
        self.assertEqual(absence.main_dates[0].start_date, datetime(2024, 1, 10))
        self.assertEqual(absence.substitutes[0].person, "Петров Пётр")

    def test_format_date_constant(self):
        self.assertEqual(FORMAT_DATE, "%d.%m.%Y")


if __name__ == "__main__":
    unittest.main()
