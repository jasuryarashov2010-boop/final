from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from sqlalchemy import select, desc, func
from app.db import Payment, PaymentEvent, User, PromoCode, PromoUse
from app.services.wallet import change_balance, D


def receipt_digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def risk_score(amount, expected=None, duplicate=False, trusted=False, ocr_conf=None, ocr_amount=None):
    score = 0
    amount_d = D(amount)
    if duplicate:
        score += 75
    if expected is not None and abs(amount_d - D(expected)) > D('0.01'):
        score += 35
    if ocr_amount is not None and abs(amount_d - D(ocr_amount)) > D('0.01'):
        score += 35
    if ocr_conf is not None and D(ocr_conf) < D('0.50'):
        score += 15
    if trusted:
        score = max(0, score - 20)
    score = min(100, score)
    return score, ('HIGH' if score >= 60 else 'MEDIUM' if score >= 25 else 'LOW')


async def create_payment(
    s,
    user_id,
    amount,
    receipt_file_id,
    source_message_id,
    receipt_hash=None,
    ocr_text=None,
    ocr_amount=None,
    ocr_confidence=None,
    promo_code=None,
    promo_bonus=0,
):
    amount = D(amount)
    idem = f'payment:{user_id}:{source_message_id}'
    existing = await s.scalar(select(Payment).where(Payment.idempotency_key == idem))
    if existing:
        return existing
    duplicate = bool(
        receipt_hash and await s.scalar(
            select(func.count()).select_from(Payment).where(
                Payment.receipt_hash == receipt_hash,
                Payment.status.in_(['PENDING', 'APPROVED']),
            )
        )
    )
    user = await s.get(User, user_id)
    score, level = risk_score(
        amount,
        duplicate=duplicate,
        trusted=bool(user and user.trusted),
        ocr_conf=ocr_confidence,
        ocr_amount=ocr_amount,
    )
    p = Payment(
        code=f'PAY-{datetime.now(timezone.utc):%Y%m%d}-{sha256(idem.encode()).hexdigest()[:10].upper()}',
        user_id=user_id,
        amount=amount,
        receipt_file_id=receipt_file_id,
        receipt_hash=receipt_hash,
        ocr_text=ocr_text,
        ocr_amount=D(ocr_amount) if ocr_amount is not None else None,
        ocr_confidence=D(ocr_confidence) if ocr_confidence is not None else None,
        risk_score=score,
        risk_level=level,
        source_message_id=source_message_id,
        idempotency_key=idem,
        promo_code=(promo_code or '').strip().upper() or None,
        promo_bonus=D(promo_bonus),
    )
    s.add(p)
    await s.flush()
    s.add(PaymentEvent(payment_id=p.id, event_type='CREATED', status_from=None, status_to='PENDING'))
    return p


async def review_payment(s, payment_id, admin_id, approve, note=''):
    p = await s.get(Payment, payment_id, with_for_update=True)
    if not p:
        raise ValueError('PAYMENT_NOT_FOUND')
    if p.status != 'PENDING':
        raise ValueError('PAYMENT_ALREADY_REVIEWED')
    old = p.status
    if approve:
        bonus = D(0)
        if p.promo_code and p.promo_bonus > 0:
            promo = await s.scalar(select(PromoCode).where(PromoCode.code == p.promo_code).with_for_update())
            if promo and promo.active and promo.uses < promo.max_uses:
                used = int(await s.scalar(select(func.count()).select_from(PromoUse).where(PromoUse.user_id == p.user_id, PromoUse.promo_id == promo.id)) or 0)
                if used < promo.per_user_limit:
                    bonus = D(p.promo_bonus)
                    promo.uses += 1
                    s.add(PromoUse(promo_id=promo.id, user_id=p.user_id, payment_id=p.id, use_type='TOPUP'))
        total_credit = D(p.amount) + bonus
        await change_balance(s, p.user_id, total_credit, 'TOPUP', p.code, 'Approved payment', f'topup:{p.id}')
        p.promo_bonus = bonus
        p.status = 'APPROVED'
    else:
        p.status = 'REJECTED'
        p.promo_bonus = D(0)
    p.reviewed_at = datetime.now(timezone.utc)
    p.reviewed_by = admin_id
    s.add(PaymentEvent(
        payment_id=p.id,
        actor_id=admin_id,
        event_type='REVIEW',
        status_from=old,
        status_to=p.status,
        note=note,
    ))
    return p


async def pending_payments(s, limit=20):
    return list((await s.execute(
        select(Payment).where(Payment.status == 'PENDING').order_by(desc(Payment.id)).limit(limit)
    )).scalars())
