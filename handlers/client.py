from datetime import datetime, timedelta, timezone
from aiogram import Router, F, Bot
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from keyboards.menu import buttons, main_menu
from services.booking import local_time

router=Router()
class BookingFlow(StatesGroup):
    choosing = State()

def valid_query(c): return bool(c.message and c.from_user)
@router.message(CommandStart())
async def start(m: Message, state: FSMContext, settings):
    await state.clear(); await m.answer(f'Здравствуйте! Добро пожаловать в {settings.business}. Выберите действие:', reply_markup=main_menu())
@router.callback_query(F.data == 'menu')
async def menu(c: CallbackQuery, state: FSMContext):
    await state.clear(); await c.message.answer('Главное меню', reply_markup=main_menu()); await c.answer()
@router.callback_query(F.data == 'services')
async def services(c: CallbackQuery, state: FSMContext, booking):
    await state.set_state(BookingFlow.choosing)
    rows=await booking.services()
    await c.message.answer('Выберите услугу:' if rows else 'Нет доступных услуг.', reply_markup=buttons([(f'{x.name} — {x.price} ₽, {x.duration} мин',f'svc:{x.id}') for x in rows]+[('В меню','menu')]))
    await c.answer()
@router.callback_query(BookingFlow.choosing, F.data.startswith('svc:'))
async def masters(c: CallbackQuery, state: FSMContext, booking):
    sid=int(c.data.split(':')[1]); await state.update_data(service=sid)
    rows=await booking.masters(); await c.message.answer('Выберите мастера:',reply_markup=buttons([(m.name,f'master:{m.id}') for m in rows]+[('В меню','menu')])); await c.answer()
@router.callback_query(BookingFlow.choosing, F.data.startswith('master:'))
async def dates(c: CallbackQuery, state: FSMContext, settings):
    await state.update_data(master=int(c.data.split(':')[1])); today=datetime.now(settings.timezone).date()
    await c.message.answer('Выберите дату:',reply_markup=buttons([((today+timedelta(days=i)).strftime('%d.%m.%Y'),f'day:{(today+timedelta(days=i)).isoformat()}') for i in range(14)]+[('В меню','menu')])); await c.answer()
@router.callback_query(BookingFlow.choosing, F.data.startswith('day:'))
async def times(c: CallbackQuery, state: FSMContext, booking, settings):
    data=await state.get_data()
    if 'master' not in data or 'service' not in data: await c.answer('Начните запись заново',show_alert=True); return
    day=datetime.fromisoformat(c.data[4:]).date(); slots=await booking.slots(data['master'],data['service'],day)
    await c.message.answer('Выберите время:' if slots else 'На эту дату свободного времени нет.',reply_markup=buttons([(x.astimezone(settings.timezone).strftime('%H:%M'),f'time:{int(x.timestamp())}') for x in slots]+[('В меню','menu')])); await c.answer()
@router.callback_query(BookingFlow.choosing, F.data.startswith('time:'))
async def confirm(c: CallbackQuery, state: FSMContext, booking, settings):
    data=await state.get_data(); start=datetime.fromtimestamp(int(c.data[5:]),timezone.utc)
    if 'master' not in data or 'service' not in data: await c.answer('Начните запись заново',show_alert=True); return
    services={x.id:x for x in await booking.services()}; masters={x.id:x for x in await booking.masters()}
    svc=services.get(data['service']); master=masters.get(data['master'])
    if not svc or not master: await c.answer('Услуга или мастер недоступны',show_alert=True); return
    await state.update_data(start=int(start.timestamp()))
    await c.message.answer(f'Подтвердите запись: {svc.name}, {svc.price} ₽; мастер {master.name}; {start.astimezone(settings.timezone):%d.%m.%Y %H:%M} ({settings.timezone.key}).', reply_markup=buttons([('Подтвердить','confirm'),('Отмена','menu')])); await c.answer()
@router.callback_query(BookingFlow.choosing, F.data == 'confirm')
async def create(c: CallbackQuery, state: FSMContext, booking, settings, bot: Bot):
    d=await state.get_data()
    if not all(k in d for k in ('master','service','start')): await c.answer('Начните запись заново',show_alert=True); return
    bid=await booking.create(c.from_user.id,c.from_user.full_name,d['master'],d['service'],datetime.fromtimestamp(d['start'],timezone.utc))
    await state.clear()
    if not bid: await c.message.answer('К сожалению, это время уже недоступно. Выберите другое.',reply_markup=main_menu())
    else:
        await c.message.answer(f'Запись №{bid} подтверждена.',reply_markup=main_menu())
        for admin in settings.admin_ids:
            try: await bot.send_message(admin,f'Новая запись №{bid}. Клиент: {c.from_user.full_name}, ID {c.from_user.id}.')
            except Exception: pass
    await c.answer()
@router.callback_query(F.data == 'my')
async def my(c: CallbackQuery, booking, settings):
    rows=await booking.bookings(client_id=c.from_user.id)
    if not rows: await c.message.answer('Предстоящих записей нет.',reply_markup=main_menu())
    for b,svc,m,client in rows:
        await c.message.answer(f'№{b.id} · {svc.name} · {m.name}\n{local_time(b.starts_at,settings.timezone):%d.%m.%Y %H:%M}',reply_markup=buttons([('Отменить запись',f'cancel:{b.id}'),('В меню','menu')]))
    await c.answer()
@router.callback_query(F.data.startswith('cancel:'))
async def cancel(c: CallbackQuery, booking):
    ok=await booking.cancel(int(c.data.split(':')[1]),c.from_user.id)
    await c.message.answer('Запись отменена.' if ok else 'Запись уже отменена или недоступна.',reply_markup=main_menu()); await c.answer()
@router.callback_query(F.data == 'reminders')
async def reminders(c: CallbackQuery):
    await c.message.answer('Разрешить напоминания перед визитом?',reply_markup=buttons([('Да','remind:1'),('Нет','remind:0'),('В меню','menu')])); await c.answer()
@router.callback_query(F.data.startswith('remind:'))
async def reminder_choice(c: CallbackQuery, booking):
    enabled=c.data.endswith('1'); await booking.reminders(c.from_user.id,c.from_user.full_name,enabled)
    await c.message.answer('Напоминания включены.' if enabled else 'Напоминания выключены.',reply_markup=main_menu()); await c.answer()
