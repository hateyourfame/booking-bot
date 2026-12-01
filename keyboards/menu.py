from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def buttons(rows): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=text, callback_data=data)] for text,data in rows])
def main_menu(): return buttons([('📋 Услуги и запись','services'),('📅 Мои записи','my'),('🔔 Настроить напоминания','reminders')])
