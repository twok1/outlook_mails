import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

from src.processors.vacation_processor import VacationProcessor
from src.models import (
    AbsenceData,
    AbsencePeriod,
    AbsenceSubstitute,
    VacationData,
    VacationSubstitute,
)


class TestVacationProcessor(unittest.TestCase):

    def setUp(self):
        self.storage = Mock()
        self.calendar_manager = Mock()
        self.processor = VacationProcessor(
            vacation_storage=self.storage,
            calendar_manager=self.calendar_manager,
        )

    def test_process_empty_list(self):
        self.processor.process([])
        self.storage.save_vacations.assert_called_once_with(vacations=[])
        self.calendar_manager.create_all_day_event.assert_not_called()

    def test_process_vacation_data_saves_but_skips_string_dates(self):
        vacation = VacationData(
            email_id='mail-1',
            main_person='Иванов Иван',
            main_position='Инженер',
            main_dates=['с 10.01.2024 по 15.01.2024'],
            substitutes=[
                VacationSubstitute(person='Петров Пётр', dates=['с 10.01.2024 по 12.01.2024'])
            ],
        )
        self.processor.process([vacation])
        self.storage.save_vacations.assert_called_once_with(vacations=[vacation])
        self.calendar_manager.create_all_day_event.assert_not_called()

    def test_process_absence_data_creates_events_with_period_substitutes(self):
        absence = AbsenceData(
            email_id='mail-2',
            main_person='Иванов Иван',
            main_position='Инженер',
            main_dates=[
                AbsencePeriod(
                    start_date=datetime(2024, 1, 10),
                    end_date=datetime(2024, 1, 15),
                )
            ],
            substitutes=[
                AbsenceSubstitute(
                    person='Петров Пётр',
                    dates=[
                        AbsencePeriod(
                            start_date=datetime(2024, 1, 10),
                            end_date=datetime(2024, 1, 12),
                        ),
                        AbsencePeriod(
                            start_date=datetime(2024, 1, 13),
                            end_date=datetime(2024, 1, 15),
                        ),
                    ],
                )
            ],
        )
        self.processor.process([absence])

        self.storage.save_vacations.assert_called_once_with(vacations=[absence])
        self.calendar_manager.create_all_day_event.assert_called_once_with(
            subject='Отсутствие Иванов Иван',
            text=(
                'Замещают:\n'
                '- Петров Пётр (10.01.2024-12.01.2024, 13.01.2024-15.01.2024)'
            ),
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
        )

    def test_process_string_substitute_dates_and_no_substitutes(self):
        item = SimpleNamespace(
            main_person='Сидоров Сидор',
            main_dates=[
                AbsencePeriod(
                    start_date=datetime(2024, 2, 1),
                    end_date=datetime(2024, 2, 3),
                )
            ],
            substitutes=[
                SimpleNamespace(person='Кузнецов Кузьма', dates=['с 01.02 по 02.02'])
            ],
        )
        self.processor.process([item])
        call = self.calendar_manager.create_all_day_event.call_args.kwargs
        self.assertEqual(call['text'], 'Замещают:\n- Кузнецов Кузьма (с 01.02 по 02.02)')

        item_without_substitutes = SimpleNamespace(
            main_person='Орлов Олег',
            main_dates=[
                AbsencePeriod(
                    start_date=datetime(2024, 3, 1),
                    end_date=datetime(2024, 3, 2),
                )
            ],
        )
        self.calendar_manager.reset_mock()
        self.processor.process([item_without_substitutes])
        call = self.calendar_manager.create_all_day_event.call_args.kwargs
        self.assertEqual(call['text'], 'Заместители не указаны')

    def test_process_skips_items_without_required_attributes(self):
        bad_item = SimpleNamespace(foo='bar')
        self.processor.process([bad_item])
        self.storage.save_vacations.assert_called_once_with(vacations=[bad_item])
        self.calendar_manager.create_all_day_event.assert_not_called()

    def test_process_multiple_periods_creates_multiple_events(self):
        item = SimpleNamespace(
            main_person='Иванов Иван',
            main_dates=[
                AbsencePeriod(
                    start_date=datetime(2024, 1, 10),
                    end_date=datetime(2024, 1, 12),
                ),
                AbsencePeriod(
                    start_date=datetime(2024, 2, 10),
                    end_date=datetime(2024, 2, 12),
                ),
            ],
            substitutes=[],
        )
        self.processor.process([item])
        self.assertEqual(self.calendar_manager.create_all_day_event.call_count, 2)


if __name__ == '__main__':
    unittest.main()

