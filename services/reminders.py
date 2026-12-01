import asyncio, logging
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from database.models import Booking, Client, Master, Service
from services.booking import utc_naive, local_time

async def reminder_loop(bot, sessions, settings):
    while True:
        try:
            now=datetime.now(timezone.utc)
            async with sessions() as s:
                rows=(await s.execute(select(Booking,Client,Service,Master).join(Client).join(Service).join(Master).where(Booking.status=='active',Booking.reminded==False,Client.reminders==True,Booking.starts_at>utc_naive(now),Booking.starts_at<=utc_naive(now+timedelta(hours=settings.reminder_hours))))).all()
                for b,c,svc,m in rows:
                    try:
                        await bot.send_message(c.id,f'Напоминаем: {svc.name}, {m.name}, {local_time(b.starts_at,settings.timezone):%d.%m.%Y %H:%M} ({settings.timezone.key}).')
                        b.reminded=True; await s.commit()
                    except Exception: logging.exception('Не удалось отправить напоминание для записи %s',b.id); await s.rollback()
        except asyncio.CancelledError: raise
        except Exception: logging.exception('Ошибка обработки напоминаний')
        await asyncio.sleep(60)
