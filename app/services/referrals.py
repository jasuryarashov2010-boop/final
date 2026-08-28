from sqlalchemy import select,func
from datetime import datetime,timezone
from app.db import Referral
from app.services.wallet import change_balance
async def stats(s,user_id):
    count=int(await s.scalar(select(func.count()).select_from(Referral).where(Referral.referrer_id==user_id)) or 0); total=await s.scalar(select(func.coalesce(func.sum(Referral.reward_amount),0)).where(Referral.referrer_id==user_id)); return count,total
async def reward_first_purchase(s,referred_user_id):
    ref=await s.scalar(select(Referral).where(Referral.referred_id==referred_user_id).with_for_update())
    if not ref or ref.rewarded_at: return None
    from app.config import settings
    ref.rewarded_at=datetime.now(timezone.utc); ref.reward_amount=settings.referral_bonus
    await change_balance(s,ref.referrer_id,settings.referral_bonus,'REFERRAL_BONUS',f'REF:{referred_user_id}','First purchase referral bonus',f'refbonus:{ref.id}')
    return ref
