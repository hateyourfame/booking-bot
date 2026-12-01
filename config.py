import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

load_dotenv()
@dataclass(frozen=True)
class Settings:
    token: str
    admin_ids: frozenset[int]
    business: str
    timezone: ZoneInfo
    database_url: str
    reminder_hours: int

def load_settings() -> Settings:
    token = os.getenv('BOT_TOKEN', '')
    if not token or token == '123456:replace_with_token':
        raise ValueError('Укажите BOT_TOKEN в .env')
    ids = frozenset(int(x.strip()) for x in os.getenv('ADMIN_IDS', '').split(',') if x.strip())
    hours = int(os.getenv('REMINDER_HOURS', '24'))
    if hours < 1:
        raise ValueError('REMINDER_HOURS должно быть больше нуля')
    return Settings(token, ids, os.getenv('BUSINESS_NAME', 'BARBER CLUB'), ZoneInfo(os.getenv('TIMEZONE', 'Europe/Moscow')), os.getenv('DATABASE_URL', 'sqlite+aiosqlite:///./booking.db'), hours)
