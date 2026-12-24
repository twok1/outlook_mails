import logging
from typing import Dict, List

from src.integrations.outlook import EmailReader, OutlookConnector
from src.core import get_routes
from src.utils import settings, setup_logging
from src.integrations.filesystem import (
    ErrorArchive,
    ProcessedMessagesStorage,
)


class Application:
    def __init__(self) -> None:
        setup_logging(app_root=settings.app_root)
        self.logger = logging.getLogger(__name__)
        self.logger.info('Запуск приложения...')

        self.outlook = OutlookConnector()
        self.logger.info('OutlookConnector загружен')
        self.mail_reader = EmailReader(outlook=self.outlook)

        self.processed_storage = ProcessedMessagesStorage(settings=settings)
        self.logger.info('ProcessedMessagesStorage загружен')
        self.error_archive = ErrorArchive(settings=settings)

    def _archive_failures(
        self,
        parser_name: str,
        messages: List,
        failures: Dict[str, str],
    ) -> List:
        """Сохраняет письма с ошибкой парсинга. Возвращает успешно сохранённые."""
        archived = []
        for message in messages:
            reason = failures.get(message.message_id)
            if not reason:
                continue
            try:
                self.error_archive.save(parser_name, message, reason)
                archived.append(message)
            except Exception:
                self.logger.error(
                    f'Не удалось сохранить письмо {message.message_id} в папку ошибок',
                    exc_info=True,
                )
        return archived

    def _mark(self, method_name: str, messages, handler_name: str, *args) -> bool:
        if not messages:
            return True
        try:
            method = getattr(self.processed_storage, method_name)
            method(messages, handler_name, *args)
            return True
        except Exception:
            self.logger.error(
                f'Ошибка сохранения статуса {handler_name} ({method_name})',
                exc_info=True,
            )
            return False

    def run(self) -> bool:
        """Выполняет один проход по всем маршрутам.

        Возвращает True, только если все маршруты обработаны без ошибок.
        При ошибке одного шага остальные письма и маршруты всё равно
        обрабатываются, чтобы выполнить максимум полезной работы за запуск.
        """
        success = True
        routes = get_routes(outlook_connector=self.outlook, settings=settings)
        handler_names = []
        for route in routes:
            handler_names.extend([route.parser.name, route.processor.name])
        duplicates = {n for n in handler_names if handler_names.count(n) > 1}
        if duplicates:
            self.logger.error(
                'Обнаружены неуникальные имена обработчиков: %s',
                ', '.join(sorted(duplicates)),
            )
            return False

        for route in routes:
            parser_name = route.parser.name
            processor_name = route.processor.name

            try:
                messages = self.mail_reader.run(query=route.query)
            except Exception:
                self.logger.error('Ошибка при чтении почты', exc_info=True)
                success = False
                continue

            try:
                new_messages = self.processed_storage.filter_pending(
                    messages,
                    [parser_name, processor_name],
                    terminal_failed_handlers=(parser_name,),
                )
            except Exception:
                self.logger.error('Ошибка чтения статусов обработанных писем', exc_info=True)
                success = False
                continue

            if not new_messages:
                continue

            try:
                parsed_items = route.parser.run(new_messages)
            except Exception as e:
                reason = f'{type(e).__name__}: {e}'
                self.logger.error(f'Ошибка парсера {parser_name}', exc_info=True)
                success = False
                failures = {msg.message_id: reason for msg in new_messages}
                archived = self._archive_failures(parser_name, new_messages, failures)
                if len(archived) != len(new_messages):
                    success = False
                if not self._mark('mark_failed', archived, parser_name, reason):
                    success = False
                continue

            failures = getattr(route.parser, 'failures', {}) or {}
            failed_messages = [
                msg for msg in new_messages if msg.message_id in failures
            ]
            good_messages = [
                msg for msg in new_messages if msg.message_id not in failures
            ]

            if failed_messages:
                success = False
                archived = self._archive_failures(parser_name, failed_messages, failures)
                if len(archived) != len(failed_messages):
                    success = False
                by_id = {msg.message_id: failures[msg.message_id] for msg in archived}
                for msg in archived:
                    if not self._mark(
                        'mark_failed', [msg], parser_name, by_id[msg.message_id]
                    ):
                        success = False

            if good_messages:
                if not self._mark('mark_ok', good_messages, parser_name):
                    success = False

            if not parsed_items:
                # Парсер ничего не вернул (например, письмо не относится к делу)
                if good_messages:
                    if not self._mark('mark_ok', good_messages, processor_name):
                        success = False
                continue

            try:
                route.processor.process(parsed_items)
            except Exception as e:
                reason = f'{type(e).__name__}: {e}'
                self.logger.error(
                    f'Ошибка обработки писем ({processor_name})',
                    exc_info=True,
                )
                success = False
                if not self._mark('mark_failed', good_messages, processor_name, reason):
                    success = False
                continue

            if not self._mark('mark_ok', good_messages, processor_name):
                success = False

        return success
