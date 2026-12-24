import re
import logging

from datetime import datetime
from typing import List, Optional, Tuple

from src.models import CommandTrip, EmailData, LetterType
from src.core.interfaces import BaseMailParser

logger = logging.getLogger(__name__)

class TripEmailParser(BaseMailParser):
    DATES_LINE_PHRASE = 'Вы направлены в командировку с '
    DATES_PATTERN = '%d.%m.%Y'
    LOCATION_LINE_PHRASE = 'В: '
    PURPOSE_LINE_PHRASE = 'С целью - '
    CHANGED_COMMAND_PHRASE = 'Условия указанной командировки изменены. Ознакомьтесь, пожалуйста, с новыми условиями.'
    
    def run(self, messages: List[EmailData]) -> List[CommandTrip]:
        parsed_messages = []
        self.failures = {}
        for message in messages:
            try:
                trip = self.parse(message)
                if trip:
                    parsed_messages.append(trip)
            except Exception as e:
                reason = f'{type(e).__name__}: {e}'
                self.failures[message.message_id] = reason
                logger.error(
                    f'Ошибка при парсинге письма {message.message_id}: {reason}',
                    exc_info=True,
                )
                continue
        return parsed_messages
        
    def parse(self, msg: EmailData) -> Optional[CommandTrip]:
        
        start_date, end_date, order_date, letter_type, order_number, location, purpose = self._parse_and_check_for_errors(msg)
        
        return CommandTrip(
            email_data=msg,
            start_date=start_date,
            end_date=end_date,
            order_date=order_date,
            order_number=order_number,
            location=location,
            purpose=purpose,
            letter_type=letter_type
        )
    
    def _parse_and_check_for_errors(self, msg: EmailData) -> Tuple[datetime, datetime, datetime, LetterType, str, str, str]:
        souce_line, start_date, end_date, order_date, letter_type = self._parse_dates(msg.body)
        order_number = self._parse_order_number(souce_line)
        location = self._parse_location(msg.body)
        purpose = self._parse_purpose(msg.body)
        for val, descr in (
            (start_date, 'дата начала'),
            (end_date, 'дата окончания'),
            (order_date, 'дата приказа'), 
            (order_number, 'номер приказа'),
            (location, 'место командирования'),
            (purpose, 'цель командирования')
        ):
            if not val:
                raise ValueError(f'Ошибка парсинга {msg.body}, не найден {descr}')
        return start_date, end_date, order_date, letter_type, order_number, location, purpose
    
    def _parse_dates(self, body: str) -> Tuple[str, datetime, datetime, datetime, LetterType]:
        letter_type = LetterType.NEW
        for source_line in body.splitlines():
            if source_line == self.CHANGED_COMMAND_PHRASE:
                letter_type = LetterType.UPDATE
            if source_line.startswith(self.DATES_LINE_PHRASE):
                line = re.findall(r'\d\d\.\d\d\.\d{4}', source_line)
                if len(line) == 3:
                    start, end, order = tuple(map(lambda d: datetime.strptime(d, self.DATES_PATTERN), line))
                    return source_line, start, end, order, letter_type
        raise ValueError('Ошибка парсинга тела письма')
                
    def _parse_order_number(self, line) -> str:
        order_num = re.search(r'№ ([^.]+)\.', line)
        if order_num:
            return order_num.group(1)
        raise ValueError("Ошибка парсинга номера приказа")
    
    def _parse_location(self, body: str) -> str:
        for line in body.splitlines():
            if line.startswith(self.LOCATION_LINE_PHRASE):
                location = re.search(rf'{self.LOCATION_LINE_PHRASE}([^\n]+)\.', line)
                if location:
                    return location.group(1)
        raise ValueError("Ошибка парсинга места командирования")
                
    def _parse_purpose(self, body: str) -> str:
        for line in body.splitlines():
            if line.startswith(self.PURPOSE_LINE_PHRASE):
                purpose = re.search(rf'{self.PURPOSE_LINE_PHRASE}([^\n]+)', line)
                if purpose:
                    return purpose.group(1)
        raise ValueError("Ошибка парсинга цели команлирования")