import unittest
from datetime import datetime

from src.parsers.trip_mail_parser import TripEmailParser
from src.models.dataclasses import EmailData, LetterType


class TestEmailParser(unittest.TestCase):

    def setUp(self):
        self.parser = TripEmailParser()
        self.new_command_email_body = """Уважаемый сотрудник!

Вы направлены в командировку с 10.01.2024 по 15.01.2024, приказ от 01.01.2024 № 01-01-2024-1/К.
В: Москва.
С целью - Деловая встреча с партнерами
Дополнительная информация: ..."""

        self.update_command_email_body = """Уважаемый сотрудник!

Условия указанной командировки изменены. Ознакомьтесь, пожалуйста, с новыми условиями.
Вы направлены в командировку с 12.01.2024 по 17.01.2024, приказ от 01.01.2024 № 01-01-2024-1/К.
В: Санкт-Петербург.
С целью - Презентация проекта
Дополнительная информация: ..."""

    def _email(self, body, message_id="test_id", received=None):
        return EmailData(
            message_id=message_id,
            subject="Информирование о направлении в командировку",
            sender="iasup_notify@greenatom.ru",
            body=body,
            received_date=received or datetime(2024, 1, 1),
            msg_type="IPM.Note",
        )

    def test_parse_new_command_trip(self):
        result = self.parser.parse(self._email(self.new_command_email_body))
        self.assertIsNotNone(result)
        self.assertEqual(result.start_date, datetime(2024, 1, 10))
        self.assertEqual(result.end_date, datetime(2024, 1, 15))
        self.assertEqual(result.order_date, datetime(2024, 1, 1))
        self.assertEqual(result.order_number, "01-01-2024-1/К")
        self.assertEqual(result.location, "Москва")
        self.assertEqual(result.purpose, "Деловая встреча с партнерами")
        self.assertEqual(result.letter_type, LetterType.NEW)

    def test_parse_update_command_trip(self):
        result = self.parser.parse(self._email(self.update_command_email_body))
        self.assertIsNotNone(result)
        self.assertEqual(result.start_date, datetime(2024, 1, 12))
        self.assertEqual(result.end_date, datetime(2024, 1, 17))
        self.assertEqual(result.order_date, datetime(2024, 1, 1))
        self.assertEqual(result.order_number, "01-01-2024-1/К")
        self.assertEqual(result.location, "Санкт-Петербург")
        self.assertEqual(result.purpose, "Презентация проекта")
        self.assertEqual(result.letter_type, LetterType.UPDATE)

    def test_parse_multiple_emails_skips_broken(self):
        emails = [
            self._email(self.new_command_email_body, "test1"),
            self._email("Некорректное тело письма", "broken"),
            self._email(self.update_command_email_body, "test2"),
        ]
        results = self.parser.run(emails)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].letter_type, LetterType.NEW)
        self.assertEqual(results[1].letter_type, LetterType.UPDATE)
        self.assertEqual(results[1].email_data.message_id, "test2")
        self.assertIn("broken", self.parser.failures)
        self.assertIn("ValueError", self.parser.failures["broken"])
        self.assertNotIn("test1", self.parser.failures)
        self.assertNotIn("test2", self.parser.failures)

    def test_run_resets_failures_between_runs(self):
        self.parser.run([self._email("Некорректное тело письма", "broken")])
        self.assertIn("broken", self.parser.failures)
        self.parser.run([self._email(self.new_command_email_body, "ok")])
        self.assertEqual(self.parser.failures, {})

    def test_parse_invalid_email_raises(self):
        with self.assertRaises(ValueError):
            self.parser.parse(self._email("Некорректное тело письма без необходимых данных"))

    def test_parse_missing_location_raises(self):
        body = "Вы направлены в командировку с 10.01.2024 по 15.01.2024, приказ от 01.01.2024 № 1-К.\nС целью - Встреча"
        with self.assertRaises(ValueError):
            self.parser.parse(self._email(body))

    def test_parse_missing_purpose_raises(self):
        body = "Вы направлены в командировку с 10.01.2024 по 15.01.2024, приказ от 01.01.2024 № 1-К.\nВ: Москва."
        with self.assertRaises(ValueError):
            self.parser.parse(self._email(body))

    def test_parse_order_number_without_dot_raises(self):
        with self.assertRaises(ValueError):
            self.parser._parse_order_number(
                "Вы направлены в командировку с 10.01.2024 по 15.01.2024, "
                "приказ от 01.01.2024 № 01-01-2024-1/К"
            )

    def test_parse_order_number_with_slash(self):
        self.assertEqual(
            self.parser._parse_order_number(
                "Вы направлены в командировку с 10.01.2024 по 15.01.2024, "
                "приказ от 01.01.2024 № 01-01-2024-1/К."
            ),
            "01-01-2024-1/К",
        )

    def test_parse_dates_requires_three_dates(self):
        with self.assertRaises(ValueError):
            self.parser._parse_dates("Вы направлены в командировку с 10.01.2024 по 15.01.2024")


if __name__ == "__main__":
    unittest.main()
