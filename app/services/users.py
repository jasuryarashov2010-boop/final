from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import select,func
from app.db import User,Referral,Order
from app.config import settings
async def get_or_create(s,tg_user,referrer_id=None):
    user=await s.get(User,tg_user.id,with_for_update=True); now=datetime.now(timezone.utc); created=False
    if not user:
        user=User(id=tg_user.id,username=tg_user.username,first_name=tg_user.first_name,last_name=tg_user.last_name); s.add(user); await s.flush(); created=True
        if settings.welcome_bonus: user.balance=Decimal(str(settings.welcome_bonus))
        if referrer_id and referrer_id!=tg_user.id: s.add(Referral(referrer_id=referrer_id,referred_id=tg_user.id,source='start'))
    else:
        user.username=tg_user.username; user.first_name=tg_user.first_name; user.last_name=tg_user.last_name
        if (now-user.last_active_at).total_seconds()>60: user.last_active_at=now
    await s.commit(); return user,created
async def order_count(s,uid): return int(await s.scalar(select(func.count()).select_from(Order).where(Order.user_id==uid)) or 0)
async def referral_count(s,uid): return int(await s.scalar(select(func.count()).select_from(Referral).where(Referral.referrer_id==uid)) or 0)
