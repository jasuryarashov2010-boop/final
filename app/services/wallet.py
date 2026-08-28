from decimal import Decimal,ROUND_HALF_UP
from sqlalchemy import select
from app.db import User,BalanceLedger,CashbackLedger
Q=Decimal('0.01')
def D(v): return Decimal(str(v)).quantize(Q,rounding=ROUND_HALF_UP)
async def change_balance(s,user_id,delta,entry_type,reference,reason,idempotency_key):
    if await s.scalar(select(BalanceLedger.id).where(BalanceLedger.idempotency_key==idempotency_key)): return await s.get(User,user_id)
    user=await s.get(User,user_id,with_for_update=True)
    if not user: raise ValueError('USER_NOT_FOUND')
    delta=D(delta); before=D(user.balance); after=before+delta
    if after<0: raise ValueError('INSUFFICIENT_BALANCE')
    user.balance=after; s.add(BalanceLedger(user_id=user_id,entry_type=entry_type,amount=delta,balance_before=before,balance_after=after,reference=reference,reason=reason,idempotency_key=idempotency_key)); return user
async def change_cashback(s,user_id,delta,entry_type,reference,idempotency_key):
    if await s.scalar(select(CashbackLedger.id).where(CashbackLedger.idempotency_key==idempotency_key)): return await s.get(User,user_id)
    user=await s.get(User,user_id,with_for_update=True)
    if not user: raise ValueError('USER_NOT_FOUND')
    delta=D(delta); before=D(user.cashback); after=before+delta
    if after<0: raise ValueError('INSUFFICIENT_CASHBACK')
    user.cashback=after; s.add(CashbackLedger(user_id=user_id,entry_type=entry_type,amount=delta,balance_before=before,balance_after=after,reference=reference,idempotency_key=idempotency_key)); return user
