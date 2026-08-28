from __future__ import annotations
from sqlalchemy import select
from app.db import SystemSetting, ProductSetting
from app.config import settings
from app.redis_client import get as redis_get, setex as redis_setex, delete as redis_delete

DEFAULTS={
    'maintenance':'0', 'stars_price':str(settings.stars_price), 'min_stars':str(settings.min_stars),
    'max_stars':str(settings.max_stars), 'min_topup':str(settings.min_topup), 'max_topup':str(settings.max_topup),
    'referral_bonus':str(settings.referral_bonus), 'cashback_percent':str(settings.cashback_percent),
    'payment_card_number':settings.payment_card_number, 'payment_card_owner':settings.payment_card_owner,
    'payment_note':settings.payment_note, 'payment_chat_id':str(settings.payment_chat_id or ''),
}
SERVICES=('STARS','GIFTS','TOPUP','CONTEST','PROMO','CASHBACK','SUPPORT','BROADCAST')
CACHEABLE={'maintenance','stars_price','min_stars','max_stars','min_topup','max_topup','referral_bonus','cashback_percent','payment_chat_id'}
CACHE_TTL=8

async def bootstrap(s):
    existing={x.key for x in (await s.execute(select(SystemSetting))).scalars()}
    for k,v in DEFAULTS.items():
        if k not in existing: s.add(SystemSetting(key=k,value=v))
    ex={x.service for x in (await s.execute(select(ProductSetting))).scalars()}
    for svc in SERVICES:
        if svc not in ex: s.add(ProductSetting(service=svc,enabled=True))
    await s.commit()

async def get(s,key,default=None):
    row=await s.get(SystemSetting,key)
    return row.value if row else default

async def get_cached(s,key,default=None,ttl=CACHE_TTL):
    if key in CACHEABLE:
        cached=await redis_get(f'setting:v43:{key}')
        if cached is not None: return cached
    value=await get(s,key,default)
    if key in CACHEABLE and value is not None: await redis_setex(f'setting:v43:{key}',ttl,str(value))
    return value

async def get_int(s,key,default=0):
    try: return int(await get_cached(s,key,str(default)))
    except (TypeError,ValueError): return default

async def get_bool(s,key,default=False):
    raw=(await get_cached(s,key,'1' if default else '0'))
    return str(raw).strip().lower() in {'1','true','yes','on'}

async def invalidate(key):
    if key in CACHEABLE: await redis_delete(f'setting:v43:{key}')

async def set_value(s,key,value):
    row=await s.get(SystemSetting,key)
    if row: row.value=str(value)
    else: s.add(SystemSetting(key=key,value=str(value)))
    await s.commit()
    await invalidate(key)
    return str(value)

async def service_enabled(s,service):
    cached=await redis_get(f'service:v43:{service}')
    if cached is not None: return cached == '1'
    row=await s.scalar(select(ProductSetting).where(ProductSetting.service==service))
    enabled=True if row is None else bool(row.enabled)
    await redis_setex(f'service:v43:{service}',8,'1' if enabled else '0')
    return enabled

async def set_service(s,service,enabled):
    row=await s.scalar(select(ProductSetting).where(ProductSetting.service==service))
    if row is None:
        row=ProductSetting(service=service,enabled=enabled); s.add(row)
    else: row.enabled=enabled
    await s.commit()
    await redis_delete(f'service:v43:{service}')
    return enabled

async def toggle_service(s,service):
    return await set_service(s,service,not await service_enabled(s,service))
