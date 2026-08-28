from datetime import datetime,timezone
from sqlalchemy import select,desc
from app.db import Order,OrderEvent
ALLOWED={'PENDING':{'PROCESSING','CANCELLED'},'PROCESSING':{'COMPLETED','FAILED','CANCELLED'},'FAILED':{'REFUNDED'},'COMPLETED':{'REFUNDED'},'CANCELLED':set(),'REFUNDED':set()}
async def list_orders(s,user_id,limit=20): return list((await s.execute(select(Order).where(Order.user_id==user_id).order_by(desc(Order.id)).limit(limit))).scalars())
async def transition(s,order_id,new_status,actor_id=None,note=''):
    o=await s.get(Order,order_id,with_for_update=True)
    if not o: raise ValueError('ORDER_NOT_FOUND')
    if new_status not in ALLOWED.get(o.status,set()): raise ValueError('INVALID_TRANSITION')
    old=o.status; o.status=new_status
    if new_status=='COMPLETED': o.completed_at=datetime.now(timezone.utc)
    s.add(OrderEvent(order_id=o.id,actor_id=actor_id,event_type='STATUS_CHANGE',status_from=old,status_to=new_status,note=note)); return o
async def claim(s,order_id,admin_id):
    o=await s.get(Order,order_id,with_for_update=True)
    if not o: raise ValueError('ORDER_NOT_FOUND')
    if o.status not in {'PENDING','PROCESSING'}: raise ValueError('ORDER_NOT_CLAIMABLE')
    if o.assigned_admin_id and o.assigned_admin_id!=admin_id: raise ValueError('ORDER_CLAIMED')
    o.assigned_admin_id=admin_id
    if o.status=='PENDING': await transition(s,order_id,'PROCESSING',admin_id,'Claimed')
    return o
