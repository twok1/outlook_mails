import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.models import EmailData
from src.utils import Config

logger = logging.getLogger(__name__)


class ErrorArchive:
    """Сохраняет письма, которые не удалось разобрать, в папку ошибок парсера."""

    def __init__(self, settings: Config) -> None:
        self.base_path = settings.data_path / 'errors'

    @staticmethod
    def _safe_filename(message_id: str) -> str:
        safe = re.sub(r'[^0-9A-Za-z._-]', '_', message_id)
        if not safe:
            safe = 'message'
        # Ограничиваем длину имени файла, чтобы не упереться в лимит Windows
        return f'{safe[:150]}.json'

    def save(self, parser_name: str, message: EmailData, reason: str) -> Path:
        parser_dir = self.base_path / parser_name
        parser_dir.mkdir(parents=True, exist_ok=True)
        file_path = parser_dir / self._safe_filename(message.message_id)

        payload = {
            'saved_at': datetime.now().isoformat(timespec='seconds'),
            'parser': parser_name,
            'message_id': message.message_id,
            'subject': message.subject,
            'sender': message.sender,
            'received_date': message.received_date.isoformat(),
            'msg_type': message.msg_type,
            'reason': reason,
            'body': message.body,
        }
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        logger.error('Письмо %s сохранено в папку ошибок %s: %s', message.message_id, parser_dir, reason)
        return file_path
