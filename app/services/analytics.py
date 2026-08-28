from datetime import datetime,timezone,timedelta
from sqlalchemy import select,func
from app.db import User,Order,Payment,BalanceLedger
async def summary(s,days=1):
    since=datetime.now(timezone.utc)-timedelta(days=days)
    orders=int(await s.scalar(select(func.count()).select_from(Order).where(Order.created_at>=since)) or 0)
    revenue=await s.scalar(select(func.coalesce(func.sum(Order.total),0)).where(Order.status=='COMPLETED',Order.completed_at>=since))
    refunds=await s.scalar(select(func.coalesce(func.sum(Order.total),0)).where(Order.status=='REFUNDED',Order.created_at>=since))
    topups=await s.scalar(select(func.coalesce(func.sum(Payment.amount),0)).where(Payment.status=='APPROVED',Payment.created_at>=since))
    users=int(await s.scalar(select(func.count()).select_from(User).where(User.created_at>=since)) or 0)
    return {'orders':orders,'revenue':revenue or 0,'refunds':refunds or 0,'topups':topups or 0,'users':users,'net':(revenue or 0)-(refunds or 0)}
