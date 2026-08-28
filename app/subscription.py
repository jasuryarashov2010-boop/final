from app.redis_client import get,setex,delete
from app.db import RequiredChannel,SessionLocal
from sqlalchemy import select

async def channels(s):
    return list((await s.execute(select(RequiredChannel).where(RequiredChannel.active.is_(True)).order_by(RequiredChannel.sort_order,RequiredChannel.id))).scalars())

async def is_subscribed(bot,user_id,force=False):
    key=f'sub:v43:{user_id}'
    if not force and await get(key) == '1':
        return True,[]
    async with SessionLocal() as s:
        rows=await channels(s)
    if not rows:
        await setex(key,120,'1')
        return True,[]
    missing=[]
    for c in rows:
        try:
            member=await bot.get_chat_member(c.channel,user_id)
            if member.status in {'left','kicked'}:
                missing.append(c)
        except Exception:
            missing.append(c)
    if not missing:
        await setex(key,120,'1')
    else:
        await delete(key)
    return not missing,missing

async def invalidate(user_id):
    await delete(f'sub:v43:{user_id}')
