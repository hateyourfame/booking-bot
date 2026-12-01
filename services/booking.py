from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update, delete
from database.models import Booking, Client, Master, Schedule, Service

# UTC stored as naive timestamps for identical SQLite/PostgreSQL behaviour.
def utc_naive(dt): return dt.astimezone(timezone.utc).replace(tzinfo=None)
def local_time(dt, zone): return dt.replace(tzinfo=timezone.utc).astimezone(zone)

class BookingService:
    def __init__(self, sessions, zone): self.sessions, self.zone = sessions, zone
    async def services(self):
        async with self.sessions() as s: return list((await s.scalars(select(Service).where(Service.active == True).order_by(Service.id))).all())
    async def masters(self):
        async with self.sessions() as s: return list((await s.scalars(select(Master).where(Master.active == True).order_by(Master.id))).all())
    async def slots(self, master_id, service_id, day):
        async with self.sessions() as s: return await self._slots(s, master_id, service_id, day)
    async def _slots(self, s, master_id, service_id, day):
        master = await s.get(Master, master_id); service = await s.get(Service, service_id)
        if not master or not master.active or not service or not service.active: return []
        schedules = (await s.scalars(select(Schedule).where(Schedule.master_id == master_id, Schedule.weekday == day.weekday()))).all()
        bookings = (await s.scalars(select(Booking).where(Booking.master_id == master_id, Booking.status == 'active'))).all()
        now = datetime.now(timezone.utc); result = []
        for rule in schedules:
            for minute in range(rule.start_min, rule.end_min - service.duration + 1, 30):
                local = datetime(day.year, day.month, day.day, minute // 60, minute % 60, tzinfo=self.zone)
                start = local.astimezone(timezone.utc)
                # Reject nonexistent or ambiguous civil times at DST transitions.
                if start.astimezone(self.zone).replace(tzinfo=None) != local.replace(tzinfo=None) or local.replace(fold=0).utcoffset() != local.replace(fold=1).utcoffset(): continue
                end = start + timedelta(minutes=service.duration)
                if start <= now: continue
                if any(utc_naive(start) < b.ends_at and utc_naive(end) > b.starts_at for b in bookings): continue
                result.append(start)
        return sorted(set(result))
    async def create(self, client_id, name, master_id, service_id, start):
        start = start.astimezone(timezone.utc)
        async with self.sessions.begin() as s:
            # Write lock on master serializes all writers, including overlapping durations.
            changed = await s.execute(update(Master).where(Master.id == master_id, Master.active == True).values(version=Master.version + 1))
            if not changed.rowcount: return None
            slots = await self._slots(s, master_id, service_id, start.astimezone(self.zone).date())
            if start not in slots: return None
            service = await s.get(Service, service_id)
            client = await s.get(Client, client_id)
            if not client: s.add(Client(id=client_id, name=name[:150], reminders=False))
            else: client.name = name[:150]
            b = Booking(client_id=client_id, master_id=master_id, service_id=service_id, starts_at=utc_naive(start), ends_at=utc_naive(start + timedelta(minutes=service.duration)), status='active', reminded=False)
            s.add(b); await s.flush(); return b.id
    async def cancel(self, booking_id, client_id=None):
        async with self.sessions.begin() as s:
            q = update(Booking).where(Booking.id == booking_id, Booking.status == 'active')
            if client_id is not None: q = q.where(Booking.client_id == client_id)
            result = await s.execute(q.values(status='cancelled')); return bool(result.rowcount)
    async def bookings(self, client_id=None, day=None):
        async with self.sessions() as s:
            q = select(Booking, Service, Master, Client).join(Service, Booking.service_id == Service.id).join(Master, Booking.master_id == Master.id).join(Client, Booking.client_id == Client.id).where(Booking.status == 'active')
            if client_id is not None: q = q.where(Booking.client_id == client_id, Booking.starts_at >= utc_naive(datetime.now(timezone.utc)))
            if day:
                start = datetime(day.year, day.month, day.day, tzinfo=self.zone)
                endday = day + timedelta(days=1)
                end = datetime(endday.year, endday.month, endday.day, tzinfo=self.zone)
                q = q.where(Booking.starts_at >= utc_naive(start), Booking.starts_at < utc_naive(end))
            return list((await s.execute(q.order_by(Booking.starts_at))).all())
    async def reminders(self, client_id, name, enabled):
        async with self.sessions.begin() as s:
            c = await s.get(Client, client_id)
            if c: c.reminders = enabled
            else: s.add(Client(id=client_id, name=name[:150], reminders=enabled))
    async def admin_add_service(self, name, price, duration):
        async with self.sessions.begin() as s: s.add(Service(name=name, price=price, duration=duration))
    async def admin_add_master(self, name):
        async with self.sessions.begin() as s:
            m=Master(name=name); s.add(m); await s.flush()
            s.add_all([Schedule(master_id=m.id, weekday=d, start_min=600, end_min=1200) for d in range(6)])
    async def disable(self, model, item_id):
        async with self.sessions.begin() as s:
            item = await s.get(model, item_id)
            if not item or not item.active: return False
            item.active = False; return True
    async def schedule(self, master_id, weekday, start, end):
        async with self.sessions.begin() as s:
            result = await s.execute(update(Master).where(Master.id == master_id, Master.active == True).values(version=Master.version+1))
            if not result.rowcount: return False
            await s.execute(delete(Schedule).where(Schedule.master_id == master_id, Schedule.weekday == weekday))
            if start is not None: s.add(Schedule(master_id=master_id, weekday=weekday, start_min=start, end_min=end))
            return True
