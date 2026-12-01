import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from sqlalchemy import select
from database.db import make_db, init_db
from database.models import Booking
from services.booking import BookingService

class BookingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.url = 'sqlite+aiosqlite:///' + str(Path(self.tmp.name) / 'test.db')
        self.engine, self.sessions = make_db(self.url)
        await init_db(self.engine, self.sessions)
        self.service = BookingService(self.sessions, ZoneInfo('Europe/Moscow'))
        self.day = datetime.now(ZoneInfo('Europe/Moscow')).date() + timedelta(days=1)
        while self.day.weekday() == 6: self.day += timedelta(days=1)
    async def asyncTearDown(self):
        await self.engine.dispose(); self.tmp.cleanup()
    async def test_parallel_booking_and_overlap(self):
        slot = (await self.service.slots(1,1,self.day))[0]
        results = await asyncio.gather(self.service.create(1,'A',1,1,slot), self.service.create(2,'B',1,1,slot))
        self.assertEqual(sum(x is not None for x in results),1)
        slots = await self.service.slots(1,2,self.day)
        self.assertNotIn(slot,slots)
        self.assertNotIn(slot+timedelta(minutes=30),slots)
        self.assertIn(slot+timedelta(minutes=60),slots)
    async def test_persistence_cancel_and_reminders(self):
        slot=(await self.service.slots(1,1,self.day))[0]
        await self.service.reminders(12,'User',True)
        bid=await self.service.create(12,'User',1,1,slot)
        self.assertIsNotNone(bid)
        engine,sessions=make_db(self.url)
        try:
            other=BookingService(sessions,ZoneInfo('Europe/Moscow'))
            self.assertEqual(len(await other.bookings(client_id=12)),1)
            self.assertFalse(await other.cancel(bid,13))
            self.assertTrue(await other.cancel(bid,12))
            self.assertIn(slot,await other.slots(1,1,self.day))
        finally: await engine.dispose()
    async def test_schedule_change(self):
        self.assertTrue(await self.service.schedule(1,self.day.weekday(),None,None))
        self.assertEqual(await self.service.slots(1,1,self.day),[])

if __name__ == '__main__': unittest.main()
