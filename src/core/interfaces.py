from abc import ABC, abstractmethod
from typing import List, Any

from src.models import EmailData

class BaseMailParser(ABC):
    """Базовый парсер. Именем обработчика является имя его класса."""

    @property
    def name(self) -> str:
        return type(self).__name__

    @abstractmethod
    def run(self, items: List[EmailData]) -> List[Any]:
        """Принимает сырые письма, возвращаем распарсеные"""
        pass


class BaseMailProcessor(ABC):
    """Базовый обработчик. Именем обработчика является имя его класса."""

    @property
    def name(self) -> str:
        return type(self).__name__

    @abstractmethod
    def process(self, items: List[Any]) -> None:
        """выполняет операции с парсеными письмами"""
        pass