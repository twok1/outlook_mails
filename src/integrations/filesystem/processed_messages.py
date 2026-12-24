import json
import logging
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Sequence, Set

from src.models import EmailData
from src.utils import Config

logger = logging.getLogger(__name__)

# Миграция старого формата (message_id -> [имена парсеров])
# и промежуточных имён на имена классов-обработчиков.
LEGACY_HANDLER_MAP = {
    'TripEmailParser': ('TripEmailParser', 'CommandTripProcessor'),
    'AbsenceMailParser': ('AbsenceMailParser', 'VacationProcessor'),
    'VacationMailParser': ('VacationMailParser',),
    'trip_parser': ('TripEmailParser',),
    'trip_processor': ('CommandTripProcessor',),
    'absence_parser': ('AbsenceMailParser',),
    'vacation_parser': ('VacationMailParser',),
    'vacation_processor': ('VacationProcessor',),
}


class ProcessedMessagesStorage:
    """Хранит статусы обработки писем по схеме message_id -> handler_name -> статус.

    Пример:
    {
      "message_id": {
        "trip_parser": {"status": "ok", "updated_at": "..."},
        "trip_processor": {"status": "failed", "error": "...", "updated_at": "..."}
      }
    }
    """

    STATUS_OK = 'ok'
    STATUS_FAILED = 'failed'

    def __init__(self, settings: Config) -> None:
        self.file_path = settings.data_path / 'processed_messages.json'
        self._ensure_exists()

    def _ensure_exists(self):
        """Создает пустой JSON-словарь, если файла еще нет."""
        if not self.file_path.exists():
            self._write({})

    def _normalize_entry(self, value) -> Dict[str, dict]:
        if isinstance(value, list):
            # Старый формат: список имён обработчиков
            result: Dict[str, dict] = {}
            for legacy_name in value:
                if not isinstance(legacy_name, str):
                    continue
                for name in LEGACY_HANDLER_MAP.get(legacy_name, (legacy_name,)):
                    result[name] = {'status': self.STATUS_OK}
            return result
        if isinstance(value, dict):
            # Новый формат: {handler_name: {"status": ...}},
            # с поддержкой промежуточных имён-алиасов.
            result = {}
            for name, status_data in value.items():
                if not isinstance(status_data, dict):
                    continue
                for mapped_name in LEGACY_HANDLER_MAP.get(name, (name,)):
                    result[mapped_name] = status_data
            return result
        return {}

    def _read(self) -> Dict[str, Dict[str, dict]]:
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                raw = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError, OSError):
            return {}
        if not isinstance(raw, dict):
            return {}
        return {
            message_id: self._normalize_entry(value)
            for message_id, value in raw.items()
        }

    def _write(self, data: Dict[str, Dict[str, dict]]):
        with open(self.file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec='seconds')

    def _mark(self, messages: Sequence[EmailData], handler_name: str,
              status: str, error: Optional[str] = None,
              terminal: bool = False) -> None:
        history = self._read()
        for msg in messages:
            entry = history.setdefault(msg.message_id, {})
            item = {'status': status, 'updated_at': self._now()}
            if error:
                item['error'] = error
            if terminal:
                item['terminal'] = True
            entry[handler_name] = item
        self._write(history)

    def mark_ok(self, messages: Sequence[EmailData], handler_name: str) -> None:
        self._mark(messages, handler_name, self.STATUS_OK)

    def mark_failed(self, messages: Sequence[EmailData], handler_name: str,
                    error: str = '', terminal: bool = False) -> None:
        self._mark(messages, handler_name, self.STATUS_FAILED, error=error, terminal=terminal)

    def mark_as_processed(self, messages: Sequence[EmailData], module_name: str) -> None:
        """Совместимый алиас для mark_ok."""
        self.mark_ok(messages, module_name)

    def get_handler_status(self, message_id: str, handler_name: str) -> Optional[str]:
        entry = self._read().get(message_id, {}).get(handler_name)
        if isinstance(entry, dict):
            return entry.get('status')
        return None

    def get_handler_entry(self, message_id: str, handler_name: str) -> Optional[dict]:
        return self._read().get(message_id, {}).get(handler_name)

    def get_message_status(self, message_id: str) -> Dict[str, dict]:
        return self._read().get(message_id, {})

    def remove_message(self, message_id: str) -> bool:
        """Удаляет все статусы письма, чтобы оно попало в обработку повторно."""
        history = self._read()
        if message_id not in history:
            return False
        del history[message_id]
        self._write(history)
        return True

    def filter_new(self, messages: Sequence[EmailData], module_name: str) -> List[EmailData]:
        """Возвращает письма, для которых обработчик module_name ещё не завершился успешно."""
        history = self._read()
        result = []
        for msg in messages:
            status = history.get(msg.message_id, {}).get(module_name, {}).get('status')
            if status != self.STATUS_OK:
                result.append(msg)
        return result

    def filter_pending(
        self,
        messages: Sequence[EmailData],
        handler_names: Sequence[str],
        terminal_failed_handlers: Iterable[str] = (),
    ) -> List[EmailData]:
        """Возвращает письма, которые нужно обработать.

        Письмо считается обработанным, только если все handler_names имеют статус ok.
        Если у обработчика из terminal_failed_handlers статус failed, письмо
        пропускается (ошибка уже сохранена и повторно не обрабатывается).
        """
        history = self._read()
        terminal = set(terminal_failed_handlers)
        result = []
        for msg in messages:
            statuses = history.get(msg.message_id, {})
            terminal_skip = False
            pending = False
            for handler_name in handler_names:
                entry = statuses.get(handler_name, {})
                status = entry.get('status')
                if status == self.STATUS_FAILED and (
                    handler_name in terminal or entry.get('terminal')
                ):
                    terminal_skip = True
                    break
                if status != self.STATUS_OK:
                    pending = True
            if pending and not terminal_skip:
                result.append(msg)
        return result
