import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.parsers.abscense_mail_parser import AbsenceMailParser
from src.models import AbsenceData, AbsencePeriod, EmailData


class TestAbsenceMailParser(unittest.TestCase):

    def setUp(self):
        with patch('src.parsers.abscense_mail_parser.Segmenter'), \
             patch('src.parsers.abscense_mail_parser.MorphVocab'), \
             patch('src.parsers.abscense_mail_parser.NamesExtractor'):
            self.parser = AbsenceMailParser()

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
            'Период с 10.01.2024 по 15.01.2024. '
            'Второй: с 22.09 по 05.10.2024. '
            'Третий: с 01.02.2024 - 03.02.2024'
        )
        periods = self.parser._extract_dates(text)
        self.assertEqual(
            periods,
            [
                AbsencePeriod(start_date=datetime(2024, 1, 10), end_date=datetime(2024, 1, 15)),
                AbsencePeriod(start_date=datetime(2024, 9, 22), end_date=datetime(2024, 10, 5)),
                AbsencePeriod(start_date=datetime(2024, 2, 1), end_date=datetime(2024, 2, 3)),
            ],
        )

    def test_extract_dates_single_date(self):
        text = 'Иванов Иван Иванович будет находиться в отпуске 21.12.2026.'
        self.assertEqual(
            self.parser._extract_dates(text),
            [AbsencePeriod(start_date=datetime(2026, 12, 21), end_date=datetime(2026, 12, 21))],
        )

    def test_extract_dates_single_and_range_keep_text_order(self):
        text = (
            'Иванов Иван Иванович будет находиться в отпуске 21.12.2026. '
            'Петров Пётр Петрович с 10.01.2024 по 15.01.2024.'
        )
        self.assertEqual(
            self.parser._extract_dates(text),
            [
                AbsencePeriod(start_date=datetime(2026, 12, 21), end_date=datetime(2026, 12, 21)),
                AbsencePeriod(start_date=datetime(2024, 1, 10), end_date=datetime(2024, 1, 15)),
            ],
        )

    def test_extract_dates_single_invalid_skipped(self):
        text = 'будет отсутствовать 31.02.2026 и 01.03.2026'
        self.assertEqual(
            self.parser._extract_dates(text),
            [AbsencePeriod(start_date=datetime(2026, 3, 1), end_date=datetime(2026, 3, 1))],
        )

    def test_extract_dates_skips_invalid(self):
        text = 'с 31.02.2024 по 01.03.2024 и с 10.01.2024 по 15.01.2024'
        periods = self.parser._extract_dates(text)
        self.assertEqual(
            periods,
            [AbsencePeriod(start_date=datetime(2024, 1, 10), end_date=datetime(2024, 1, 15))],
        )

    def test_extract_persons_formats_and_filters(self):
        self.parser.names_extractor = Mock()
        self.parser.names_extractor.return_value = [
            SimpleNamespace(fact=SimpleNamespace(last='иванов', first='иван', middle='иванович')),
            SimpleNamespace(fact=SimpleNamespace(last='петров', first='пётр', middle=None)),
            SimpleNamespace(fact=SimpleNamespace(last='', first='анна', middle=None)),
            SimpleNamespace(fact=SimpleNamespace(last='сидоров', first='', middle=None)),
        ]
        self.assertEqual(
            self.parser._extract_persons('текст'),
            ['Иванов Иван Иванович', 'Петров Пётр'],
        )
        self.parser.names_extractor.assert_called_once_with('текст')

    def _fake_persons(self, text):
        if 'Петров' in text:
            return ['Петров Пётр Петрович']
        if 'Иванов' in text:
            return ['Иванов Иван Иванович']
        return []

    def test_parse_single_full(self):
        body = (
            'Уважаемые коллеги!\n\n'
            'Иванов Иван Иванович\n'
            'Ведущий инженер\n'
            'с 10.01.2024 по 15.01.2024\n\n'
            'Петров Пётр Петрович\n'
            'с 10.01.2024 по 12.01.2024\n\n'
            'Иванов Иван Иванович доступен по телефону +7 999\n\n'
            'С уважением, отдел кадров'
        )
        with patch.object(self.parser, '_extract_persons', side_effect=self._fake_persons):
            absence = self.parser._parse_single(self._email(body))
        self.assertIsInstance(absence, AbsenceData)
        self.assertEqual(absence.email_id, 'mail-1')
        self.assertEqual(absence.main_person, 'Иванов Иван Иванович')
        self.assertEqual(absence.main_position, 'Ведущий инженер')
        self.assertEqual(
            absence.main_dates,
            [AbsencePeriod(start_date=datetime(2024, 1, 10), end_date=datetime(2024, 1, 15))],
        )
        self.assertEqual(len(absence.substitutes), 1)
        self.assertEqual(absence.substitutes[0].person, 'Петров Пётр Петрович')
        self.assertEqual(
            absence.substitutes[0].dates,
            [AbsencePeriod(start_date=datetime(2024, 1, 10), end_date=datetime(2024, 1, 12))],
        )

    def test_parse_single_substitute_without_dates_uses_main_dates(self):
        body = (
            'Иванов Иван Иванович\n'
            'Инженер\n'
            'с 10.01.2024 по 15.01.2024\n\n'
            'Петров Пётр Петрович'
        )
        with patch.object(self.parser, '_extract_persons', side_effect=self._fake_persons):
            absence = self.parser._parse_single(self._email(body))
        self.assertEqual(
            absence.substitutes[0].dates,
            [AbsencePeriod(start_date=datetime(2024, 1, 10), end_date=datetime(2024, 1, 15))],
        )

    def test_parse_single_duplicate_substitutes_are_deduplicated(self):
        body = (
            'Иванов Иван Иванович\n'
            'Инженер\n'
            'с 10.01.2024 по 15.01.2024\n\n'
            'Петров Пётр Петрович\n'
            'с 10.01.2024 по 12.01.2024\n\n'
            'Петров Пётр Петрович\n'
            'с 10.01.2024 по 12.01.2024'
        )
        with patch.object(self.parser, '_extract_persons', side_effect=self._fake_persons):
            absence = self.parser._parse_single(self._email(body))
        self.assertEqual(len(absence.substitutes), 1)

    def test_parse_single_semicolon_chunks(self):
        body = (
            'Иванов Иван Иванович; Инженер; с 10.01.2024 по 15.01.2024\n\n'
            'Петров Пётр Петрович; с 10.01.2024 по 12.01.2024'
        )
        with patch.object(self.parser, '_extract_persons', side_effect=self._fake_persons):
            absence = self.parser._parse_single(self._email(body))
        self.assertEqual(absence.main_person, 'Иванов Иван Иванович')
        self.assertEqual(len(absence.substitutes), 1)

    def test_parse_single_single_date_sets_equal_start_end(self):
        body = (
            'Иванов Иван Иванович\n'
            'Инженер\n'
            'будет находиться в отпуске\n'
            '21.12.2026.'
        )
        with patch.object(self.parser, '_extract_persons', side_effect=self._fake_persons):
            absence = self.parser._parse_single(self._email(body))
        self.assertEqual(
            absence.main_dates,
            [AbsencePeriod(start_date=datetime(2026, 12, 21), end_date=datetime(2026, 12, 21))],
        )

    def test_parse_single_no_person_returns_none(self):
        with patch.object(self.parser, '_extract_persons', return_value=[]):
            self.assertIsNone(self.parser._parse_single(self._email('Текст без фамилий')))

    def test_parse_single_empty_body_returns_none(self):
        self.assertIsNone(self.parser._parse_single(self._email('')))

    def test_run_collects_and_skips_errors(self):
        valid = AbsenceData(
            email_id='ok',
            main_person='Иванов Иван Иванович',
            main_position='Инженер',
            main_dates=[],
            substitutes=[],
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
        self.assertEqual(result, [valid])
        self.assertIn('bad', self.parser.failures)
        self.assertIn('ValueError', self.parser.failures['bad'])
        self.assertNotIn('ok', self.parser.failures)


if __name__ == '__main__':
    unittest.main()
