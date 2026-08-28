from __future__ import annotations
from aiogram import Bot
from sqlalchemy import select
from app.db import SessionLocal, BroadcastJob, User
from app.utils.text import clip

BATCH_SIZE = 15

async def run_batch(bot: Bot, job_id: int, batch_size: int = BATCH_SIZE) -> BroadcastJob:
    async with SessionLocal() as s:
        job = await s.get(BroadcastJob, job_id, with_for_update=True)
        if not job:
            raise ValueError('BROADCAST_NOT_FOUND')
        if job.status == 'DONE':
            return job
        q = select(User).where(User.blocked.is_(False))
        if job.cursor_user_id is not None:
            q = q.where(User.id > job.cursor_user_id)
        users = list((await s.execute(q.order_by(User.id).limit(max(1, min(50, batch_size))))).scalars())
        if not users:
            job.status = 'DONE'
            await s.commit()
            return job
        last_id = users[-1].id
        # Commit cursor before network calls so a process crash does not replay an entire batch.
        # The per-user NotificationLog/idempotency layer is the stronger duplicate barrier for notifications.
        job.status = 'RUNNING'
        job.cursor_user_id = last_id
        await s.commit()

    sent = failed = 0
    for u in users:
        try:
            if job.source_chat_id and job.source_message_id:
                await bot.copy_message(chat_id=u.id, from_chat_id=job.source_chat_id, message_id=job.source_message_id)
            else:
                await bot.send_message(u.id, clip(job.body, 4096))
            sent += 1
        except Exception:
            failed += 1

    async with SessionLocal() as s:
        fresh = await s.get(BroadcastJob, job_id, with_for_update=True)
        if not fresh:
            raise ValueError('BROADCAST_NOT_FOUND')
        fresh.sent_count += sent
        fresh.failed_count += failed
        fresh.status = 'DONE' if len(users) < max(1, min(50, batch_size)) else 'PAUSED'
        await s.commit()
        return fresh
