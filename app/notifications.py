from sqlalchemy import select
from app.db import NotificationLog
async def send_once(bot,user_id,text,event_key):
    if not user_id:return False
    from app.db import SessionLocal
    async with SessionLocal() as s:
        exists=await s.scalar(select(NotificationLog.id).where(NotificationLog.event_key==event_key))
        if exists:return False
        s.add(NotificationLog(user_id=user_id,event_key=event_key)); await s.commit()
    try: await bot.send_message(user_id,text); return True
    except Exception: return False
