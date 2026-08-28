from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import select, func
from app.db import PromoCode, PromoUse
from app.services.settings import get_int
from app.services.wallet import D

async def stars_rate(s):
    return D(await get_int(s, 'stars_price', 195))

async def cashback_percent(s):
    return max(0, min(10, await get_int(s, 'cashback_percent', 2)))

async def _validate_promo(s, user_id, code, total, service, product_id=None):
    code = (code or '').strip().upper()
    if not code:
        return D(0), None, 'NO_PROMO'
    now = datetime.now(timezone.utc)
    promo = await s.scalar(
        select(PromoCode)
        .where(func.upper(PromoCode.code) == code, PromoCode.active.is_(True))
        .with_for_update()
    )
    if not promo:
        return D(0), None, 'NOT_FOUND'
    if promo.starts_at and promo.starts_at > now:
        return D(0), promo, 'NOT_STARTED'
    if promo.ends_at and promo.ends_at <= now:
        return D(0), promo, 'EXPIRED'
    if D(total) < D(promo.min_order):
        return D(0), promo, 'MIN_ORDER'
    if promo.service_type and promo.service_type != service:
        return D(0), promo, 'SERVICE'
    if promo.product_id and promo.product_id != product_id:
        return D(0), promo, 'PRODUCT'
    uses = int(await s.scalar(
        select(func.count()).select_from(PromoUse).where(
            PromoUse.user_id == user_id,
            PromoUse.promo_id == promo.id,
        )
    ) or 0)
    if uses >= promo.per_user_limit:
        return D(0), promo, 'PER_USER_LIMIT'
    if promo.uses >= promo.max_uses:
        return D(0), promo, 'MAX_USES'
    value = D(promo.value)
    if value <= 0:
        return D(0), promo, 'INVALID'
    if promo.discount_type == 'PERCENT':
        discount = D(total) * value / D(100)
    elif promo.discount_type == 'FIXED':
        discount = value
    else:
        return D(0), promo, 'INVALID'
    if promo.max_discount is not None:
        discount = min(discount, D(promo.max_discount))
    return min(D(total), max(D(0), D(discount))), promo, 'OK'

async def promo_discount(s, user_id, code, total, service, product_id=None):
    return await _validate_promo(s, user_id, code, total, service, product_id)

async def promo_bonus(s, user_id, code, amount, service='TOPUP'):
    """Validate a promo for top-up and return a bonus amount, preserving its snapshot."""
    bonus, promo, status = await _validate_promo(s, user_id, code, amount, service)
    return bonus, promo, status
