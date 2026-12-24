import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, call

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
        self.calendar_manager.create_all_day_event.return_value = 'event-1'
        self.event_storage = Mock()
        self.event_storage.get_event_id.return_value = None
        self.event_storage.add_event.return_value = True
        self.processor = VacationProcessor(
            vacation_storage=self.storage,
            calendar_manager=self.calendar_manager,
            event_storage=self.event_storage,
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
        self.event_storage.get_event_id.assert_not_called()
        self.assertIn(
            'mail-1',
            self.processor.failures,
        )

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
        self.event_storage.get_event_id.assert_called_once_with(
            'mail-2',
            datetime(2024, 1, 10),
            datetime(2024, 1, 15),
            'Отсутствие Иванов Иван',
        )
        self.calendar_manager.create_all_day_event.assert_called_once_with(
            subject='Отсутствие Иванов Иван',
            text=(
                'Замещают:\n'
                '- Петров Пётр (10.01.2024-12.01.2024, 13.01.2024-15.01.2024)'
            ),
            start_date=datetime(2024, 1, 10),
            end_date=datetime(2024, 1, 15),
        )
        self.event_storage.add_event.assert_called_once_with(
            'mail-2',
            datetime(2024, 1, 10),
            datetime(2024, 1, 15),
            'Отсутствие Иванов Иван',
            'event-1',
        )

    def test_process_skips_already_created_event(self):
        self.event_storage.get_event_id.return_value = 'existing-id'
        item = SimpleNamespace(
            email_id='mail-3',
            main_person='Иванов Иван',
            main_dates=[
                AbsencePeriod(
                    start_date=datetime(2024, 1, 10),
                    end_date=datetime(2024, 1, 12),
                )
            ],
            substitutes=[],
        )
        self.processor.process([item])
        self.calendar_manager.create_all_day_event.assert_not_called()
        self.event_storage.add_event.assert_not_called()

    def test_process_string_substitute_dates_and_no_substitutes(self):
        item = SimpleNamespace(
            email_id='mail-4',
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
        call_kwargs = self.calendar_manager.create_all_day_event.call_args.kwargs
        self.assertEqual(call_kwargs['text'], 'Замещают:\n- Кузнецов Кузьма (с 01.02 по 02.02)')

        item_without_substitutes = SimpleNamespace(
            email_id='mail-5',
            main_person='Орлов Олег',
            main_dates=[
                AbsencePeriod(
                    start_date=datetime(2024, 3, 1),
                    end_date=datetime(2024, 3, 2),
                )
            ],
        )
        self.calendar_manager.reset_mock()
        self.calendar_manager.create_all_day_event.return_value = 'event-2'
        self.processor.process([item_without_substitutes])
        call_kwargs = self.calendar_manager.create_all_day_event.call_args.kwargs
        self.assertEqual(call_kwargs['text'], 'Заместители не указаны')

    def test_process_empty_dates_records_failure_without_calendar_event(self):
        item = SimpleNamespace(
            email_id='mail-empty',
            main_person='Иванов Иван',
            main_dates=[],
            substitutes=[],
        )
        self.processor.process([item])
        self.calendar_manager.create_all_day_event.assert_not_called()
        self.assertIn('mail-empty', self.processor.failures)
        self.assertIn('Не найден период', self.processor.failures['mail-empty'])

    def test_process_skips_items_without_required_attributes(self):
        bad_item = SimpleNamespace(foo='bar')
        self.processor.process([bad_item])
        self.storage.save_vacations.assert_called_once_with(vacations=[bad_item])
        self.calendar_manager.create_all_day_event.assert_not_called()

    def test_process_multiple_periods_creates_multiple_events(self):
        self.calendar_manager.create_all_day_event.side_effect = ['ev-1', 'ev-2']
        item = SimpleNamespace(
            email_id='mail-6',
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
        self.assertEqual(self.event_storage.add_event.call_count, 2)

    def test_process_raises_if_event_not_created(self):
        self.calendar_manager.create_all_day_event.return_value = ''
        item = SimpleNamespace(
            email_id='mail-7',
            main_person='Иванов Иван',
            main_dates=[
                AbsencePeriod(
                    start_date=datetime(2024, 1, 10),
                    end_date=datetime(2024, 1, 12),
                )
            ],
            substitutes=[],
        )
        with self.assertRaises(RuntimeError):
            self.processor.process([item])
        self.event_storage.add_event.assert_not_called()

    def test_process_propagates_calendar_error(self):
        self.calendar_manager.create_all_day_event.side_effect = OSError('exchange down')
        item = SimpleNamespace(
            email_id='mail-8',
            main_person='Иванов Иван',
            main_dates=[
                AbsencePeriod(
                    start_date=datetime(2024, 1, 10),
                    end_date=datetime(2024, 1, 12),
                )
            ],
            substitutes=[],
        )
        with self.assertRaises(OSError):
            self.processor.process([item])


if __name__ == '__main__':
    unittest.main()
