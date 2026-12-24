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

    @staticmethod
    def _item_message_id(item):
        email_data = getattr(item, 'email_data', None)
        if email_data is not None:
            message_id = getattr(email_data, 'message_id', None)
            if message_id:
                return message_id
        return getattr(item, 'email_id', None)

    def _archive_failures(
        self,
        handler_name: str,
        messages: List,
        failures: Dict[str, str],
    ) -> List:
        """Сохраняет проблемные письма в папку ошибок обработчика."""
        archived = []
        for message in messages:
            reason = failures.get(message.message_id)
            if not reason:
                continue
            try:
                self.error_archive.save(handler_name, message, reason)
                archived.append(message)
            except Exception:
                self.logger.error(
                    f'Не удалось сохранить письмо {message.message_id} в папку ошибок',
                    exc_info=True,
                )
        return archived

    def _mark(self, method_name: str, messages, handler_name: str,
              *args, **kwargs) -> bool:
        if not messages:
            return True
        try:
            method = getattr(self.processed_storage, method_name)
            method(messages, handler_name, *args, **kwargs)
            return True
        except Exception:
            self.logger.error(
                f'Ошибка сохранения статуса {handler_name} ({method_name})',
                exc_info=True,
            )
            return False

    def _archive_and_mark_terminal(
        self,
        handler_name: str,
        messages: List,
        failures: Dict[str, str],
    ) -> bool:
        """Архивирует письма и помечает обработчик failed с признаком terminal."""
        ok = True
        archived = self._archive_failures(handler_name, messages, failures)
        if len(archived) != len(messages):
            ok = False
        for message in archived:
            reason = failures[message.message_id]
            if not self._mark(
                'mark_failed',
                [message],
                handler_name,
                reason,
                terminal=True,
            ):
                ok = False
        return ok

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
                self.logger.info(
                    f'[{parser_name}] писем по фильтру: {len(messages)}, новых к обработке: 0'
                )
                continue

            self.logger.info(
                f'[{parser_name}] писем по фильтру: {len(messages)}, новых к обработке: {len(new_messages)}'
            )

            try:
                parsed_items = route.parser.run(new_messages)
            except Exception as e:
                reason = f'{type(e).__name__}: {e}'
                self.logger.error(f'Ошибка парсера {parser_name}', exc_info=True)
                success = False
                failures = {msg.message_id: reason for msg in new_messages}
                if not self._archive_and_mark_terminal(
                    parser_name, new_messages, failures
                ):
                    success = False
                continue

            raw_failures = getattr(route.parser, 'failures', None)
            failures = dict(raw_failures) if isinstance(raw_failures, dict) else {}
            failed_messages = [
                msg for msg in new_messages if msg.message_id in failures
            ]
            good_messages = [
                msg for msg in new_messages if msg.message_id not in failures
            ]

            if failed_messages:
                success = False
                self.logger.error(
                    f'[{parser_name}] ошибок парсинга: {len(failed_messages)}'
                )
                failed_map = {msg.message_id: failures[msg.message_id] for msg in failed_messages}
                if not self._archive_and_mark_terminal(
                    parser_name, failed_messages, failed_map
                ):
                    success = False

            parsed_ids = {
                message_id
                for item in parsed_items
                if (message_id := self._item_message_id(item))
            }
            if parsed_items and not parsed_ids:
                # Неизвестный тип результата — сопоставить с письмами нельзя
                no_result_messages = []
            else:
                no_result_messages = [
                    msg for msg in good_messages if msg.message_id not in parsed_ids
                ]

            if no_result_messages:
                success = False
                self.logger.error(
                    f'[{parser_name}] парсер не вернул результат для писем: '
                    f'{len(no_result_messages)}'
                )
                no_result_failures = {
                    msg.message_id: 'Парсер не вернул результат (письмо не распознано)'
                    for msg in no_result_messages
                }
                if not self._archive_and_mark_terminal(
                    parser_name, no_result_messages, no_result_failures
                ):
                    success = False
                no_result_ids = {msg.message_id for msg in no_result_messages}
                good_messages = [
                    msg for msg in good_messages if msg.message_id not in no_result_ids
                ]

            if good_messages:
                if not self._mark('mark_ok', good_messages, parser_name):
                    success = False

            if not parsed_items:
                self.logger.info(f'[{parser_name}] разобрано писем: 0')
                continue

            self.logger.info(f'[{parser_name}] разобрано писем: {len(parsed_items)}')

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

            raw_processor_failures = getattr(route.processor, 'failures', None)
            processor_failures = (
                dict(raw_processor_failures)
                if isinstance(raw_processor_failures, dict)
                else {}
            )
            if processor_failures:
                success = False
                failed_processor_messages = [
                    msg for msg in good_messages
                    if msg.message_id in processor_failures
                ]
                ok_processor_messages = [
                    msg for msg in good_messages
                    if msg.message_id not in processor_failures
                ]
                if failed_processor_messages:
                    self.logger.error(
                        f'[{processor_name}] ошибок обработки: '
                        f'{len(failed_processor_messages)}'
                    )
                    failed_map = {
                        msg.message_id: processor_failures[msg.message_id]
                        for msg in failed_processor_messages
                    }
                    if not self._archive_and_mark_terminal(
                        processor_name, failed_processor_messages, failed_map
                    ):
                        success = False
                if ok_processor_messages:
                    if not self._mark(
                        'mark_ok', ok_processor_messages, processor_name
                    ):
                        success = False
                self.logger.info(
                    f'[{processor_name}] обработано писем: {len(ok_processor_messages)}'
                )
            else:
                if not self._mark('mark_ok', good_messages, processor_name):
                    success = False
                self.logger.info(
                    f'[{processor_name}] обработано писем: {len(good_messages)}'
                )

        return success
