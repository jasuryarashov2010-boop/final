from __future__ import annotations
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from app.config import settings
from .base import Base
from . import models  # noqa

engine=create_async_engine(settings.normalized_database_url,pool_pre_ping=True,pool_size=settings.database_pool_size,max_overflow=settings.database_max_overflow,pool_recycle=1200,connect_args={'command_timeout':15,'server_settings':{'application_name':'star-market-v43'}})
SessionLocal=async_sessionmaker(engine,class_=AsyncSession,expire_on_commit=False)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        checks={'users.balance':'numeric','users.blocked':'boolean','contests.active':'boolean','product_settings.enabled':'boolean'}
        for key,expected in checks.items():
            table,column=key.split('.')
            result=await conn.execute(text('SELECT data_type FROM information_schema.columns WHERE table_name=:t AND column_name=:c'),{'t':table,'c':column})
            actual=result.scalar_one_or_none()
            if actual!=expected: raise RuntimeError(f'Schema mismatch {key}: {actual!r}; expected {expected!r}. Use a fresh PostgreSQL database.')

async def close_db(): await engine.dispose()
