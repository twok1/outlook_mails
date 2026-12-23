__all__ = [
    'get_routes',
]


def __getattr__(name):
    # Ленивый импорт, чтобы избежать циклического импорта
    # (парсеры импортируют src.core.interfaces, а mail_routes — парсеры).
    if name == 'get_routes':
        from .mail_routes import get_routes
        return get_routes
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
