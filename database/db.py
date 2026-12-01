from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import select
from database.models import Base, Service, Master, Schedule

def make_db(url):
    engine = create_async_engine(url, connect_args={'timeout': 30} if url.startswith('sqlite') else {})
    return engine, async_sessionmaker(engine, expire_on_commit=False)

async def init_db(engine, sessions):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with sessions.begin() as s:
        if await s.scalar(select(Service.id).limit(1)) is None:
            s.add_all([Service(name='Мужская стрижка', price=1500, duration=60), Service(name='Оформление бороды', price=800, duration=30)])
        if await s.scalar(select(Master.id).limit(1)) is None:
            m = Master(name='Алексей'); s.add(m); await s.flush()
            s.add_all([Schedule(master_id=m.id, weekday=d, start_min=600, end_min=1200) for d in range(6)])
