from __future__ import annotations
from datetime import datetime,timezone,timedelta
from uuid import uuid4
from sqlalchemy import select,func
from app.db import Quote,Order,User,Gift,PromoCode,PromoUse,OrderEvent
from app.services.settings import service_enabled,get_int
from app.services.pricing import stars_rate,promo_discount,cashback_percent
from app.services.wallet import D,change_balance
from app.utils.text import valid_username,normalize_username
async def validate_target(t):
    t=normalize_username(t)
    if not valid_username(t): raise ValueError('INVALID_USERNAME')
    return t
async def _quote(s,user_id,service,qty,unit,subtotal,target=None,product_id=None,product_name=None,delivery=None,comment=None,promo=None,stars_rate_snapshot=None):
    discount,promo_obj,status=await promo_discount(s,user_id,promo,subtotal,service,product_id)
    if promo and status!='OK': raise ValueError('PROMO_'+status)
    total=D(subtotal-discount); cb=D(total)*D(await cashback_percent(s))/D(100); now=datetime.now(timezone.utc)
    q=Quote(id=uuid4().hex,user_id=user_id,service=service,product_id=product_id,product_name_snapshot=product_name,quantity=qty,unit_price=D(unit),subtotal=D(subtotal),discount=D(discount),cashback_estimate=cb,total=total,promo_code=promo_obj.code if promo_obj else None,target=target,delivery_mode=delivery,comment=comment,stars_rate_snapshot=D(stars_rate_snapshot if stars_rate_snapshot is not None else unit),created_at=now,expires_at=now+timedelta(minutes=5)); s.add(q); await s.flush(); return q
async def make_stars_quote(s,user_id,qty,target,promo=None):
    if not await service_enabled(s,'STARS'): raise ValueError('SERVICE_DISABLED')
    mn,mx=await get_int(s,'min_stars',50),await get_int(s,'max_stars',10000)
    if qty<mn or qty>mx: raise ValueError('INVALID_QUANTITY')
    target=await validate_target(target); rate=await stars_rate(s); return await _quote(s,user_id,'STARS',qty,rate,D(qty)*rate,target=target,promo=promo,stars_rate_snapshot=rate)
async def make_gift_quote(s,user_id,gift_id,target,delivery,comment,promo=None):
    if not await service_enabled(s,'GIFTS'): raise ValueError('SERVICE_DISABLED')
    gift=await s.get(Gift,gift_id)
    if not gift or not gift.active: raise ValueError('GIFT_NOT_FOUND')
    target=await validate_target(target); rate=await stars_rate(s); return await _quote(s,user_id,'GIFTS',1,rate,D(gift.stars_value)*rate,target=target,product_id=gift.id,product_name=gift.name,delivery=delivery,comment=comment,promo=promo,stars_rate_snapshot=rate)
async def create_order_from_quote(s,user_id,quote_id):
    q=await s.get(Quote,quote_id,with_for_update=True)
    if not q or q.user_id!=user_id or q.used_at or q.expires_at<=datetime.now(timezone.utc): raise ValueError('QUOTE_INVALID')
    user=await s.get(User,user_id,with_for_update=True)
    if not user: raise ValueError('USER_NOT_FOUND')
    if D(user.balance)<D(q.total): raise ValueError('INSUFFICIENT_BALANCE')
    idem=f'order:{q.id}'; existing=await s.scalar(select(Order).where(Order.idempotency_key==idem))
    if existing: return existing
    order=Order(code=f'ORD-{datetime.now(timezone.utc):%Y%m%d}-{uuid4().hex[:8].upper()}',user_id=user_id,service=q.service,product_id=q.product_id,product_name_snapshot=q.product_name_snapshot,quantity=q.quantity,target=q.target or '',delivery_mode=q.delivery_mode,comment=q.comment,unit_price=q.unit_price,subtotal=q.subtotal,discount=q.discount,total=q.total,promo_code=q.promo_code,stars_rate_snapshot=q.stars_rate_snapshot,status='PENDING',idempotency_key=idem)
    s.add(order); await s.flush(); await change_balance(s,user_id,-q.total,'ORDER',order.code,'Stars/Gift purchase',f'order-debit:{order.id}')
    if q.promo_code:
        promo=await s.scalar(select(PromoCode).where(PromoCode.code==q.promo_code).with_for_update())
        if not promo or not promo.active: raise ValueError('PROMO_EXPIRED')
        now=datetime.now(timezone.utc)
        if promo.starts_at and now<promo.starts_at: raise ValueError('PROMO_NOT_STARTED')
        if promo.ends_at and now>=promo.ends_at: raise ValueError('PROMO_EXPIRED')
        if promo.uses>=promo.max_uses: raise ValueError('PROMO_MAX_USES')
        used=int(await s.scalar(select(func.count()).select_from(PromoUse).where(PromoUse.promo_id==promo.id,PromoUse.user_id==user_id)) or 0)
        if used>=promo.per_user_limit: raise ValueError('PROMO_PER_USER_LIMIT')
        promo.uses+=1; s.add(PromoUse(promo_id=promo.id,user_id=user_id,order_id=order.id,use_type='ORDER'))
    q.used_at=datetime.now(timezone.utc); s.add(OrderEvent(order_id=order.id,event_type='CREATED',status_from=None,status_to='PENDING')); return order
