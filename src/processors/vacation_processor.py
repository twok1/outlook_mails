from typing import Any, List

from src.core.interfaces import BaseMailProcessor
from src.integrations.filesystem import CalendarEventStorage, VacationStorage
from src.integrations.outlook import OutlookCalendarManager


class VacationProcessor(BaseMailProcessor):
    def __init__(
        self,
        vacation_storage: VacationStorage,
        calendar_manager: OutlookCalendarManager,
        event_storage: CalendarEventStorage,
    ) -> None:
        self.storage = vacation_storage
        self.calendar_manager = calendar_manager
        self.event_storage = event_storage
        self.failures = {}

    def process(self, items: List[Any]) -> None:
        self.failures = {}
        self.storage.save_vacations(vacations=items)

        for item in items:
            email_id = getattr(item, 'email_id', None)

            # Пропускаем, если парсер вернул некорректные данные
            if not hasattr(item, 'main_dates') or not hasattr(item, 'main_person'):
                if email_id:
                    self.failures[email_id] = (
                        'В результате парсинга нет обязательных полей '
                        '(main_person/main_dates)'
                    )
                continue

            subject = f"Отсутствие {item.main_person}"

            # Формируем тело сообщения с информацией о заместителях
            text_lines = []
            substitutes = getattr(item, 'substitutes', [])
            if substitutes:
                text_lines.append("Замещают:")
                for sub in substitutes:
                    dates_str = ""
                    if sub.dates:
                        # Поддержка дат в виде объектов (AbsencePeriod) или строк
                        if isinstance(sub.dates[0], str):
                            dates_str = ", ".join(sub.dates)
                        else:
                            dates_str = ", ".join([
                                f"{p.start_date.strftime('%d.%m.%Y')}-{p.end_date.strftime('%d.%m.%Y')}"
                                for p in sub.dates
                            ])
                    text_lines.append(f"- {sub.person} ({dates_str})")

            text = "\n".join(text_lines) if text_lines else "Заместители не указаны"

            valid_periods = [
                period for period in item.main_dates
                if hasattr(period, 'start_date') and hasattr(period, 'end_date')
            ]
            if not valid_periods:
                if email_id:
                    self.failures[email_id] = (
                        'Не найден период отсутствия для создания события календаря'
                    )
                continue

            # Передаем задачи на создание событий в OutlookCalendarManager
            for period in valid_periods:
                if email_id:
                    existing_id = self.event_storage.get_event_id(
                        email_id,
                        period.start_date,
                        period.end_date,
                        subject,
                    )
                    if existing_id:
                        continue

                event_id = self.calendar_manager.create_all_day_event(
                    subject=subject,
                    text=text,
                    start_date=period.start_date,
                    end_date=period.end_date,
                )
                if not event_id:
                    raise RuntimeError(
                        f"Не удалось создать событие календаря: {subject}"
                    )

                if email_id:
                    self.event_storage.add_event(
                        email_id,
                        period.start_date,
                        period.end_date,
                        subject,
                        event_id,
                    )
