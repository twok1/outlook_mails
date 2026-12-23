import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.utils.russian_calendar import RussianCalendar


class TestRussianCalendar(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)
        self.settings = SimpleNamespace(
            data_path=self.tmpdir,
            end_lock=5,
            start_lock=25,
            start_notification_offsets=[-3, -1],
            end_notification_offsets=[-1],
        )
        self.holidays = {"2024": [{"month": 0, "day": 1}]}
        self.short_days = {"2024": [{"month": 1, "day": 22}]}
        self.working_holidays = {"2024": [{"month": 11, "day": 28}]}

    def tearDown(self):
        self._tmp.cleanup()

    def _calendar(self, holidays=None, short_days=None, working_holidays=None):
        with patch.object(
            RussianCalendar,
            '_download_calendars',
            return_value=(
                self.holidays if holidays is None else holidays,
                self.short_days if short_days is None else short_days,
                self.working_holidays if working_holidays is None else working_holidays,
            ),
        ):
            return RussianCalendar(settings=self.settings)

    def _write_calendar_files(self):
        for name in ('holidays', 'short_days', 'working_holidays'):
            (self.tmpdir / f'{name}.json').write_text('{}', encoding='utf-8')

    def test_load_calendar_file_exists_does_not_call_requests(self):
        self._write_calendar_files()
        with patch('src.utils.russian_calendar.requests.get') as mock_get:
            calendar = RussianCalendar(settings=self.settings)
        mock_get.assert_not_called()
        self.assertEqual(calendar.holidays, {})
        self.assertEqual(calendar.short_days, {})
        self.assertEqual(calendar.working_holidays, {})

    def test_load_calendar_file_not_exists_downloads_and_saves(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"2024": []}
        with patch('src.utils.russian_calendar.requests.get', return_value=response) as mock_get:
            RussianCalendar(settings=self.settings)
        self.assertEqual(mock_get.call_count, 3)
        for name in ('holidays.json', 'short_days.json', 'working_holidays.json'):
            self.assertTrue((self.tmpdir / name).exists())
            self.assertEqual(
                json.loads((self.tmpdir / name).read_text(encoding='utf-8')),
                {"2024": []},
            )

    def test_load_calendar_http_error_propagates(self):
        response = Mock()
        response.raise_for_status.side_effect = RuntimeError('http error')
        with patch('src.utils.russian_calendar.requests.get', return_value=response):
            with self.assertRaises(RuntimeError):
                RussianCalendar(settings=self.settings)

    def test_date_eq_line(self):
        calendar = self._calendar()
        self.assertTrue(calendar._date_eq_line(datetime(2024, 1, 1), {"month": 0, "day": 1}))
        self.assertFalse(calendar._date_eq_line(datetime(2024, 2, 1), {"month": 0, "day": 1}))

    def test_is_working_day_holiday(self):
        calendar = self._calendar()
        self.assertFalse(calendar.is_working_day(datetime(2024, 1, 1)))
        self.assertTrue(calendar.is_working_day(datetime(2024, 1, 3)))

    def test_is_working_day_weekend(self):
        # Непустой список праздников нужен, чтобы вообще проверялись выходные
        calendar = self._calendar(
            holidays={"2024": [{"month": 0, "day": 1}]},
            short_days={"2024": []},
            working_holidays={"2024": []},
        )
        self.assertFalse(calendar.is_working_day(datetime(2024, 1, 6)))
        self.assertFalse(calendar.is_working_day(datetime(2024, 1, 7)))
        self.assertTrue(calendar.is_working_day(datetime(2024, 1, 8)))

    def test_is_working_day_short_day(self):
        calendar = self._calendar(
            holidays={"2024": [{"month": 0, "day": 1}]},
            short_days={"2024": [{"month": 1, "day": 22}]},
            working_holidays={"2024": []},
        )
        self.assertTrue(calendar.is_working_day(datetime(2024, 2, 22)))

    def test_is_working_day_working_holiday(self):
        calendar = self._calendar(
            holidays={"2024": [{"month": 0, "day": 1}]},
            short_days={"2024": []},
            working_holidays={"2024": [{"month": 11, "day": 29}]},
        )
        self.assertTrue(calendar.is_working_day(datetime(2024, 12, 29)))

    def test_unknown_year_checks_weekend(self):
        calendar = self._calendar(holidays={}, short_days={}, working_holidays={})
        self.assertFalse(calendar.is_working_day(datetime(2030, 1, 5)))  # суббота
        self.assertFalse(calendar.is_working_day(datetime(2030, 1, 6)))  # воскресенье
        self.assertTrue(calendar.is_working_day(datetime(2030, 1, 7)))   # понедельник

    def test_missing_year_keys_in_short_and_working_holidays_do_not_fail(self):
        calendar = self._calendar(
            holidays={"2024": []},
            short_days={},
            working_holidays={},
        )
        self.assertEqual(calendar.is_working_day(datetime(2024, 1, 8)), True)

    def test_unknown_year_working_holiday_is_working(self):
        calendar = self._calendar(
            holidays={},
            short_days={},
            working_holidays={"2030": [{"month": 0, "day": 5}]},
        )
        self.assertTrue(calendar.is_working_day(datetime(2030, 1, 5)))

    def test_dates_for_remind(self):
        calendar = self._calendar(
            holidays={"2024": [{"month": 0, "day": 1}]},
            short_days={"2024": []},
            working_holidays={"2024": []},
        )
        trip = SimpleNamespace(
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
        )
        result = calendar.dates_for_remind(trip)
        # -3 дня: 07.01 (вс) -> 06.01 (сб) -> 05.01 (пт), плюс исходная дата
        # -1 день: 09.01 (вт)
        # окончание -1: 14.01 (вс) -> 13.01 (сб) -> 12.01 (пт), плюс исходная дата
        self.assertEqual(
            result,
            [
                datetime(2024, 1, 5),
                datetime(2024, 1, 7),
                datetime(2024, 1, 9),
                datetime(2024, 1, 12),
                datetime(2024, 1, 14),
            ],
        )

    def test_dates_for_remind_shifts_into_working_period(self):
        calendar = self._calendar(
            holidays={"2024": [{"month": 0, "day": 1}]},
            short_days={"2024": []},
            working_holidays={"2024": []},
        )
        trip = SimpleNamespace(
            start_date=datetime(2024, 1, 31),
            end_date=datetime(2024, 2, 1),
        )
        result = calendar.dates_for_remind(trip)
        # даты, выходящие за рабочий период 5..24, сдвигаются на 24-е,
        # исходные даты также добавляются в результат
        self.assertEqual(
            result,
            [
                datetime(2024, 1, 24),
                datetime(2024, 1, 28),
                datetime(2024, 1, 24),
                datetime(2024, 1, 30),
                datetime(2024, 1, 24),
                datetime(2024, 1, 31),
            ],
        )


if __name__ == '__main__':
    unittest.main()
