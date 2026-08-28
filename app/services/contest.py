from __future__ import annotations
from datetime import datetime,timezone,timedelta
from sqlalchemy import select,desc
from app.db import Contest,ContestParticipant,ContestWinner,ContestInvite
async def active(s):
    now=datetime.now(timezone.utc)
    return await s.scalar(select(Contest).where(Contest.active.is_(True),Contest.starts_at<=now,Contest.ends_at>now).order_by(Contest.id.desc()).limit(1))
async def join(s,contest_id,user_id):
    c=await s.get(Contest,contest_id)
    if not c or not c.active or c.starts_at>datetime.now(timezone.utc) or c.ends_at<=datetime.now(timezone.utc): raise ValueError('CONTEST_NOT_ACTIVE')
    p=await s.scalar(select(ContestParticipant).where(ContestParticipant.contest_id==contest_id,ContestParticipant.user_id==user_id))
    if p: return p,False
    p=ContestParticipant(contest_id=contest_id,user_id=user_id); s.add(p); return p,True
async def register_invite(s,contest_id,referrer_id,referred_id):
    if referrer_id==referred_id: return False
    if not await s.scalar(select(ContestParticipant.id).where(ContestParticipant.contest_id==contest_id,ContestParticipant.user_id==referrer_id)): return False
    if await s.scalar(select(ContestInvite.id).where(ContestInvite.contest_id==contest_id,ContestInvite.referred_id==referred_id)): return False
    s.add(ContestInvite(contest_id=contest_id,referrer_id=referrer_id,referred_id=referred_id))
    p=await s.scalar(select(ContestParticipant).where(ContestParticipant.contest_id==contest_id,ContestParticipant.user_id==referrer_id))
    if p: p.referral_count+=1
    return True
async def leaderboard(s,contest_id,limit=20):
    return list((await s.execute(select(ContestParticipant).where(ContestParticipant.contest_id==contest_id).order_by(desc(ContestParticipant.referral_count),ContestParticipant.joined_at).limit(limit))).scalars())
async def finalize_expired(s,contest_id=None):
    now=datetime.now(timezone.utc)
    q=select(Contest).where(Contest.active.is_(True),Contest.ends_at<=now,Contest.finalized_at.is_(None)).with_for_update()
    if contest_id: q=q.where(Contest.id==contest_id)
    rows=list((await s.execute(q)).scalars())
    out=[]
    for c in rows:
        participants=list((await s.execute(select(ContestParticipant).where(ContestParticipant.contest_id==c.id).order_by(desc(ContestParticipant.referral_count),ContestParticipant.joined_at).limit(c.winners_count))).scalars())
        for rank,p in enumerate(participants,1): s.add(ContestWinner(contest_id=c.id,user_id=p.user_id,rank=rank))
        c.active=False; c.finalized_at=now; out.append((c,participants))
    return out
