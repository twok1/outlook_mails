import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from src.utils import Config

logger = logging.getLogger(__name__)


class CalendarEventStorage:
    """Хранит ID созданных событий календаря, чтобы не создавать их повторно."""

    def __init__(self, settings: Config) -> None:
        self.storage_dir = settings.data_path
        self.storage_dir.mkdir(exist_ok=True)
        self.storage_file = self.storage_dir / 'existing_events.json'
        self._ensure_exists()

    def _ensure_exists(self) -> None:
        if not self.storage_file.exists():
            with open(self.storage_file, 'w', encoding='utf-8') as f:
                json.dump({}, f, ensure_ascii=False, indent=2)

    def _read(self) -> Dict[str, str]:
        try:
            with open(self.storage_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, FileNotFoundError):
            return {}

    def _write(self, data: Dict[str, str]) -> None:
        with open(self.storage_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _key(email_id: str, start: datetime, end: datetime, subject: str) -> str:
        return (
            f"{email_id}|{start.isoformat()}|{end.isoformat()}|{subject}"
        )

    def get_event_id(
        self,
        email_id: str,
        start: datetime,
        end: datetime,
        subject: str,
    ) -> Optional[str]:
        return self._read().get(self._key(email_id, start, end, subject))

    def add_event(
        self,
        email_id: str,
        start: datetime,
        end: datetime,
        subject: str,
        event_id: str,
    ) -> bool:
        key = self._key(email_id, start, end, subject)
        data = self._read()
        if key in data:
            return False
        data[key] = str(event_id)
        self._write(data)
        return True

    def clear(self) -> None:
        self._write({})
