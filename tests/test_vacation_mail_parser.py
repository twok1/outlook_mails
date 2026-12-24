import unittest
from datetime import datetime
from unittest.mock import patch

from src.parsers.vacation_mail_parser import VacationMailParser
from src.models import EmailData, VacationData


class TestVacationMailParser(unittest.TestCase):

    def setUp(self):
        self.parser = VacationMailParser()

    def _email(self, body, message_id='mail-1'):
        return EmailData(
            message_id=message_id,
            subject='Отсутствие',
            sender='orp@cate.ru',
            body=body,
            received_date=datetime(2024, 1, 1),
            msg_type='IPM.Note',
        )

    def test_extract_dates(self):
        text = (
            'Отпуск с 10.01.2024 по 15.01.2024. '
            'И еще с 22.09. по 05.10.2024'
        )
        self.assertEqual(
            self.parser._extract_dates(text),
            ['с 10.01.2024 по 15.01.2024', 'с 22.09 по 05.10.2024'],
        )

    def test_extract_dates_no_matches(self):
        self.assertEqual(self.parser._extract_dates('нет дат'), [])

    def test_extract_person_and_position(self):
        person, position = self.parser._extract_person_and_position(
            'Уважаемые коллеги!\nИванов Иван Иванович\nВедущий инженер'
        )
        self.assertEqual(person, 'Иванов Иван Иванович')
        self.assertEqual(position, 'Ведущий инженер')

    def test_extract_person_initials(self):
        person, position = self.parser._extract_person_and_position(
            'Иванов И. И.\nМенеджер проекта'
        )
        self.assertEqual(person, 'Иванов И. И.')
        self.assertEqual(position, 'Менеджер проекта')

    def test_extract_person_and_position_not_found(self):
        person, position = self.parser._extract_person_and_position('12345')
        self.assertIsNone(person)
        self.assertEqual(position, 'Не определена')

    def test_parse_single_full(self):
        body = (
            'Уважаемые коллеги!\n\n'
            'Иванов Иван Иванович\n'
            'Ведущий инженер\n'
            'Отпуск с 10.01.2024 по 15.01.2024\n\n'
            'В период отсутствия обязанности возложены на:\n'
            'Петров Пётр Петрович\n'
            'с 10.01.2024 по 12.01.2024\n\n'
            'Сидоров Сидор Сидорович\n'
            'Без маркера замещения'
        )
        vacation = self.parser._parse_single(self._email(body))
        self.assertIsInstance(vacation, VacationData)
        self.assertEqual(vacation.email_id, 'mail-1')
        self.assertEqual(vacation.main_person, 'Иванов Иван Иванович')
        self.assertEqual(vacation.main_position, 'Ведущий инженер')
        self.assertEqual(vacation.main_dates, ['с 10.01.2024 по 15.01.2024'])
        self.assertEqual(len(vacation.substitutes), 1)
        self.assertEqual(vacation.substitutes[0].person, 'Петров Пётр Петрович')
        self.assertEqual(
            vacation.substitutes[0].dates,
            ['с 10.01.2024 по 12.01.2024'],
        )

    def test_parse_single_substitute_without_dates_uses_main_dates(self):
        body = (
            'Иванов Иван Иванович\n'
            'Инженер\n'
            'с 10.01.2024 по 15.01.2024\n\n'
            'Дополнительная информация\n\n'
            'и.о.\n'
            'Петров Пётр Петрович'
        )
        vacation = self.parser._parse_single(self._email(body))
        self.assertEqual(vacation.substitutes[0].dates, ['с 10.01.2024 по 15.01.2024'])

    def test_parse_single_no_person_returns_none(self):
        body = 'Просто текст без фамилии\n\nвторой абзац'
        self.assertIsNone(self.parser._parse_single(self._email(body)))

    def test_parse_single_empty_body_returns_none(self):
        self.assertIsNone(self.parser._parse_single(self._email('')))

    def test_run_collects_and_skips_errors(self):
        valid = self.parser._parse_single(
            self._email('Иванов Иван Иванович\nИнженер\nс 10.01.2024 по 15.01.2024', 'ok')
        )
        with patch.object(
            self.parser,
            '_parse_single',
            side_effect=[ValueError('broken'), valid, None],
        ):
            result = self.parser.run([
                self._email('a', 'bad'),
                self._email('b', 'ok'),
                self._email('c', 'none'),
            ])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].email_id, 'ok')
        self.assertIn('bad', self.parser.failures)
        self.assertIn('ValueError', self.parser.failures['bad'])
        self.assertNotIn('ok', self.parser.failures)
        self.assertNotIn('none', self.parser.failures)


if __name__ == '__main__':
    unittest.main()
