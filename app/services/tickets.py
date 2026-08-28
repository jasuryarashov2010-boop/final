from datetime import datetime,timezone
from uuid import uuid4
from sqlalchemy import select,desc
from app.db import Ticket,TicketMessage
async def create(s,user_id,subject,body):
    t=Ticket(code=f'TKT-{uuid4().hex[:8].upper()}',user_id=user_id,subject=subject[:255],status='OPEN',priority='NORMAL',category='GENERAL',last_sender_role='USER'); s.add(t); await s.flush(); s.add(TicketMessage(ticket_id=t.id,sender_id=user_id,sender_role='USER',body=body[:5000])); return t
async def reply(s,ticket_id,sender_id,role,body):
    t=await s.get(Ticket,ticket_id,with_for_update=True)
    if not t: raise ValueError('TICKET_NOT_FOUND')
    t.updated_at=datetime.now(timezone.utc); t.last_sender_role=role; t.status='WAITING' if role=='ADMIN' else 'OPEN'; s.add(TicketMessage(ticket_id=t.id,sender_id=sender_id,sender_role=role,body=body[:5000])); return t
async def close(s,ticket_id):
    t=await s.get(Ticket,ticket_id,with_for_update=True)
    if not t: raise ValueError('TICKET_NOT_FOUND')
    t.status='CLOSED'; t.updated_at=datetime.now(timezone.utc); return t
async def list_open(s,limit=20): return list((await s.execute(select(Ticket).where(Ticket.status!='CLOSED').order_by(desc(Ticket.updated_at)).limit(limit))).scalars())
