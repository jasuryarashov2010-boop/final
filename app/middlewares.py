from __future__ import annotations
from collections import defaultdict
from time import monotonic
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery
from app.config import settings
from app.redis_client import redis
class RateLimitMiddleware(BaseMiddleware):
    def __init__(self): self.local=defaultdict(list)
    async def __call__(self,handler,event,data):
        uid=getattr(getattr(event,'from_user',None),'id',None)
        if not uid: return await handler(event,data)
        key=f'rate:v43:{uid}'
        try:
            n=await redis.incr(key); await redis.expire(key,60)
            if n>settings.rate_limit_per_minute:
                if isinstance(event,(Message,CallbackQuery)): await event.answer('⏳ Juda ko‘p so‘rov. Bir oz kuting.',show_alert=isinstance(event,CallbackQuery))
                return None
        except Exception: pass
        return await handler(event,data)
