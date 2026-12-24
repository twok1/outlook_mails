import logging
import sys
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parent.parent
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'


def _setup_early_logging() -> None:
    """Настраивает логирование до проверки сервера, без импорта тяжёлых модулей."""
    log_dir = APP_ROOT / 'logs'
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / 'app.log'

    handlers = [logging.FileHandler(log_file, encoding='utf-8')]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))

    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, handlers=handlers)
    logging.info('Настройка логгера. Файл логов: %s', log_file)


def main() -> int:
    """Однократный запуск: проверка сервера, затем обработка почты."""
    _setup_early_logging()
    logger = logging.getLogger(__name__)

    from .preflight import DEFAULT_MAIL_PORT, check_server_available, load_mail_server

    try:
        server = load_mail_server()
    except Exception:
        logger.error('Не удалось определить адрес почтового сервера', exc_info=True)
        return 1

    logger.info('Проверка доступности почтового сервера %s:%s...', server, DEFAULT_MAIL_PORT)
    if not check_server_available(server):
        logger.error(
            'Почтовый сервер %s:%s недоступен. Запуск отменён, модули приложения не загружены.',
            server,
            DEFAULT_MAIL_PORT,
        )
        return 1

    logger.info('Сервер доступен, загрузка приложения...')

    from .application import Application

    try:
        app = Application()
        success = app.run()
    except Exception:
        logger.error('Ошибка выполнения приложения', exc_info=True)
        return 1

    if not success:
        logger.error('Работа завершена с ошибками.')
        return 1

    logger.info('Работа завершена.')
    return 0
