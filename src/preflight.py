import os
import socket
from pathlib import Path

from dotenv import load_dotenv


APP_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = APP_ROOT / '.env'
DEFAULT_MAIL_PORT = 443
DEFAULT_TIMEOUT = 3.0


def load_mail_server() -> str:
    """Возвращает адрес почтового сервера из .env."""
    load_dotenv(dotenv_path=ENV_PATH)
    server = (os.getenv('SERV') or '').strip()
    if not server:
        raise RuntimeError(f'Не задан SERV в {ENV_PATH}')
    return server


def check_server_available(
    host: str,
    port: int = DEFAULT_MAIL_PORT,
    timeout: float = DEFAULT_TIMEOUT,
) -> bool:
    """Проверяет доступность сервера TCP-подключением (без загрузки тяжёлых модулей)."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False
