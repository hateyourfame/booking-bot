from datetime import date
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message
from database.models import Service, Master
from services.booking import local_time

router=Router()
HELP = """Команды администратора:
/admin — помощь
/list — услуги и мастера с ID
/day ГГГГ-ММ-ДД — записи за день
/stats — количество записей сегодня
/add_service название | цена | длительность в минутах
/add_master имя
/disable_service ID или /disable_master ID
/schedule ID_мастера день_недели ЧЧ:ММ ЧЧ:ММ (день 1–7, понедельник — 1)
/dayoff ID_мастера день_недели
/cancel_booking ID"""
def time_to_min(value):
    h,m=map(int,value.split(':'))
    if not 0 <= h <= 23 or not 0 <= m <= 59: raise ValueError()
    return h*60+m
@router.message(Command('admin','list','day','stats','add_service','add_master','disable_service','disable_master','schedule','dayoff','cancel_booking'))
async def admin(m: Message, booking, settings):
    if not m.from_user or m.from_user.id not in settings.admin_ids:
        await m.answer('Доступ запрещён.'); return
    cmd, _, arg = (m.text or '').partition(' '); cmd=cmd.split('@')[0]
    try:
        if cmd == '/admin': await m.answer(HELP)
        elif cmd == '/list':
            services=await booking.services(); masters=await booking.masters()
            await m.answer('Услуги:\n'+('\n'.join(f'{x.id}: {x.name} — {x.price} ₽, {x.duration} мин' for x in services) or 'нет')+'\nМастера:\n'+('\n'.join(f'{x.id}: {x.name}' for x in masters) or 'нет'))
        elif cmd in ('/day','/stats'):
            from datetime import datetime
            day=date.fromisoformat(arg.strip()) if cmd == '/day' else datetime.now(settings.timezone).date()
            rows=await booking.bookings(day=day)
            text=f'Записей на {day:%d.%m.%Y}: {len(rows)}'
            if cmd == '/day': text+='\n'+'\n'.join(f'№{b.id} {local_time(b.starts_at,settings.timezone):%H:%M} · {s.name} · {ma.name} · {c.name} ({c.id})' for b,s,ma,c in rows)
            for i in range(0,len(text),4000): await m.answer(text[i:i+4000])
        elif cmd == '/add_service':
            name,price,duration=[x.strip() for x in arg.split('|')]; price=int(price); duration=int(duration)
            if not name or len(name)>100 or not 0<=price<=10000000 or not 5<=duration<=720: raise ValueError()
            await booking.admin_add_service(name,price,duration); await m.answer('Услуга добавлена.')
        elif cmd == '/add_master':
            name=arg.strip()
            if not name or len(name)>100: raise ValueError()
            await booking.admin_add_master(name); await m.answer('Мастер добавлен. Расписание: пн–сб, 10:00–20:00.')
        elif cmd in ('/disable_service','/disable_master'):
            ok=await booking.disable(Service if cmd=='/disable_service' else Master,int(arg)); await m.answer('Отключено.' if ok else 'Не найдено.')
        elif cmd in ('/schedule','/dayoff'):
            parts=arg.split(); mid=int(parts[0]); day=int(parts[1])-1
            if not 0<=day<=6 or len(parts)!=(4 if cmd=='/schedule' else 2): raise ValueError()
            start,end=(time_to_min(parts[2]),time_to_min(parts[3])) if cmd=='/schedule' else (None,None)
            if start is not None and (start>=end or end-start<5): raise ValueError()
            ok=await booking.schedule(mid,day,start,end); await m.answer('Расписание обновлено.' if ok else 'Мастер не найден.')
        elif cmd == '/cancel_booking':
            ok=await booking.cancel(int(arg)); await m.answer('Запись отменена.' if ok else 'Запись не найдена или уже отменена.')
    except (ValueError, IndexError): await m.answer('Неверные данные. Проверьте формат команды в /admin.')
