#!/usr/bin/env python
"""Диагностика цепочки: фильтр маршрута -> парсер -> процессор.

Примеры:
    python debug_mail.py --subject "Отсутствие Иванов"
    python debug_mail.py --id "AAMk..."
    python debug_mail.py --subject "Отсутствие Иванов" --reset

По умолчанию скрипт ничего не меняет: только читает почту, статусы и
локальные файлы data. С --reset удаляет статусы найденных писем из
processed_messages.json, чтобы следующий запуск обработал их заново.
"""
import argparse
import json
import sys
from types import SimpleNamespace
from typing import Dict, List

from src.core.mail_routes import trip_query, vacation_query
from src.integrations.filesystem import ProcessedMessagesStorage, TripDirectoryManager
from src.integrations.outlook import EmailReader, OutlookConnector
from src.models import CommandTrip
from src.parsers import AbsenceMailParser, TripEmailParser
from src.processors import CommandTripProcessor, VacationProcessor
from src.utils import settings


def _build_routes():
    return [
        SimpleNamespace(
            query=trip_query,
            parser=TripEmailParser(),
            processor_name=CommandTripProcessor.__name__,
        ),
        SimpleNamespace(
            query=vacation_query,
            parser=AbsenceMailParser(),
            processor_name=VacationProcessor.__name__,
        ),
    ]


def _status_line(statuses: Dict[str, dict], handler_name: str) -> str:
    entry = statuses.get(handler_name)
    if not entry:
        return 'нет статуса'
    status = entry.get('status', '?')
    if status == 'failed' and entry.get('error'):
        return f"failed ({entry['error']})"
    return status


def _find_trip_dirs(order_number: str, year: int):
    base = settings.trips_base_path
    key = TripDirectoryManager._normalize_order_key(order_number)
    result = []
    for root in (base, base / str(year)):
        if not root.exists():
            continue
        for item in root.iterdir():
            if not item.is_dir():
                continue
            match = TripDirectoryManager.DIR_PATTERN.match(item.name)
            if not match:
                continue
            if TripDirectoryManager._normalize_order_key(match.group('order')) == key:
                result.append(item)
    return result


def _find_error_file(parser_name: str, message_id: str):
    root = settings.data_path / 'errors'
    if not root.exists():
        return None
    # Ищем по всем папкам обработчиков: ошибка может быть от парсера или процессора
    for path in root.glob('*/*.json'):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            continue
        if data.get('message_id') == message_id:
            return path
    return None


def _print_parse_details(route, msg):
    parser_name = route.parser.name
    processor_name = route.processor_name
    try:
        parsed_items = route.parser.run([msg])
    except Exception as exc:
        print(f"  ПАРСЕР УПАЛ ЦЕЛИКОМ: {type(exc).__name__}: {exc}")
        return
    failures = getattr(route.parser, 'failures', {}) or {}
    if failures:
        print(f"  ОШИБКА ПАРСЕРА: {failures.get(msg.message_id)}")
        err_file = _find_error_file(parser_name, msg.message_id)
        if err_file:
            print(f"  Архив ошибки: {err_file}")
        else:
            print("  Файла в data/errors для этого письма нет")
    if not parsed_items:
        print("  Парсер вернул пустой список без исключения (письмо не распознано)")
        return
    for item in parsed_items:
        if isinstance(item, CommandTrip):
            print(f"  Командировка: приказ {item.order_number} от {item.order_date:%d.%m.%Y}")
            print(f"    {item.start_date:%d.%m.%Y} - {item.end_date:%d.%m.%Y}, {item.location}")
            print(f"    цель: {item.purpose}, тип: {item.letter_type.value}")
            dirs = _find_trip_dirs(item.order_number, item.start_date.year)
            if dirs:
                for d in dirs:
                    print(f"    Папка на диске: {d}")
            else:
                print("    Папка на диске НЕ найдена")
        else:
            try:
                data = item.model_dump(mode='json')
            except Exception:
                data = repr(item)
            print("  Результат парсера:")
            print('    ' + json.dumps(data, ensure_ascii=False, default=str))

            email_id = getattr(item, 'email_id', None)
            main_person = getattr(item, 'main_person', None)
            main_dates = getattr(item, 'main_dates', []) or []
            if email_id and main_person and main_dates and hasattr(main_dates[0], 'start_date'):
                subject = f'Отсутствие {main_person}'
                events_file = settings.data_path / 'existing_events.json'
                try:
                    events = json.loads(events_file.read_text(encoding='utf-8')) if events_file.exists() else {}
                except Exception:
                    events = {}
                for period in main_dates:
                    key = (
                        f"{email_id}|{period.start_date.isoformat()}|"
                        f"{period.end_date.isoformat()}|{subject}"
                    )
                    event_id = events.get(key)
                    print(
                        f"    Событие {subject} {period.start_date:%d.%m.%Y}-{period.end_date:%d.%m.%Y}: "
                        + (f"есть в existing_events.json ({event_id})" if event_id else "НЕТ в existing_events.json")
                    )
            if email_id:
                vac_file = settings.data_path / 'vacations.json'
                found_in_vac = False
                if vac_file.exists():
                    try:
                        raw = json.loads(vac_file.read_text(encoding='utf-8'))
                        found_in_vac = any(
                            v.get('email_id') == email_id for v in raw.get('vacations', [])
                        )
                    except Exception:
                        pass
                print(f"    В vacations.json: {'да' if found_in_vac else 'нет'}")
    print(f"  Ожидаемый обработчик: {processor_name}, парсер: {parser_name}")


def main() -> int:
    arg_parser = argparse.ArgumentParser(description='Отладка обработки писем')
    arg_parser.add_argument('--subject', help='подстрока темы письма')
    arg_parser.add_argument('--id', dest='message_id', help='ID письма')
    arg_parser.add_argument('--limit', type=int, default=20)
    arg_parser.add_argument('--parse', action='store_true', help='запустить парсер даже без --subject/--id')
    arg_parser.add_argument('--reset', action='store_true', help='удалить статусы найденных писем')
    args = arg_parser.parse_args()

    if args.reset and not (args.subject or args.message_id):
        arg_parser.error('--reset требует --subject или --id')

    routes = _build_routes()
    connector = OutlookConnector()
    reader = EmailReader(outlook=connector)
    storage = ProcessedMessagesStorage(settings=settings)

    found: Dict[str, object] = {}
    matches: Dict[str, List] = {}
    for route in routes:
        try:
            messages = reader.run(query=route.query)
        except Exception as exc:
            print(f"Ошибка чтения почты для {route.parser.name}: {type(exc).__name__}: {exc}")
            continue
        for msg in messages:
            if args.message_id and msg.message_id != args.message_id:
                continue
            if args.subject and args.subject.lower() not in msg.subject.lower():
                continue
            found[msg.message_id] = msg
            matches.setdefault(msg.message_id, []).append(route)

    # Если фильтр по теме ничего не нашёл в маршрутах — ищем письмо в ящике напрямую
    if args.subject and not found:
        print("Среди писем, прошедших фильтры маршрутов, совпадений нет.")
        try:
            raw_messages = list(
                connector.outlook.inbox.filter(subject__contains=args.subject)
            )[:args.limit]
        except Exception as exc:
            print(f"Прямой поиск по ящику тоже не удался: {type(exc).__name__}: {exc}")
            raw_messages = []
        if raw_messages:
            print("Найдены письма в ящике, НЕ прошедшие фильтр маршрута:")
            for raw in raw_messages:
                print(f"  ID: {raw.id}")
                print(f"  Тема: {raw.subject}")
                print(f"  Отправитель: {raw.sender.email_address if raw.sender else '?'}")
                print(f"  Получено: {raw.datetime_received}")
                print("  Проверь отправителя и точную тему относительно фильтра из src/core/mail_routes.py")
            return 0
        return 0

    if not found:
        print("Письма не найдены.")
        return 0

    ordered = sorted(found.values(), key=lambda m: m.received_date, reverse=True)
    for msg in ordered[:args.limit]:
        print('=' * 80)
        print(f"ID: {msg.message_id}")
        print(f"Тема: {msg.subject}")
        print(f"Отправитель: {msg.sender}")
        print(f"Получено: {msg.received_date}")
        statuses = storage.get_message_status(msg.message_id)
        for route in matches[msg.message_id]:
            parser_name = route.parser.name
            processor_name = route.processor_name
            print(f"Маршрут: {parser_name} -> {processor_name}")
            print(f"  Статус {parser_name}: {_status_line(statuses, parser_name)}")
            print(f"  Статус {processor_name}: {_status_line(statuses, processor_name)}")
            pending = storage.filter_pending(
                [msg],
                [parser_name, processor_name],
                terminal_failed_handlers=(parser_name,),
            )
            print(f"  Будет обработано следующим запуском: {'ДА' if pending else 'НЕТ'}")
            if not pending:
                failed_handlers = [
                    h for h in (parser_name, processor_name)
                    if statuses.get(h, {}).get('status') == 'failed'
                ]
                if failed_handlers:
                    for handler_name in failed_handlers:
                        entry = statuses.get(handler_name, {})
                        err_file = _find_error_file(handler_name, msg.message_id)
                        print(
                            f"  Ошибка обработчика {handler_name}: {entry.get('error')}. "
                            f"Архив: {err_file or 'не найден'}"
                        )
                else:
                    print("  Письмо уже отмечено обработанным. Если результата в календаре/папке нет —")
                    print("  проверь разбор ниже и при необходимости запусти с --reset.")
            should_parse = args.parse or bool(args.subject or args.message_id)
            if should_parse:
                _print_parse_details(route, msg)
            if args.reset:
                removed = storage.remove_message(msg.message_id)
                print(f"  RESET: статусы письма {'удалены' if removed else 'не найдены'}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
