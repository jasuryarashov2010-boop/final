from __future__ import annotations
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI,Request,HTTPException
from aiogram import Bot,Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import Update
from sqlalchemy import select
from app.config import settings
from app.db import SessionLocal,init_db,close_db,StarPackage,Gift,ProductSetting,SystemSetting
from app.handlers.common import router as common_router
from app.handlers.user import router as user_router
from app.handlers.admin import router as admin_router
from app.middlewares import RateLimitMiddleware
from app.redis_client import ping as redis_ping,close as redis_close
from app.services.settings import bootstrap

logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(name)s %(message)s')
log=logging.getLogger('star-market-v43')
bot=Bot(settings.bot_token,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage=RedisStorage.from_url(settings.redis_url,state_ttl=1800,data_ttl=1800)
dp=Dispatcher(storage=storage)
dp.update.outer_middleware(RateLimitMiddleware())


async def _aiogram_error_handler(event, exception):
    log.exception('[AIROGRAM_ERROR] %s', exception)
    try:
        cq = getattr(event, 'callback_query', None)
        if cq:
            await cq.answer('❌ Xatolik yuz berdi. Qaytadan urinib ko‘ring.', show_alert=True)
        else:
            msg = getattr(event, 'message', None)
            if msg:
                await msg.answer('<blockquote><b>⚠️ Texnik xatolik</b></blockquote>Amalni qaytadan urinib ko‘ring.')
    except Exception:
        pass


dp.errors.register(_aiogram_error_handler)
for r in (common_router,user_router,admin_router): dp.include_router(r)

async def seed():
    async with SessionLocal() as s:
        await bootstrap(s)
        if await s.scalar(select(StarPackage.id).limit(1)) is None:
            for i,q in enumerate((50,75,100,150,200,250,300,400,500,1000),1):
                s.add(StarPackage(quantity=q,sort_order=i,popular=q in {100,500},featured=q in {500,1000}))
        if await s.scalar(select(Gift.id).limit(1)) is None:
            demo=[('Mini Heart','💝',15,'GENERAL',True,False),('Teddy','🧸',15,'GENERAL',True,False),('Gift Box','🎁',25,'GENERAL',False,True),('Rose','🌹',25,'ROMANTIC',True,False),('Cake','🎂',50,'CELEBRATION',False,True),('Rocket','🚀',50,'FUN',False,True),('Diamond','💎',100,'PREMIUM',True,False),('Ring','💍',100,'ROMANTIC',False,False)]
            for i,(name,emoji,sv,cat,pop,new) in enumerate(demo,1):
                s.add(Gift(name=name,emoji=emoji,stars_value=sv,category=cat,popular=pop,is_new=new,sort_order=i))
        await s.commit()

@asynccontextmanager
async def lifespan(app:FastAPI):
    await init_db(); await seed()
    try:
        me=await bot.get_me(); log.info('bot=%s',me.username)
        if settings.webhook_base_url:
            url=settings.webhook_base_url.rstrip('/')+'/telegram/webhook'
            await bot.set_webhook(url,secret_token=settings.webhook_secret or None,drop_pending_updates=False)
            log.info('webhook=%s',url)
        else:
            log.warning('WEBHOOK_BASE_URL empty; Telegram webhook is not configured.')
    except Exception:
        log.exception('startup bot setup failed')
    yield
    await storage.close(); await bot.session.close(); await close_db(); await redis_close()

app=FastAPI(title='Star Market V43',lifespan=lifespan)
@app.get('/')
async def root(): return {'status':'ok','service':'star-market-v43'}
@app.get('/health')
async def health(): return {'status':'ok'}
@app.get('/ready')
async def ready():
    db=False
    try:
        async with SessionLocal() as s: await s.execute(select(SystemSetting.key).limit(1)); db=True
    except Exception: pass
    rd=await redis_ping()
    if not db or not rd: raise HTTPException(503,detail={'database':db,'redis':rd})
    return {'status':'ready','database':True,'redis':True}
@app.post('/telegram/webhook')
async def telegram_webhook(request:Request):
    if settings.webhook_secret:
        secret=request.headers.get('X-Telegram-Bot-Api-Secret-Token','')
        if secret!=settings.webhook_secret: raise HTTPException(403,detail='forbidden')
    try:
        update=Update.model_validate(await request.json())
        await dp.feed_update(bot,update)
        return {'ok':True}
    except Exception as e:
        log.exception('[WEBHOOK_ERROR] %s',e)
        return {'ok':False}
