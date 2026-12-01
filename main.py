import asyncio, logging
from aiogram import Bot, Dispatcher
from aiogram.types import ErrorEvent
from config import load_settings
from database.db import make_db, init_db
from services.booking import BookingService
from services.reminders import reminder_loop
from handlers import admin, client

async def main():
    logging.basicConfig(level=logging.INFO)
    settings=load_settings(); engine,sessions=make_db(settings.database_url)
    await init_db(engine,sessions); bot=Bot(settings.token); dp=Dispatcher()
    dp['settings']=settings; dp['booking']=BookingService(sessions,settings.timezone)
    dp.include_router(admin.router); dp.include_router(client.router)
    @dp.errors()
    async def on_error(event: ErrorEvent):
        logging.exception('Ошибка обработки обновления',exc_info=event.exception)
        if event.update.callback_query:
            try: await event.update.callback_query.answer('Произошла ошибка. Попробуйте снова.',show_alert=True)
            except Exception: pass
        elif event.update.message: await event.update.message.answer('Произошла ошибка. Попробуйте снова.')
        return True
    task=asyncio.create_task(reminder_loop(bot,sessions,settings))
    try: await dp.start_polling(bot)
    finally:
        task.cancel(); await asyncio.gather(task,return_exceptions=True); await bot.session.close(); await engine.dispose()
if __name__ == '__main__': asyncio.run(main())
