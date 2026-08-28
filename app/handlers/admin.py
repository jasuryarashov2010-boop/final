from __future__ import annotations
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from html import escape

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy import select, desc, func, delete

from app.config import settings
from app.db import (
    SessionLocal, User, Order, OrderEvent, Payment, StarPackage, Gift,
    PromoCode, Contest, ContestParticipant, ContestInvite, ContestWinner,
    RequiredChannel, Ticket, AuditLog, BroadcastJob, AdminRole, SystemSetting,
    CashbackLedger, Referral,
)
from app.keyboards import admin_home, admin_menu
from app.states import (
    AdminBroadcastFlow, AdminSearchFlow, AdminAdjustFlow, AdminCardFlow,
    AdminSettingFlow, AdminStarsFlow, AdminGiftFlow, AdminContestFlow,
    AdminChannelFlow, AdminTicketFlow, AdminOrderNoteFlow, AdminUserActionFlow,
)
from app.services.settings import get, get_int, get_bool, set_value, service_enabled, toggle_service
from app.services.wallet import change_balance, change_cashback, D
from app.services.orders import transition, claim
from app.services.payments import review_payment
from app.services.analytics import summary
from app.services.audit import write
from app.services.contest import finalize_expired
from app.services.tickets import list_open, reply as ticket_reply, close as ticket_close
from app.services.broadcast import run_batch as run_broadcast_batch
from app.utils.text import money, plain, parse_positive_int, clip, human_duration, local_dt
from app.receipts import make_receipt

router = Router(name='admin')


def is_admin(uid: int) -> bool:
    return uid in settings.admin_id_set


async def deny(c: CallbackQuery):
    await c.answer('⛔ Admin huquqi kerak.', show_alert=True)


async def send_payment_group(bot: Bot, order: Order):
    async with SessionLocal() as s:
        raw = await get(s, 'payment_chat_id', '')
    try: chat_id = int(raw) if raw else None
    except ValueError: chat_id = None
    if not chat_id: return
    text = (
        '<blockquote><b>🎉 BUYURTMA BAJARILDI</b></blockquote>'
        f'🧾 <code>{order.code}</code>\n'
        f'🛒 Xizmat: <b>{order.service}</b>\n'
        f'👤 Xaridor ID: <code>{order.user_id}</code>\n'
        f'🎯 Qabul qiluvchi: <b>{order.target}</b>\n'
        f'🔢 Miqdor: <b>{order.quantity}</b>\n'
        f'💰 Summa: <b>{money(order.total)}</b>\n\n'
        '✅ Muvaffaqiyatli bajarildi.'
    )
    try: await bot.send_message(chat_id, text)
    except Exception: pass


@router.message(F.text == '🛠 Admin panel')
async def panel(m: Message):
    if not is_admin(m.from_user.id):
        return
    await m.answer(
        '<blockquote><b>🛠 STAR MARKET CONTROL CENTER</b></blockquote>'
        'Boshqaruv bo‘limini tanlang.',
        reply_markup=admin_home(),
    )


@router.callback_query(F.data == 'a:panel')
async def panel_cb(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await c.answer()
    await c.message.answer(
        '<blockquote><b>🛠 STAR MARKET CONTROL CENTER</b></blockquote>'
        'Boshqaruv bo‘limini tanlang.',
        reply_markup=admin_home(),
    )


@router.callback_query(F.data.startswith('adm:menu:'))
async def section_menu(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    section = c.data.rsplit(':', 1)[1]
    if section not in {'commerce','users','marketing','system'}:
        return await c.answer('❌ Bo‘lim topilmadi.', show_alert=True)
    await c.answer()
    await c.message.answer(
        f'<blockquote><b>🛠 {section.upper()}</b></blockquote>',
        reply_markup=admin_menu(section),
    )


# ============================ COMMERCE: 15 ============================
@router.callback_query(F.data == 'a:dash')
async def dash(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        users = int(await s.scalar(select(func.count()).select_from(User)) or 0)
        orders = int(await s.scalar(select(func.count()).select_from(Order)) or 0)
        pending = int(await s.scalar(select(func.count()).select_from(Order).where(Order.status.in_(['PENDING', 'PROCESSING']))) or 0)
        payments = int(await s.scalar(select(func.count()).select_from(Payment).where(Payment.status == 'PENDING')) or 0)
        revenue = await s.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(Order.status == 'COMPLETED')) or 0
    await c.answer()
    await c.message.answer(
        f'<blockquote><b>📊 Dashboard</b></blockquote>👥 Users: <b>{users}</b>\n'
        f'📦 Orders: <b>{orders}</b>\n⏳ Pending: <b>{pending}</b>\n'
        f'💳 Pending payments: <b>{payments}</b>\n💰 Revenue: <b>{money(revenue)}</b>'
    )


@router.callback_query(F.data == 'a:orders')
async def orders(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(Order).order_by(desc(Order.id)).limit(20))).scalars())
    kb = [[InlineKeyboardButton(text=f'{o.status} · {o.code} · {plain(o.total)}', callback_data=f'a:od:{o.id}')] for o in rows]
    kb.append([InlineKeyboardButton(text='↩️ Admin', callback_data='adm:menu:commerce')])
    await c.answer()
    await c.message.answer('<blockquote><b>📦 Buyurtmalar</b></blockquote>Buyurtmani tanlang:', reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith('a:od:'))
async def order_detail(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    oid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        o = await s.get(Order, oid)
    if not o:
        return await c.answer('Topilmadi', show_alert=True)
    kb = [
        [InlineKeyboardButton(text='🔒 Claim', callback_data=f'a:claim:{oid}'), InlineKeyboardButton(text='✅ Complete', callback_data=f'a:complete:{oid}')],
        [InlineKeyboardButton(text='↩️ Refund', callback_data=f'a:refund:{oid}'), InlineKeyboardButton(text='📝 Note', callback_data=f'a:note:{oid}')],
        [InlineKeyboardButton(text='🧾 History', callback_data=f'a:hist:{oid}')],
    ]
    await c.answer()
    await c.message.answer(
        f'<blockquote><b>🧾 {o.code}</b></blockquote>👤 User: <code>{o.user_id}</code>\n'
        f'🛒 Xizmat: <b>{o.service}</b>\n🔢 {o.quantity}\n🎯 {o.target}\n'
        f'💰 <b>{money(o.total)}</b>\n📌 <b>{o.status}</b>\n'
        f'👮 {o.assigned_admin_id or "—"}\n📝 {o.admin_note or "—"}',
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb),
    )


@router.callback_query(F.data.startswith('a:claim:'))
async def claim_order(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    oid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        try:
            await claim(s, oid, c.from_user.id)
            await write(s, c.from_user.id, 'ORDER_CLAIM', str(oid))
            await s.commit()
        except Exception as e:
            await s.rollback()
            return await c.answer(str(e), show_alert=True)
    await c.answer('🔒 Order sizga biriktirildi')


@router.callback_query(F.data.startswith('a:complete:'))
async def complete_order(c: CallbackQuery, bot: Bot):
    if not is_admin(c.from_user.id):
        return await deny(c)
    oid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        try:
            o = await s.get(Order, oid, with_for_update=True)
            if not o:
                raise ValueError('ORDER_NOT_FOUND')
            if o.assigned_admin_id and o.assigned_admin_id != c.from_user.id:
                raise ValueError('ORDER_CLAIMED_BY_OTHER_ADMIN')
            if o.status != 'PROCESSING':
                raise ValueError('ORDER_MUST_BE_PROCESSING')
            await transition(s, oid, 'COMPLETED', c.from_user.id, 'Manual fulfillment completed')
            user = await s.get(User, o.user_id, with_for_update=True)
            base = await get_int(s, 'cashback_percent', 2)
            bonus_pct = {'BRONZE': 0, 'SILVER': 1, 'GOLD': 2, 'VIP': 3}.get(user.loyalty_tier, 0)
            cashback = D(o.total) * D(min(10, max(0, base + bonus_pct))) / D(100)
            if cashback > 0:
                before = D(user.cashback)
                user.cashback = before + cashback
                o.cashback_awarded = cashback
                s.add(CashbackLedger(
                    user_id=user.id, entry_type='ORDER_CASHBACK', amount=cashback,
                    balance_before=before, balance_after=user.cashback, reference=o.code,
                    idempotency_key=f'cashback:{o.id}'
                ))
            from app.services.loyalty import points_for_purchase, tier_for
            user.loyalty_points += points_for_purchase(o.total)
            user.loyalty_tier = tier_for(user.loyalty_points)
            ref = await s.scalar(select(Referral).where(Referral.referred_id == o.user_id).with_for_update())
            if ref and not ref.rewarded_at:
                ref.rewarded_at = datetime.now(timezone.utc)
                ref.reward_amount = await get_int(s, 'referral_bonus', 500)
                await change_balance(s, ref.referrer_id, ref.reward_amount, 'REFERRAL_BONUS', o.code, 'First successful purchase', f'refbonus:{ref.id}')
            await write(s, c.from_user.id, 'ORDER_COMPLETE', o.code)
            await s.commit()
        except Exception as e:
            await s.rollback()
            return await c.answer(str(e), show_alert=True)
    try:
        await bot.send_message(o.user_id, f'✅ <b>Buyurtmangiz bajarildi!</b>\n🧾 <code>{o.code}</code>\n💰 {money(o.total)}')
        await bot.send_document(o.user_id, make_receipt(o), caption=f'🧾 <b>{o.code}</b> — elektron chek')
    except Exception:
        pass
    await send_payment_group(bot, o)
    await c.answer('✅ Buyurtma bajarildi')


@router.callback_query(F.data.startswith('a:refund:'))
async def refund_order(c: CallbackQuery, bot: Bot):
    if not is_admin(c.from_user.id):
        return await deny(c)
    oid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        try:
            o = await s.get(Order, oid, with_for_update=True)
            if not o or o.status != 'COMPLETED':
                raise ValueError('ONLY_COMPLETED_CAN_REFUND')
            await transition(s, oid, 'REFUNDED', c.from_user.id, 'Manual refund')
            await change_balance(s, o.user_id, o.total, 'REFUND', o.code, 'Order refund', f'refund:{o.id}')
            await write(s, c.from_user.id, 'ORDER_REFUND', o.code)
            await s.commit()
        except Exception as e:
            await s.rollback()
            return await c.answer(str(e), show_alert=True)
    try:
        await bot.send_message(o.user_id, f'↩️ <b>Refund amalga oshirildi</b>\n🧾 {o.code}\n💰 +{money(o.total)}')
    except Exception:
        pass
    await c.answer('↩️ Refund bajarildi')


@router.callback_query(F.data.startswith('a:hist:'))
async def order_history(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    oid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        rows = list((await s.execute(select(OrderEvent).where(OrderEvent.order_id == oid).order_by(OrderEvent.id))).scalars())
    text = '\n'.join(f'• {e.created_at:%m-%d %H:%M} · {e.status_from or "-"} → {e.status_to or "-"} · {e.actor_id or "system"}' for e in rows) or 'Tarix bo‘sh.'
    await c.answer()
    await c.message.answer('<blockquote><b>🧾 Order history</b></blockquote>\n' + text)


@router.callback_query(F.data.startswith('a:note:'))
async def order_note(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminOrderNoteFlow.note)
    await state.update_data(order_id=int(c.data.rsplit(':', 1)[1]))
    await c.answer()
    await c.message.answer('📝 Admin izohini yuboring:')


@router.message(AdminOrderNoteFlow.note)
async def order_note_save(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    async with SessionLocal() as s:
        o = await s.get(Order, int(data['order_id']), with_for_update=True)
        if not o:
            return await m.answer('❌ Order topilmadi.')
        o.admin_note = clip(m.text, 1000)
        await write(s, m.from_user.id, 'ORDER_NOTE', o.code)
        await s.commit()
    await state.clear()
    await m.answer('✅ Izoh saqlandi.')


@router.callback_query(F.data == 'a:payments')
async def payments(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(Payment).order_by(desc(Payment.id)).limit(20))).scalars())
    kb = [[InlineKeyboardButton(text=f'{p.status} · {p.code} · {plain(p.amount)} · {p.risk_level}', callback_data=f'a:pay:{p.id}')] for p in rows]
    await c.answer()
    await c.message.answer('<blockquote><b>💳 To‘lovlar</b></blockquote>', reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith('a:pay:'))
async def payment_detail(c: CallbackQuery, bot: Bot):
    if not is_admin(c.from_user.id): return await deny(c)
    pid=int(c.data.rsplit(':',1)[1])
    async with SessionLocal() as s: p=await s.get(Payment,pid)
    if not p: return await c.answer('Topilmadi',show_alert=True)
    kb=[[InlineKeyboardButton(text='✅ Tasdiqlash',callback_data=f'a:approve:{pid}'),InlineKeyboardButton(text='❌ Rad etish',callback_data=f'a:reject:{pid}')]]
    await c.answer()
    await c.message.answer(
        f'<blockquote><b>💳 {p.code}</b></blockquote>👤 User: <code>{p.user_id}</code>\n'
        f'💰 Summa: <b>{money(p.amount)}</b>\n🎁 Promo bonus: <b>+{money(p.promo_bonus)}</b>\n'
        f'🛡 Risk: <b>{p.risk_level} / {p.risk_score}</b>\n🔎 OCR summa: <b>{p.ocr_amount or "—"}</b>\n'
        f'🕒 <b>{p.created_at:%Y-%m-%d %H:%M}</b>',
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb),
    )
    try:
        await bot.send_photo(c.message.chat.id,p.receipt_file_id,caption=f'🧾 <b>{p.code}</b>\n💰 {money(p.amount)}\n🛡 {p.risk_level} / {p.risk_score}')
    except Exception: pass


@router.callback_query(F.data.startswith('a:approve:'))
async def payment_approve(c: CallbackQuery, bot: Bot):
    if not is_admin(c.from_user.id):
        return await deny(c)
    pid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        try:
            p = await review_payment(s, pid, c.from_user.id, True)
            await write(s, c.from_user.id, 'PAYMENT_APPROVE', p.code)
            await s.commit()
        except Exception as e:
            await s.rollback()
            return await c.answer(str(e), show_alert=True)
    try:
        await bot.send_message(p.user_id, f'✅ <b>To‘lovingiz tasdiqlandi!</b>\n💰 +{money(p.amount)}')
    except Exception:
        pass
    await c.answer('✅ Tasdiqlandi')


@router.callback_query(F.data.startswith('a:reject:'))
async def payment_reject(c: CallbackQuery, bot: Bot):
    if not is_admin(c.from_user.id):
        return await deny(c)
    pid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        try:
            p = await review_payment(s, pid, c.from_user.id, False)
            await write(s, c.from_user.id, 'PAYMENT_REJECT', p.code)
            await s.commit()
        except Exception as e:
            await s.rollback()
            return await c.answer(str(e), show_alert=True)
    try:
        await bot.send_message(p.user_id, '❌ <b>To‘lovingiz rad etildi.</b> Chekni tekshirib qayta yuboring.')
    except Exception:
        pass
    await c.answer('❌ Rad etildi')


@router.callback_query(F.data == 'a:stars')
async def stars_admin(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(StarPackage).order_by(StarPackage.sort_order, StarPackage.quantity))).scalars())
        rate = await get_int(s, 'stars_price', 195)
    kb = [[InlineKeyboardButton(text=f'⭐ {p.quantity} · {plain(rate*p.quantity)}', callback_data=f'a:sp:{p.id}')] for p in rows]
    kb += [[InlineKeyboardButton(text='➕ Paket', callback_data='a:starsadd'), InlineKeyboardButton(text='💰 Narx', callback_data='a:price')]]
    await c.answer()
    await c.message.answer('<blockquote><b>⭐ Stars katalogi</b></blockquote>', reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data == 'a:starsadd')
async def stars_add(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminStarsFlow.quantity)
    await c.answer()
    await c.message.answer('⭐ Paket miqdorini kiriting:')


@router.message(AdminStarsFlow.quantity)
async def stars_add_qty(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    try:
        q = parse_positive_int(m.text)
    except ValueError:
        return await m.answer('❌ Musbat butun son kiriting.')
    await state.update_data(quantity=q)
    await state.set_state(AdminStarsFlow.sort_order)
    await m.answer('🔀 Tartib raqami:')


@router.message(AdminStarsFlow.sort_order)
async def stars_add_finish(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    try:
        order = parse_positive_int(m.text)
    except ValueError:
        return await m.answer('❌ Musbat son kiriting.')
    data = await state.get_data()
    async with SessionLocal() as s:
        if await s.scalar(select(StarPackage.id).where(StarPackage.quantity == data['quantity'])):
            return await m.answer('❌ Bu Stars paketi allaqachon mavjud.')
        s.add(StarPackage(quantity=data['quantity'], sort_order=order, active=True))
        await write(s, m.from_user.id, 'STAR_PACKAGE_ADD', str(data['quantity']))
        await s.commit()
    await state.clear()
    await m.answer('✅ Stars paketi qo‘shildi.')


@router.callback_query(F.data.startswith('a:sp:'))
async def star_package_detail(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    pid = int(c.data.rsplit(':', 1)[1])
    await c.answer()
    await c.message.answer('⭐ Paket boshqaruvi:', reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='🟢/🔴 Active', callback_data=f'a:spt:{pid}'), InlineKeyboardButton(text='🔥 Popular', callback_data=f'a:spp:{pid}')],
        [InlineKeyboardButton(text='🗑 O‘chirish', callback_data=f'a:spdel:{pid}')],
        [InlineKeyboardButton(text='↩️ Orqaga', callback_data='a:stars')],
    ]))


@router.callback_query(F.data.startswith('a:spt:'))
async def star_toggle(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    pid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        p = await s.get(StarPackage, pid, with_for_update=True)
        if not p:
            return await c.answer('Topilmadi', show_alert=True)
        p.active = not p.active
        await s.commit()
    await c.answer('✅ Yangilandi')


@router.callback_query(F.data.startswith('a:spp:'))
async def star_pop(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    pid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        p = await s.get(StarPackage, pid, with_for_update=True)
        if not p:
            return await c.answer('Topilmadi', show_alert=True)
        p.popular = not p.popular
        await s.commit()
    await c.answer('🔥 Yangilandi')


@router.callback_query(F.data.startswith('a:spdel:'))
async def star_delete(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    pid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        p = await s.get(StarPackage, pid)
        if not p:
            return await c.answer('Topilmadi', show_alert=True)
        await s.delete(p)
        await write(s, c.from_user.id, 'STAR_PACKAGE_DELETE', str(pid))
        await s.commit()
    await c.answer('🗑 O‘chirildi', show_alert=True)


@router.callback_query(F.data == 'a:price')
async def stars_price(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rate = await get_int(s, 'stars_price', 195)
    await state.set_state(AdminSettingFlow.value)
    await state.update_data(key='stars_price')
    await c.answer()
    await c.message.answer(f'💰 Hozirgi 1 Stars: <b>{rate} so‘m</b>\nYangi narxni yuboring:')


@router.callback_query(F.data == 'a:gifts')
async def gifts_admin(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(Gift).order_by(Gift.sort_order, Gift.id).limit(20))).scalars())
        rate = await get_int(s, 'stars_price', 195)
    kb = [[InlineKeyboardButton(text=f'{g.emoji} {g.name} · {plain(g.stars_value*rate)}', callback_data=f'a:gift:{g.id}')] for g in rows]
    kb.append([InlineKeyboardButton(text='➕ Gift', callback_data='a:giftadd')])
    await c.answer()
    await c.message.answer('<blockquote><b>🎁 Gift katalogi</b></blockquote>', reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data == 'a:giftadd')
async def gift_add(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminGiftFlow.name)
    await c.answer()
    await c.message.answer('🎁 Gift nomi:')


@router.message(AdminGiftFlow.name)
async def gift_name(m: Message, state: FSMContext):
    await state.update_data(name=clip(m.text, 120))
    await state.set_state(AdminGiftFlow.emoji)
    await m.answer('✨ Emoji:')


@router.message(AdminGiftFlow.emoji)
async def gift_emoji(m: Message, state: FSMContext):
    await state.update_data(emoji=clip(m.text or '🎁', 16))
    await state.set_state(AdminGiftFlow.stars)
    await m.answer('⭐ Gift Stars qiymati:')


@router.message(AdminGiftFlow.stars)
async def gift_stars(m: Message, state: FSMContext):
    try:
        sv = parse_positive_int(m.text)
    except ValueError:
        return await m.answer('❌ Musbat son kiriting.')
    await state.update_data(stars=sv)
    await state.set_state(AdminGiftFlow.category)
    await m.answer('🏷 Kategoriya:')


@router.message(AdminGiftFlow.category)
async def gift_finish(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    async with SessionLocal() as s:
        s.add(Gift(name=data['name'], emoji=data['emoji'], stars_value=data['stars'], category=clip(m.text or 'GENERAL', 40), sort_order=999))
        await write(s, m.from_user.id, 'GIFT_ADD', data['name'])
        await s.commit()
    await state.clear()
    await m.answer('✅ Gift qo‘shildi.')


@router.callback_query(F.data.startswith('a:gift:'))
async def gift_detail(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    gid = int(c.data.rsplit(':', 1)[1])
    await c.answer()
    await c.message.answer('🎁 Gift boshqaruvi:', reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='🟢/🔴 Active', callback_data=f'a:giftact:{gid}'), InlineKeyboardButton(text='🔥 Popular', callback_data=f'a:giftpop:{gid}')],
        [InlineKeyboardButton(text='🆕 New', callback_data=f'a:giftnew:{gid}'), InlineKeyboardButton(text='🗑 Delete', callback_data=f'a:giftd:{gid}')],
        [InlineKeyboardButton(text='↩️ Orqaga', callback_data='a:gifts')],
    ]))


async def gift_flag(c: CallbackQuery, field: str):
    gid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        g = await s.get(Gift, gid, with_for_update=True)
        if not g:
            return await c.answer('Topilmadi', show_alert=True)
        setattr(g, field, not bool(getattr(g, field)))
        await write(s, c.from_user.id, 'GIFT_FLAG', f'{gid}:{field}')
        await s.commit()
    await c.answer('✅ Yangilandi')


@router.callback_query(F.data.startswith('a:giftact:'))
async def gift_toggle(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await gift_flag(c, 'active')


@router.callback_query(F.data.startswith('a:giftpop:'))
async def gift_popular(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await gift_flag(c, 'popular')


@router.callback_query(F.data.startswith('a:giftnew:'))
async def gift_new(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await gift_flag(c, 'is_new')


@router.callback_query(F.data.startswith('a:giftd:'))
async def gift_delete_one(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    gid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        g = await s.get(Gift, gid)
        if not g:
            return await c.answer('Topilmadi', show_alert=True)
        await s.delete(g)
        await write(s, c.from_user.id, 'GIFT_DELETE', str(gid))
        await s.commit()
    await c.answer('🗑 Gift o‘chirildi', show_alert=True)


@router.callback_query(F.data == 'a:giftdel')
async def gift_delete_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminSettingFlow.value); await state.update_data(key='gift_delete'); await c.answer(); await c.message.answer('🗑 O‘chiriladigan Gift <b>ID</b> raqamini yuboring:')


@router.callback_query(F.data == 'a:promo')
async def promo_admin(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await c.answer()
    await c.message.answer('🎟 Promo boshqaruvi:', reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='➕ Yaratish', callback_data='a:promoadd'), InlineKeyboardButton(text='📋 Ro‘yxat', callback_data='a:promolist')],
        [InlineKeyboardButton(text='↩️ Orqaga', callback_data='adm:menu:commerce')]
    ]))


@router.callback_query(F.data == 'a:promoadd')
async def promo_add(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminSettingFlow.value)
    await state.update_data(key='promo_simple')
    await c.answer()
    await c.message.answer('🎟 Promo: <code>KOD PERCENT 10 100</code> yoki <code>KOD FIXED 5000 100</code>')


@router.message(AdminSettingFlow.value)
async def setting_value(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id): return
    data=await state.get_data(); key=str(data.get('key','')); raw=(m.text or '').strip()

    # Contest editing
    if key.startswith('contest_edit:'):
        _,field,cid_s=key.split(':',2); cid=int(cid_s)
        async with SessionLocal() as s:
            row=await s.get(Contest,cid,with_for_update=True)
            if not row: return await state.clear() or m.answer('❌ Konkurs topilmadi.')
            try:
                if field=='title': row.title=clip(raw,255) or row.title
                elif field=='description': row.description=clip(raw,2000) or row.description
                elif field=='prize': row.prize=clip(raw,1000) or row.prize
                elif field=='winners': row.winners_count=parse_positive_int(raw)
                elif field=='duration':
                    from app.utils.text import parse_duration
                    seconds=parse_duration(raw)
                    if not 60<=seconds<=31*86400: raise ValueError('INVALID_DURATION')
                    row.ends_at=datetime.now(timezone.utc)+timedelta(seconds=seconds)
                else: raise ValueError('INVALID_FIELD')
            except Exception: return await m.answer('❌ Qiymat noto‘g‘ri. Qaytadan kiriting.')
            await write(s,m.from_user.id,'CONTEST_EDIT',f'{cid}:{field}'); await s.commit()
        await state.clear(); return await m.answer('✅ Konkurs ma’lumoti yangilandi.')

    # Channel editing: first choose id, then field
    if key=='channel_edit_pick':
        try: cid=parse_positive_int(raw)
        except ValueError: return await m.answer('❌ Kanal ID musbat son bo‘lishi kerak.')
        async with SessionLocal() as s:
            exists=await s.get(RequiredChannel,cid)
        if not exists: return await m.answer('❌ Kanal topilmadi.')
        await state.update_data(key=f'channel_edit_wait:{cid}')
        return await m.answer('✏️ Maydonni tanlash uchun quyidagidan birini yozing: <code>title</code>, <code>url</code>, <code>channel</code>, <code>sort</code> yoki <code>active</code>.')
    if key.startswith('channel_edit_wait:'):
        cid=int(key.split(':',1)[1]); field=raw.lower()
        if field not in {'title','url','channel','sort','active'}: return await m.answer('❌ Noto‘g‘ri maydon.')
        if field=='active':
            async with SessionLocal() as s:
                row=await s.get(RequiredChannel,cid,with_for_update=True)
                if not row: return await m.answer('❌ Kanal topilmadi.')
                row.active=not row.active; await write(s,m.from_user.id,'CHANNEL_TOGGLE',str(cid)); await s.commit()
            await state.clear(); return await m.answer('✅ Kanal holati o‘zgartirildi.')
        await state.update_data(key=f'channel_edit:{field}:{cid}')
        return await m.answer(f'✏️ {field} uchun yangi qiymatni yuboring:')
    if key.startswith('channel_edit:'):
        _,field,cid_s=key.split(':',2); cid=int(cid_s)
        async with SessionLocal() as s:
            row=await s.get(RequiredChannel,cid,with_for_update=True)
            if not row: return await state.clear() or m.answer('❌ Kanal topilmadi.')
            if field=='title': row.title=clip(raw,255)
            elif field=='url':
                if not raw.startswith(('http://','https://','tg://')): return await m.answer('❌ URL http/https bilan boshlansin.')
                row.join_url=clip(raw,500)
            elif field=='channel': row.channel=clip(raw,255)
            elif field=='sort':
                try: row.sort_order=parse_positive_int(raw)
                except ValueError: return await m.answer('❌ Tartib son bo‘lishi kerak.')
            await write(s,m.from_user.id,'CHANNEL_EDIT',f'{cid}:{field}'); await s.commit()
        await state.clear(); return await m.answer('✅ Kanal yangilandi.')

    if key=='channel_delete':
        try: cid=parse_positive_int(raw)
        except ValueError: return await m.answer('❌ ID son bo‘lishi kerak.')
        async with SessionLocal() as s:
            row=await s.get(RequiredChannel,cid)
            if not row: return await m.answer('❌ Kanal topilmadi.')
            await s.delete(row); await write(s,m.from_user.id,'CHANNEL_DELETE',str(cid)); await s.commit()
        await state.clear(); return await m.answer('🗑 Kanal butunlay o‘chirildi.')

    if key in {'star_delete','gift_delete'}:
        try: item_id=parse_positive_int(raw)
        except ValueError: return await m.answer('❌ ID musbat son bo‘lishi kerak.')
        async with SessionLocal() as s:
            model=StarPackage if key=='star_delete' else Gift
            row=await s.get(model,item_id)
            if not row: return await m.answer('❌ Topilmadi.')
            await s.delete(row); await write(s,m.from_user.id,key.upper(),str(item_id)); await s.commit()
        await state.clear(); return await m.answer('🗑 Muvaffaqiyatli o‘chirildi.')

    if key=='promo_delete':
        try: pid=parse_positive_int(raw)
        except ValueError: return await m.answer('❌ ID musbat son bo‘lishi kerak.')
        async with SessionLocal() as s:
            row=await s.get(PromoCode,pid)
            if not row: return await m.answer('❌ Promo topilmadi.')
            await s.delete(row); await write(s,m.from_user.id,'PROMO_DELETE',str(pid)); await s.commit()
        await state.clear(); return await m.answer('🗑 Promo butunlay o‘chirildi.')

    if key=='promo_simple':
        parts=raw.split()
        if len(parts)!=4 or parts[1].upper() not in {'PERCENT','FIXED'}: return await m.answer('❌ Format: <code>KOD PERCENT 10 100</code>')
        code,dtype=parts[0].upper(),parts[1].upper()
        try: value=Decimal(parts[2].replace(',','.')); max_uses=parse_positive_int(parts[3])
        except (InvalidOperation,ValueError): return await m.answer('❌ Qiymat noto‘g‘ri.')
        if value<=0: return await m.answer('❌ Qiymat 0 dan katta bo‘lishi kerak.')
        if dtype=='PERCENT' and value>100: return await m.answer('❌ Foiz 100 dan oshmasin.')
        async with SessionLocal() as s:
            if await s.scalar(select(PromoCode.id).where(PromoCode.code==code)): return await m.answer('❌ Promo mavjud.')
            s.add(PromoCode(code=code,discount_type=dtype,value=value,max_uses=max_uses,per_user_limit=1,active=True))
            await write(s,m.from_user.id,'PROMO_ADD',code); await s.commit()
        await state.clear(); return await m.answer('✅ Promo yaratildi.')

    numeric={'stars_price','min_stars','max_stars','min_topup','max_topup','referral_bonus','cashback_percent','payment_chat_id'}
    if key in numeric:
        try: value=int(raw)
        except ValueError: return await m.answer('❌ Butun son kiriting.')
        if key!='payment_chat_id' and value<0: return await m.answer('❌ Manfiy qiymat mumkin emas.')
        if key=='stars_price' and value<=0: return await m.answer('❌ Stars narxi 0 dan katta bo‘lishi kerak.')
        if key=='cashback_percent' and not 0<=value<=10: return await m.answer('❌ Cashback 0–10% oralig‘ida bo‘lsin.')
        async with SessionLocal() as s:
            await set_value(s,key,value); await write(s,m.from_user.id,'SETTING_UPDATE',key,str(value))
        await state.clear(); return await m.answer(f'✅ <b>{key}</b> yangilandi.')

    await state.clear(); await m.answer('❌ Noma’lum admin amali.')


@router.callback_query(F.data == 'a:promolist')
async def promo_list(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(PromoCode).order_by(desc(PromoCode.id)).limit(20))).scalars())
    kb=[[InlineKeyboardButton(text=f'{"🟢" if p.active else "🔴"} {p.code} · {p.discount_type} {p.value}',callback_data=f'a:promot:{p.id}'), InlineKeyboardButton(text='🗑',callback_data=f'a:promodel:{p.id}')] for p in rows]
    kb.append([InlineKeyboardButton(text='➕ Yangi promo',callback_data='a:promoadd')])
    await c.answer(); await c.message.answer('<blockquote><b>🎟 Promo ro‘yxati</b></blockquote>Har bir promo ustiga bosib ON/OFF qiling yoki 🗑 bilan butunlay o‘chiring.',reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith('a:promot:'))
async def promo_toggle(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    pid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        p = await s.get(PromoCode, pid, with_for_update=True)
        if not p:
            return await c.answer('Topilmadi', show_alert=True)
        p.active = not p.active
        await write(s, c.from_user.id, 'PROMO_TOGGLE', str(pid))
        await s.commit()
    await c.answer('✅ Promo yangilandi')


@router.callback_query(F.data == 'a:cashback')
async def cashback_admin(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        value = await get_int(s, 'cashback_percent', 2)
    await c.answer()
    await c.message.answer(f'<blockquote><b>🎁 Cashback</b></blockquote>Base: <b>{value}%</b>\nTier bonuslari: Silver +1%, Gold +2%, VIP +3%')


@router.callback_query(F.data == 'a:loyalty')
async def loyalty_admin(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await c.answer()
    await c.message.answer('<blockquote><b>💎 Loyalty</b></blockquote>🥉 Bronze → 0%\n🥈 Silver → +1%\n🥇 Gold → +2%\n💎 VIP → +3%')


@router.callback_query(F.data == 'a:limits')
async def limits(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        keys = ('min_stars', 'max_stars', 'min_topup', 'max_topup', 'stars_price', 'cashback_percent', 'referral_bonus')
        vals = {k: await get_int(s, k, 0) for k in keys}
    await c.answer()
    await c.message.answer('<blockquote><b>📏 Limitlar</b></blockquote>\n' + '\n'.join(f'• {k}: <b>{v}</b>' for k,v in vals.items()))


# ============================ USERS: 15 ============================
@router.callback_query(F.data == 'a:crm')
async def crm(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminSearchFlow.query)
    await c.answer()
    await c.message.answer('🔎 Telegram ID yoki @username yuboring:')


@router.message(AdminSearchFlow.query)
async def crm_find(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    q = (m.text or '').strip().lstrip('@')
    mode=(await state.get_data()).get('mode')
    async with SessionLocal() as s:
        try: u = await s.get(User,int(q))
        except ValueError: u = await s.scalar(select(User).where(func.lower(User.username)==q.lower()))
    if not u: return await m.answer('❌ User topilmadi.')
    await state.clear()
    await m.answer(
        f'<blockquote><b>👤 CRM</b></blockquote>🆔 <code>{u.id}</code>\n👤 @{u.username or "—"}\n'
        f'💰 {money(u.balance)}\n🎁 {money(u.cashback)}\n💎 {u.loyalty_tier}\n'
        f'🚫 Block: {u.blocked}\n🟢 Trusted: {u.trusted}',
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text='➕ Balans', callback_data=f'a:credit:{u.id}'), InlineKeyboardButton(text='➖ Balans', callback_data=f'a:debit:{u.id}')],
            [InlineKeyboardButton(text='🚫 Block', callback_data=f'a:block:{u.id}'), InlineKeyboardButton(text='✅ Unblock', callback_data=f'a:unblock:{u.id}')],
            [InlineKeyboardButton(text='🟢 Trust', callback_data=f'a:trust:{u.id}'), InlineKeyboardButton(text='⚪ Untrust', callback_data=f'a:untrust:{u.id}')],
        ])
    )


@router.callback_query(F.data.startswith('a:userprofile:'))
async def user_profile(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    uid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        u = await s.get(User, uid)
    if not u:
        return await c.answer('Topilmadi', show_alert=True)
    await c.answer()
    await c.message.answer(f'<blockquote><b>👤 User</b></blockquote>🆔 <code>{u.id}</code>\n💰 {money(u.balance)}\n🎁 {money(u.cashback)}\n💎 {u.loyalty_tier}')


async def adjust_start(c: CallbackQuery, state: FSMContext, sign: int):
    uid = int(c.data.rsplit(':', 1)[1])
    await state.set_state(AdminAdjustFlow.amount)
    await state.update_data(user_id=uid, sign=sign)
    await c.answer()
    await c.message.answer('💰 Miqdorni kiriting:')


@router.callback_query(F.data.startswith('a:credit:'))
async def credit(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await adjust_start(c, state, 1)


@router.callback_query(F.data.startswith('a:debit:'))
async def debit(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await adjust_start(c, state, -1)


@router.message(AdminAdjustFlow.amount)
async def adjust_amount(m: Message, state: FSMContext):
    try:
        amount = parse_positive_int(m.text)
    except ValueError:
        return await m.answer('❌ Musbat son kiriting.')
    await state.update_data(amount=amount)
    await state.set_state(AdminAdjustFlow.reason)
    await m.answer('📝 Sababni kiriting:')


@router.message(AdminAdjustFlow.reason)
async def adjust_reason(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    delta = data['amount'] * data['sign']
    async with SessionLocal() as s:
        try:
            u = await change_balance(s, data['user_id'], delta, 'ADMIN_ADJUSTMENT', None, clip(m.text, 500), f'admin:{m.from_user.id}:{data["user_id"]}:{datetime.now(timezone.utc).timestamp()}')
            await write(s, m.from_user.id, 'BALANCE_ADJUST', str(u.id), clip(m.text, 500))
            await s.commit()
        except Exception as e:
            await s.rollback()
            return await m.answer(f'❌ {e}')
    await state.clear()
    await m.answer(f'✅ Balans: <b>{money(u.balance)}</b>')


async def user_block(c: CallbackQuery, blocked: bool):
    uid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        u = await s.get(User, uid, with_for_update=True)
        if not u:
            return await c.answer('Topilmadi', show_alert=True)
        u.blocked = blocked
        await write(s, c.from_user.id, 'USER_BLOCK', str(uid), str(blocked))
        await s.commit()
    await c.answer('✅ Yangilandi')


@router.callback_query(F.data.startswith('a:block:'))
async def block(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await user_block(c, True)


@router.callback_query(F.data.startswith('a:unblock:'))
async def unblock(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await user_block(c, False)


async def user_trust(c: CallbackQuery, trusted: bool):
    uid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        u = await s.get(User, uid, with_for_update=True)
        if not u:
            return await c.answer('Topilmadi', show_alert=True)
        u.trusted = trusted
        await write(s, c.from_user.id, 'USER_TRUST', str(uid), str(trusted))
        await s.commit()
    await c.answer('✅ Yangilandi')


@router.callback_query(F.data.startswith('a:trust:'))
async def trust(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await user_trust(c, True)


@router.callback_query(F.data.startswith('a:untrust:'))
async def untrust(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await user_trust(c, False)


@router.callback_query(F.data == 'a:pendingorders')
async def pending_orders(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(Order).where(Order.status.in_(['PENDING', 'PROCESSING'])).order_by(Order.id).limit(20))).scalars())
    await c.answer()
    await c.message.answer('<blockquote><b>📦 Pending orderlar</b></blockquote>\n' + '\n'.join(f'• {o.code} · {o.status} · {money(o.total)}' for o in rows) or 'Bo‘sh.')


@router.callback_query(F.data == 'a:claim')
async def claim_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.order_id); await state.update_data(action='claim'); await c.answer(); await c.message.answer('🔒 Claim qilinadigan <b>Order ID</b>ni yuboring:')


@router.callback_query(F.data == 'a:complete')
async def complete_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.order_id); await state.update_data(action='complete'); await c.answer(); await c.message.answer('✅ Bajariladigan <b>Order ID</b>ni yuboring:')


@router.callback_query(F.data == 'a:refund')
async def refund_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.order_id); await state.update_data(action='refund'); await c.answer(); await c.message.answer('↩️ Refund qilinadigan <b>Order ID</b>ni yuboring:')


@router.callback_query(F.data == 'a:note')
async def note_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.order_id); await state.update_data(action='note'); await c.answer(); await c.message.answer('📝 Izoh yoziladigan <b>Order ID</b>ni yuboring:')


@router.callback_query(F.data == 'a:history')
async def history_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.order_id); await state.update_data(action='history'); await c.answer(); await c.message.answer('🧾 Tarixi ko‘riladigan <b>Order ID</b>ni yuboring:')


@router.callback_query(F.data == 'a:broadcast')
async def broadcast(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminBroadcastFlow.body)
    await c.answer()
    await c.message.answer(
        '<blockquote><b>📢 Broadcast</b></blockquote>'
        'Matn, rasm, video yoki boshqa Telegram xabarini yuboring.\n\n'
        'Bot xabarni nusxalab foydalanuvchilarga jo‘natadi.'
    )


@router.message(AdminBroadcastFlow.body)
async def broadcast_create(m: Message, state: FSMContext, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    body = clip(m.text or m.caption or '', 5000)
    async with SessionLocal() as s:
        job = BroadcastJob(
            admin_id=m.from_user.id,
            body=body,
            source_chat_id=m.chat.id,
            source_message_id=m.message_id,
            status='PENDING',
        )
        s.add(job)
        await s.flush()
        job_id = job.id
        await s.commit()
    await state.clear()
    job = await run_broadcast_batch(bot, job_id, 15)
    lines = (
        f'<blockquote><b>📢 Broadcast #{job.id}</b></blockquote>'
        f'✅ Yuborildi: <b>{job.sent_count}</b>\n'
        f'❌ Xato: <b>{job.failed_count}</b>\n'
        f'📌 Holat: <b>{job.status}</b>'
    )
    kb = []
    if job.status != 'DONE':
        kb.append([InlineKeyboardButton(text='▶️ Keyingi 15 ta', callback_data=f'a:bnext:{job.id}')])
    kb.append([InlineKeyboardButton(text='↩️ Admin', callback_data='a:panel')])
    await m.answer(lines, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith('a:bnext:'))
async def broadcast_next(c: CallbackQuery, bot: Bot):
    if not is_admin(c.from_user.id):
        return await deny(c)
    jid = int(c.data.rsplit(':', 1)[1])
    try:
        job = await run_broadcast_batch(bot, jid, 15)
    except Exception as e:
        return await c.answer(str(e), show_alert=True)
    await c.answer(f'✅ {job.sent_count} / ❌ {job.failed_count}')
    kb = []
    if job.status != 'DONE':
        kb.append([InlineKeyboardButton(text='▶️ Keyingi 15 ta', callback_data=f'a:bnext:{job.id}')])
    kb.append([InlineKeyboardButton(text='↩️ Admin', callback_data='a:panel')])
    await c.message.answer(
        f'<blockquote><b>📢 Broadcast #{job.id}</b></blockquote>'
        f'✅ Yuborildi: <b>{job.sent_count}</b>\n'
        f'❌ Xato: <b>{job.failed_count}</b>\n'
        f'📌 Holat: <b>{job.status}</b>',
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )


@router.callback_query(F.data == 'a:userprofile')
async def user_profile_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminSearchFlow.query); await state.update_data(mode='profile'); await c.answer(); await c.message.answer('👤 Ko‘riladigan foydalanuvchi <b>ID</b> yoki <b>@username</b>ini yuboring:')

@router.callback_query(F.data == 'a:credit')
async def credit_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.user_id); await state.update_data(action='credit'); await c.answer(); await c.message.answer('➕ Balans qo‘shiladigan foydalanuvchi <b>ID</b>ni yuboring:')

@router.callback_query(F.data == 'a:debit')
async def debit_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.user_id); await state.update_data(action='debit'); await c.answer(); await c.message.answer('➖ Balansi ayiriladigan foydalanuvchi <b>ID</b>ni yuboring:')

@router.callback_query(F.data == 'a:block')
async def block_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.user_id); await state.update_data(action='block'); await c.answer(); await c.message.answer('🚫 Bloklanadigan foydalanuvchi <b>ID</b>ni yuboring:')

@router.callback_query(F.data == 'a:unblock')
async def unblock_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.user_id); await state.update_data(action='unblock'); await c.answer(); await c.message.answer('✅ Blokdan chiqariladigan foydalanuvchi <b>ID</b>ni yuboring:')

@router.callback_query(F.data == 'a:trust')
async def trust_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.user_id); await state.update_data(action='trust'); await c.answer(); await c.message.answer('🟢 Trusted qilinadigan foydalanuvchi <b>ID</b>ni yuboring:')

@router.callback_query(F.data == 'a:untrust')
async def untrust_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminUserActionFlow.user_id); await state.update_data(action='untrust'); await c.answer(); await c.message.answer('⚪ Trusted holati olib tashlanadigan <b>User ID</b>ni yuboring:')

@router.message(AdminUserActionFlow.user_id)
async def admin_user_action_user_id(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id): return
    try: uid=parse_positive_int(m.text)
    except ValueError: return await m.answer('❌ Foydalanuvchi IDsi son bo‘lishi kerak.')
    data=await state.get_data(); action=data.get('action')
    if action in {'credit','debit'}:
        await state.update_data(user_id=uid)
        await state.set_state(AdminUserActionFlow.amount)
        return await m.answer('💰 Miqdorni yuboring:')
    async with SessionLocal() as s:
        u=await s.get(User,uid,with_for_update=True)
        if not u: return await m.answer('❌ User topilmadi.')
        if action=='block': u.blocked=True
        elif action=='unblock': u.blocked=False
        elif action=='trust': u.trusted=True
        elif action=='untrust': u.trusted=False
        else: return await m.answer('❌ Noma’lum amal.')
        await write(s,m.from_user.id,f'USER_{action.upper()}',str(uid)); await s.commit()
    await state.clear(); await m.answer('✅ Foydalanuvchi holati yangilandi.')
    await __import__('app.redis_client',fromlist=['delete']).delete(f'blocked:v43:{uid}')

@router.message(AdminUserActionFlow.amount)
async def admin_user_action_amount(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id): return
    try: amount=parse_positive_int(m.text)
    except ValueError: return await m.answer('❌ Musbat butun son kiriting.')
    await state.update_data(amount=amount); await state.set_state(AdminUserActionFlow.reason); await m.answer('📝 Sababni yuboring:')

@router.message(AdminUserActionFlow.reason)
async def admin_user_action_reason(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id): return
    data=await state.get_data(); sign=1 if data.get('action')=='credit' else -1; uid=int(data['user_id'])
    reason=clip(m.text,500) or 'Admin adjustment'
    async with SessionLocal() as s:
        try:
            u=await change_balance(s,uid,sign*int(data['amount']),'ADMIN_CREDIT' if sign>0 else 'ADMIN_DEBIT',None,reason,f'admin-adjust:{m.from_user.id}:{uid}:{datetime.now(timezone.utc).timestamp()}')
        except Exception as e:
            await s.rollback(); return await m.answer(f'❌ {e}')
        await write(s,m.from_user.id,'BALANCE_ADJUST',str(uid),reason); await s.commit()
    await state.clear(); await m.answer(f'✅ Yangi balans: <b>{money(u.balance)}</b>')

@router.message(AdminUserActionFlow.order_id)
async def admin_order_action_input(m: Message, state: FSMContext, bot: Bot):
    if not is_admin(m.from_user.id): return
    try: oid=parse_positive_int(m.text)
    except ValueError: return await m.answer('❌ Order ID son bo‘lishi kerak.')
    data=await state.get_data(); action=data.get('action')
    if action=='note':
        await state.update_data(order_id=oid); await state.set_state(AdminUserActionFlow.note); return await m.answer('📝 Order izohini yuboring:')
    async with SessionLocal() as s:
        try:
            if action=='claim':
                o=await claim(s,oid,m.from_user.id)
                await write(s,m.from_user.id,'ORDER_CLAIM',o.code); await s.commit(); await state.clear(); return await m.answer('🔒 Order sizga biriktirildi.')
            o=await s.get(Order,oid,with_for_update=True)
            if not o: raise ValueError('ORDER_NOT_FOUND')
            if action=='complete':
                if o.assigned_admin_id and o.assigned_admin_id!=m.from_user.id: raise ValueError('ORDER_CLAIMED_BY_OTHER_ADMIN')
                if o.status!='PROCESSING': raise ValueError('ORDER_MUST_BE_PROCESSING')
                await transition(s,oid,'COMPLETED',m.from_user.id,'Manual fulfillment completed')
                user=await s.get(User,o.user_id,with_for_update=True)
                base=await get_int(s,'cashback_percent',2); bonus_pct={'BRONZE':0,'SILVER':1,'GOLD':2,'VIP':3}.get(user.loyalty_tier,0)
                cashback=D(o.total)*D(min(10,max(0,base+bonus_pct)))/D(100)
                if cashback>0:
                    before=D(user.cashback); user.cashback=before+cashback; o.cashback_awarded=cashback
                    s.add(CashbackLedger(user_id=user.id,entry_type='ORDER_CASHBACK',amount=cashback,balance_before=before,balance_after=user.cashback,reference=o.code,idempotency_key=f'cashback:{o.id}'))
                from app.services.loyalty import points_for_purchase,tier_for
                user.loyalty_points+=points_for_purchase(o.total); user.loyalty_tier=tier_for(user.loyalty_points)
                ref=await s.scalar(select(Referral).where(Referral.referred_id==o.user_id).with_for_update())
                if ref and not ref.rewarded_at:
                    ref.rewarded_at=datetime.now(timezone.utc); ref.reward_amount=await get_int(s,'referral_bonus',500); await change_balance(s,ref.referrer_id,ref.reward_amount,'REFERRAL_BONUS',o.code,'First successful purchase',f'refbonus:{ref.id}')
                await write(s,m.from_user.id,'ORDER_COMPLETE',o.code); await s.commit()
                await state.clear()
                # Database transaction is already committed; notifications are best-effort.
                try: await bot.send_message(o.user_id,f'✅ <b>Buyurtmangiz bajarildi!</b>\n🧾 <code>{o.code}</code>\n💰 {money(o.total)}')
                except Exception: pass
                try: await bot.send_document(o.user_id,make_receipt(o),caption=f'🧾 <b>{o.code}</b> — elektron chek')
                except Exception: pass
                await send_payment_group(bot,o)
                return await m.answer('✅ Buyurtma bajarildi.')
            if action=='refund':
                if o.status!='COMPLETED': raise ValueError('ONLY_COMPLETED_CAN_REFUND')
                await transition(s,oid,'REFUNDED',m.from_user.id,'Manual refund')
                await change_balance(s,o.user_id,o.total,'REFUND',o.code,'Order refund',f'refund:{o.id}')
                await write(s,m.from_user.id,'ORDER_REFUND',o.code); await s.commit(); await state.clear(); return await m.answer('↩️ Refund bajarildi.')
            if action=='history':
                events=list((await s.execute(select(OrderEvent).where(OrderEvent.order_id==oid).order_by(OrderEvent.id))).scalars())
                text='<blockquote><b>🧾 Order history</b></blockquote>\n'+'\n'.join(f'{e.created_at:%m-%d %H:%M} · {e.status_from or "-"} → {e.status_to or "-"} · {e.actor_id or "system"}' for e in events)
                await state.clear(); await m.answer(text if events else '<blockquote><b>🧾 Order history</b></blockquote>Tarix bo‘sh.')
                await s.rollback(); return
            raise ValueError('UNKNOWN_ACTION')
        except Exception as e:
            await s.rollback(); return await m.answer(f'❌ {e}')

@router.message(AdminUserActionFlow.note)
async def admin_order_action_note(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id): return
    data=await state.get_data(); oid=int(data['order_id'])
    async with SessionLocal() as s:
        o=await s.get(Order,oid,with_for_update=True)
        if not o: return await m.answer('❌ Order topilmadi.')
        o.admin_note=clip(m.text,1000); await write(s,m.from_user.id,'ORDER_NOTE',o.code); await s.commit()
    await state.clear(); await m.answer('✅ Izoh saqlandi.')


# ============================ MARKETING: 15 ============================
@router.callback_query(F.data == 'a:contest')
async def contest_admin(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(Contest).order_by(desc(Contest.id)).limit(20))).scalars())
    kb = [[InlineKeyboardButton(text=f'{"🟢" if x.active else "🔴"} {x.title}', callback_data=f'a:cv:{x.id}')] for x in rows]
    kb.append([InlineKeyboardButton(text='➕ Konkurs yaratish', callback_data='a:contestadd')])
    await c.answer()
    await c.message.answer('<blockquote><b>🏆 Konkurslar</b></blockquote>', reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data == 'a:contestadd')
async def contest_add(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminContestFlow.title)
    await c.answer()
    await c.message.answer('🏆 Konkurs nomi:')


@router.message(AdminContestFlow.title)
async def contest_title(m: Message, state: FSMContext):
    await state.update_data(title=clip(m.text, 255))
    await state.set_state(AdminContestFlow.description)
    await m.answer('📝 Tavsif:')


@router.message(AdminContestFlow.description)
async def contest_desc(m: Message, state: FSMContext):
    await state.update_data(description=clip(m.text, 2000))
    await state.set_state(AdminContestFlow.prize)
    await m.answer('🎁 Sovrin:')


@router.message(AdminContestFlow.prize)
async def contest_prize(m: Message, state: FSMContext):
    await state.update_data(prize=clip(m.text, 1000))
    await state.set_state(AdminContestFlow.duration)
    await m.answer('⏳ Davomiylikni tanlang yoki yozing:', reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='1 soat',callback_data='a:dur:3600'),InlineKeyboardButton(text='2 soat',callback_data='a:dur:7200'),InlineKeyboardButton(text='6 soat',callback_data='a:dur:21600')],[InlineKeyboardButton(text='12 soat',callback_data='a:dur:43200'),InlineKeyboardButton(text='1 kun',callback_data='a:dur:86400'),InlineKeyboardButton(text='3 kun',callback_data='a:dur:259200')]]))


@router.callback_query(F.data.startswith('a:dur:'))
async def contest_duration_button(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    seconds=int(c.data.rsplit(':',1)[1]); await state.update_data(duration=seconds); await state.set_state(AdminContestFlow.winners); await c.answer('✅ Davomiylik tanlandi'); await c.message.answer('👑 G‘oliblar soni:')

@router.message(AdminContestFlow.duration)
async def contest_duration(m: Message, state: FSMContext):
    from app.utils.text import parse_duration
    try:
        seconds = parse_duration(m.text)
    except ValueError:
        return await m.answer('❌ Format xato. Masalan: <code>2 soat</code>.')
    if not 60 <= seconds <= 31 * 86400:
        return await m.answer('❌ 1 daqiqadan 31 kungacha kiriting.')
    await state.update_data(duration=seconds)
    await state.set_state(AdminContestFlow.winners)
    await m.answer('👑 G‘oliblar soni:')


@router.message(AdminContestFlow.winners)
async def contest_winners(m: Message, state: FSMContext):
    try:
        winners = parse_positive_int(m.text)
    except ValueError:
        return await m.answer('❌ Musbat son kiriting.')
    await state.update_data(winners=winners)
    await state.set_state(AdminContestFlow.image)
    await m.answer('🖼 Rasm yuboring yoki <code>SKIP</code>:')


@router.message(AdminContestFlow.image)
async def contest_create(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    now = datetime.now(timezone.utc)
    image = m.photo[-1].file_id if m.photo else None
    async with SessionLocal() as s:
        c = Contest(
            title=data['title'], description=data['description'], prize=data['prize'], image_file_id=image,
            starts_at=now, ends_at=now + timedelta(seconds=int(data['duration'])),
            winners_count=int(data['winners']), active=True,
        )
        s.add(c)
        await s.flush()
        await write(s, m.from_user.id, 'CONTEST_CREATE', str(c.id), f'duration={data["duration"]}')
        await s.commit()
    await state.clear()
    await m.answer(f'✅ Konkurs <code>#{c.id}</code> yaratildi va hozir foydalanuvchilarga ko‘rinadi.')


@router.callback_query(F.data.startswith('a:cv:'))
async def contest_view(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    cid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        row = await s.get(Contest, cid)
    if not row:
        return await c.answer('Topilmadi', show_alert=True)
    kb = [[InlineKeyboardButton(text='✏️ Tahrirlash', callback_data=f'a:cedit:{cid}')],
          [InlineKeyboardButton(text='⏸ Pause', callback_data=f'a:cp:{cid}'), InlineKeyboardButton(text='▶️ Resume', callback_data=f'a:cr:{cid}')],
          [InlineKeyboardButton(text='🏁 Tugatish', callback_data=f'a:cf:{cid}'), InlineKeyboardButton(text='🗑 Butunlay o‘chirish', callback_data=f'a:cd:{cid}')],
          [InlineKeyboardButton(text='↩️ Orqaga', callback_data='a:contest')]]
    await c.answer()
    await c.message.answer(f'<blockquote><b>🏆 {escape(row.title)}</b></blockquote>🎁 {escape(row.prize)}\n⏳ {local_dt(row.starts_at, settings.timezone)} → {local_dt(row.ends_at, settings.timezone)}\n⌛ {human_duration(max(0,int((row.ends_at-row.starts_at).total_seconds())))}\n👑 {row.winners_count}\n🟢 {row.active}', reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith('a:cedit:'))
async def contest_edit(c: CallbackQuery):
    if not is_admin(c.from_user.id): return await deny(c)
    cid=int(c.data.rsplit(':',1)[1])
    kb=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='🏷 Nomi',callback_data=f'a:ce:title:{cid}'),InlineKeyboardButton(text='📝 Tavsif',callback_data=f'a:ce:description:{cid}')],
        [InlineKeyboardButton(text='🎁 Sovrin',callback_data=f'a:ce:prize:{cid}'),InlineKeyboardButton(text='⏳ Davomiylik',callback_data=f'a:ce:duration:{cid}')],
        [InlineKeyboardButton(text='👑 G‘oliblar',callback_data=f'a:ce:winners:{cid}'),InlineKeyboardButton(text='🖼 Rasm',callback_data=f'a:ce:image:{cid}')],
        [InlineKeyboardButton(text='↩️ Orqaga',callback_data=f'a:cv:{cid}')],
    ])
    await c.answer(); await c.message.answer('<blockquote><b>✏️ Konkursni tahrirlash</b></blockquote>O‘zgartirmoqchi bo‘lgan maydonni tanlang:',reply_markup=kb)


@router.callback_query(F.data.startswith('a:cp:'))
async def contest_pause(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    cid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        x = await s.get(Contest, cid, with_for_update=True)
        if not x:
            return await c.answer('Topilmadi', show_alert=True)
        x.active = False
        await write(s, c.from_user.id, 'CONTEST_PAUSE', str(cid))
        await s.commit()
    await c.answer('⏸ Konkurs to‘xtatildi')


@router.callback_query(F.data.startswith('a:cr:'))
async def contest_resume(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    cid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        x = await s.get(Contest, cid, with_for_update=True)
        if not x:
            return await c.answer('Topilmadi', show_alert=True)
        now = datetime.now(timezone.utc)
        x.active = True
        x.starts_at = now
        x.ends_at = max(x.ends_at, now + timedelta(minutes=1))
        await write(s, c.from_user.id, 'CONTEST_RESUME', str(cid))
        await s.commit()
    await c.answer('▶️ Konkurs davom etmoqda')


@router.callback_query(F.data.startswith('a:cf:'))
async def contest_finish(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    cid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        row = await s.get(Contest, cid, with_for_update=True)
        if not row:
            return await c.answer('Topilmadi', show_alert=True)
        row.ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        out = await finalize_expired(s, cid)
        await write(s, c.from_user.id, 'CONTEST_FINISH', str(cid))
        await s.commit()
    await c.answer('🏁 Konkurs tugatildi', show_alert=True)


@router.callback_query(F.data.startswith('a:cd:'))
async def contest_delete(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    cid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        await s.execute(delete(ContestWinner).where(ContestWinner.contest_id == cid))
        await s.execute(delete(ContestInvite).where(ContestInvite.contest_id == cid))
        await s.execute(delete(ContestParticipant).where(ContestParticipant.contest_id == cid))
        await s.execute(delete(Contest).where(Contest.id == cid))
        await write(s, c.from_user.id, 'CONTEST_DELETE_HARD', str(cid))
        await s.commit()
    await c.answer('🗑 Konkurs butunlay o‘chirildi', show_alert=True)


@router.callback_query(F.data == 'a:channels')
async def channels(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(RequiredChannel).order_by(RequiredChannel.sort_order, RequiredChannel.id))).scalars())
    kb = [[InlineKeyboardButton(text=f'{"🟢" if x.active else "🔴"} {x.title}', callback_data=f'a:ch:{x.id}')] for x in rows]
    kb.append([InlineKeyboardButton(text='➕ Kanal qo‘shish', callback_data='a:chadd')])
    await c.answer()
    await c.message.answer('<blockquote><b>📢 Majburiy kanallar</b></blockquote>', reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data == 'a:chadd')
async def channel_add(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminChannelFlow.channel)
    await c.answer()
    await c.message.answer('📢 Kanal username yoki ID:')


@router.message(AdminChannelFlow.channel)
async def channel_1(m: Message, state: FSMContext):
    await state.update_data(channel=clip(m.text, 255))
    await state.set_state(AdminChannelFlow.title)
    await m.answer('🏷 Kanal nomi:')


@router.message(AdminChannelFlow.title)
async def channel_2(m: Message, state: FSMContext):
    await state.update_data(title=clip(m.text, 255))
    await state.set_state(AdminChannelFlow.url)
    await m.answer('🔗 Join URL:')


@router.message(AdminChannelFlow.url)
async def channel_3(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    async with SessionLocal() as s:
        s.add(RequiredChannel(channel=data['channel'], title=data['title'], join_url=clip(m.text, 500), active=True, sort_order=0))
        await write(s, m.from_user.id, 'CHANNEL_ADD', data['channel'])
        await s.commit()
    await state.clear()
    await m.answer('✅ Kanal qo‘shildi.')


@router.callback_query(F.data.startswith('a:ch:'))
async def channel_view(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    cid = int(c.data.rsplit(':', 1)[1])
    await c.answer()
    await c.message.answer('📢 Kanal boshqaruvi:', reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='🟢/🔴 Active', callback_data=f'a:cht:{cid}')],
        [InlineKeyboardButton(text='🗑 O‘chirish', callback_data=f'a:chd:{cid}')],
        [InlineKeyboardButton(text='↩️ Orqaga', callback_data='a:channels')]
    ]))


@router.callback_query(F.data.startswith('a:cht:'))
async def channel_toggle(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    cid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        x = await s.get(RequiredChannel, cid, with_for_update=True)
        if not x:
            return await c.answer('Topilmadi', show_alert=True)
        x.active = not x.active
        await s.commit()
    await c.answer('✅ Yangilandi')


@router.callback_query(F.data.startswith('a:chd:'))
async def channel_delete(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    cid = int(c.data.rsplit(':', 1)[1])
    async with SessionLocal() as s:
        x = await s.get(RequiredChannel, cid)
        if not x:
            return await c.answer('Topilmadi', show_alert=True)
        await s.delete(x)
        await write(s, c.from_user.id, 'CHANNEL_DELETE', str(cid))
        await s.commit()
    await c.answer('🗑 Kanal o‘chirildi', show_alert=True)


@router.callback_query(F.data == 'a:referral')
async def referral_settings(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        bonus = await get_int(s, 'referral_bonus', 500)
    await c.answer()
    await c.message.answer(f'<blockquote><b>👥 Referral</b></blockquote>1-muvaffaqiyatli xarid bonusi: <b>{money(bonus)}</b>')


@router.callback_query(F.data == 'a:leaderboard')
async def contest_leaderboard(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        row = await s.scalar(select(Contest).where(Contest.active.is_(True)).order_by(desc(Contest.id)).limit(1))
        if not row:
            return await c.answer('Faol konkurs yo‘q', show_alert=True)
        parts = list((await s.execute(select(ContestParticipant).where(ContestParticipant.contest_id == row.id).order_by(desc(ContestParticipant.referral_count)).limit(20))).scalars())
    await c.answer()
    await c.message.answer('<blockquote><b>🏆 Leaderboard</b></blockquote>\n' + '\n'.join(f'{i}. <code>{p.user_id}</code> — {p.referral_count}' for i,p in enumerate(parts,1)))


@router.callback_query(F.data == 'a:announce')
async def announcement(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await c.answer('📣 Broadcast bo‘limidan foydalaning.', show_alert=True)



@router.callback_query(F.data == 'a:starsdel')
async def stars_delete_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminSettingFlow.value); await state.update_data(key='star_delete'); await c.answer(); await c.message.answer('🗑 O‘chiriladigan Stars paket <b>ID</b> raqamini yuboring:')

@router.callback_query(F.data == 'a:promodel')
async def promo_delete_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminSettingFlow.value); await state.update_data(key='promo_delete'); await c.answer(); await c.message.answer('🗑 O‘chiriladigan promo <b>ID</b> raqamini yuboring:')

@router.callback_query(F.data == 'a:chedit')
async def channel_edit_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminSettingFlow.value); await state.update_data(key='channel_edit_pick'); await c.answer(); await c.message.answer('✏️ Tahrirlanadigan kanal <b>ID</b> raqamini yuboring:')

@router.callback_query(F.data == 'a:chdelete')
async def channel_delete_menu(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminSettingFlow.value); await state.update_data(key='channel_delete'); await c.answer(); await c.message.answer('🗑 Butunlay o‘chiriladigan kanal <b>ID</b> raqamini yuboring:')

@router.callback_query(F.data.startswith('a:ce:'))
async def contest_edit_field(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    parts=c.data.split(':'); field=parts[2]; cid=int(parts[3])
    if field=='image':
        await state.set_state(AdminSettingFlow.value); await state.update_data(key=f'contest_edit:{field}:{cid}'); await c.answer(); await c.message.answer('🖼 Yangi rasmni yuboring:')
        return
    if field=='duration':
        kb=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text='1 soat',callback_data=f'a:cdur:{cid}:3600'),
            InlineKeyboardButton(text='2 soat',callback_data=f'a:cdur:{cid}:7200'),
            InlineKeyboardButton(text='6 soat',callback_data=f'a:cdur:{cid}:21600'),
        ],[
            InlineKeyboardButton(text='12 soat',callback_data=f'a:cdur:{cid}:43200'),
            InlineKeyboardButton(text='1 kun',callback_data=f'a:cdur:{cid}:86400'),
            InlineKeyboardButton(text='3 kun',callback_data=f'a:cdur:{cid}:259200'),
        ]])
        await state.set_state(AdminSettingFlow.value); await state.update_data(key=f'contest_edit:{field}:{cid}'); await c.answer(); await c.message.answer('⏳ Tezkor vaqtni tanlang yoki <code>2 soat 30 daqiqa</code> kabi yozing:', reply_markup=kb); return
    await state.set_state(AdminSettingFlow.value); await state.update_data(key=f'contest_edit:{field}:{cid}'); await c.answer(); await c.message.answer(f'✏️ <b>{field}</b> uchun yangi qiymatni yuboring:')

@router.callback_query(F.data.startswith('a:cdur:'))
async def contest_edit_duration_button(c: CallbackQuery):
    if not is_admin(c.from_user.id): return await deny(c)
    _,_,cid_s,sec_s=c.data.split(':'); cid=int(cid_s); seconds=int(sec_s)
    async with SessionLocal() as s:
        row=await s.get(Contest,cid,with_for_update=True)
        if not row: return await c.answer('Topilmadi',show_alert=True)
        now=datetime.now(timezone.utc)
        row.ends_at=now+timedelta(seconds=seconds)
        await write(s,c.from_user.id,'CONTEST_EDIT',f'{cid}:duration:{seconds}'); await s.commit()
    await c.answer('✅ Davomiylik yangilandi')

@router.message(AdminSettingFlow.value, F.photo)
async def setting_photo_value(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id): return
    data=await state.get_data(); key=str(data.get('key',''))
    if not key.startswith('contest_edit:image:'): return
    cid=int(key.split(':')[-1])
    async with SessionLocal() as s:
        row=await s.get(Contest,cid,with_for_update=True)
        if not row: return await m.answer('❌ Konkurs topilmadi.')
        row.image_file_id=m.photo[-1].file_id; await write(s,m.from_user.id,'CONTEST_EDIT',f'{cid}:image'); await s.commit()
    await state.clear(); await m.answer('✅ Konkurs rasmi yangilandi.')

@router.callback_query(F.data.startswith('a:contestdelete:'))
async def contest_delete_alias(c: CallbackQuery):
    return await contest_delete(c)


# ============================ SYSTEM: 15 ============================
@router.callback_query(F.data == 'a:finance')
async def finance(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        data = await summary(s, 1)
    await c.answer()
    await c.message.answer(f'<blockquote><b>💰 Finance</b></blockquote>💰 Sales: <b>{money(data["revenue"])}</b>\n↩️ Refunds: <b>{money(data["refunds"])}</b>\n📌 Net: <b>{money(data["net"])}</b>\n💳 Top-ups: <b>{money(data["topups"])}</b>')


@router.callback_query(F.data == 'a:analytics')
async def analytics(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        data = await summary(s, 7)
    await c.answer()
    await c.message.answer(f'<blockquote><b>📈 Analytics · 7 kun</b></blockquote>👥 Users: <b>{data["users"]}</b>\n📦 Orders: <b>{data["orders"]}</b>\n💰 Revenue: <b>{money(data["revenue"])}</b>')


@router.callback_query(F.data == 'a:risk')
async def risk(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = list((await s.execute(select(Payment).where(Payment.status == 'PENDING').order_by(desc(Payment.risk_score)).limit(15))).scalars())
    await c.answer()
    await c.message.answer('<blockquote><b>🛡 Risk Center</b></blockquote>\n' + '\n'.join(f'💳 {p.code} · {p.risk_level} {p.risk_score} · {money(p.amount)}' for p in rows) or 'Riskli payment yo‘q.')


@router.callback_query(F.data == 'a:support')
async def support(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        rows = await list_open(s, 15)
    await c.answer()
    kb=[[InlineKeyboardButton(text=f'🎫 {t.code} · {t.status}',callback_data=f'a:ticket:{t.id}')] for t in rows]; await c.message.answer('<blockquote><b>💬 Support</b></blockquote>Ticketni tanlang:',reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))



@router.callback_query(F.data.startswith('a:ticket:'))
async def admin_ticket_detail(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    tid=int(c.data.rsplit(':',1)[1])
    async with SessionLocal() as s:
        t=await s.get(Ticket,tid)
        if not t: return await c.answer('Topilmadi',show_alert=True)
        msgs=list((await s.execute(select(TicketMessage).where(TicketMessage.ticket_id==tid).order_by(TicketMessage.id).limit(30))).scalars())
    body='\n'.join(f'• <b>{escape(x.sender_role)}</b>: {escape(clip(x.body, 1200))}' for x in msgs)
    kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='💬 Javob yozish',callback_data=f'a:tr:{tid}'),InlineKeyboardButton(text='✅ Yopish',callback_data=f'a:tc:{tid}')]])
    await c.answer(); await c.message.answer(f'<blockquote><b>🎫 {escape(t.code)}</b></blockquote>📌 {escape(t.subject)}\n📍 {escape(t.status)}\n\n{body}',reply_markup=kb)

@router.callback_query(F.data.startswith('a:tr:'))
async def admin_ticket_reply_start(c: CallbackQuery,state: FSMContext):
    if not is_admin(c.from_user.id): return await deny(c)
    await state.set_state(AdminTicketFlow.reply); await state.update_data(ticket_id=int(c.data.rsplit(':',1)[1])); await c.answer(); await c.message.answer('💬 Javob matnini yuboring:')

@router.message(AdminTicketFlow.reply)
async def admin_ticket_reply_finish(m: Message,state: FSMContext,bot: Bot):
    if not is_admin(m.from_user.id): return
    d=await state.get_data()
    async with SessionLocal() as s:
        try:
            t=await ticket_reply(s,int(d['ticket_id']),m.from_user.id,'ADMIN',m.text or '')
            await s.commit()
        except Exception as e:
            await s.rollback(); return await m.answer(f'❌ {e}')
    await state.clear(); await m.answer('✅ Javob yuborildi.')
    try: await bot.send_message(t.user_id,f'💬 <b>{t.code}</b> bo‘yicha admin javobi:\n\n{clip(m.text,4000)}')
    except Exception: pass

@router.callback_query(F.data.startswith('a:tc:'))
async def admin_ticket_close(c: CallbackQuery, bot: Bot):
    if not is_admin(c.from_user.id): return await deny(c)
    tid=int(c.data.rsplit(':',1)[1])
    async with SessionLocal() as s:
        try:
            t=await ticket_close(s,tid); await write(s,c.from_user.id,'TICKET_CLOSE',t.code); await s.commit()
        except Exception as e:
            await s.rollback(); return await c.answer(str(e),show_alert=True)
    await c.answer('✅ Ticket yopildi');
    try: await bot.send_message(t.user_id,f'✅ <b>{t.code}</b> ticket yopildi.')
    except Exception: pass

@router.callback_query(F.data == 'a:maintenance')
async def maintenance(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s:
        cur = await get_bool(s, 'maintenance')
        await set_value(s, 'maintenance', '0' if cur else '1')
    await c.answer('🔒 Maintenance ON' if not cur else '🔓 Maintenance OFF', show_alert=True)


@router.callback_query(F.data == 'a:services')
async def services(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    services_list = ['STARS','GIFTS','TOPUP','CONTEST','PROMO','CASHBACK','SUPPORT','BROADCAST']
    async with SessionLocal() as s:
        states = [(x, await service_enabled(s, x)) for x in services_list]
    kb = [[InlineKeyboardButton(text=f'{"🟢" if on else "🔴"} {svc}', callback_data=f'a:sv:{svc}')] for svc,on in states]
    await c.answer()
    await c.message.answer('<blockquote><b>🔧 Xizmatlar</b></blockquote>', reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith('a:sv:'))
async def service_toggle(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    service = c.data.rsplit(':', 1)[1]
    async with SessionLocal() as s:
        state = await toggle_service(s, service)
        await s.commit()
    await c.answer(f'{service}: {"ON" if state else "OFF"}')


@router.callback_query(F.data == 'a:card')
async def card(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await state.set_state(AdminCardFlow.number)
    await c.answer()
    await c.message.answer('💳 Karta raqami:')


@router.message(AdminCardFlow.number)
async def card_number(m: Message, state: FSMContext):
    await state.update_data(number=clip(m.text, 64))
    await state.set_state(AdminCardFlow.owner)
    await m.answer('👤 Karta egasi:')


@router.message(AdminCardFlow.owner)
async def card_owner(m: Message, state: FSMContext):
    await state.update_data(owner=clip(m.text, 120))
    await state.set_state(AdminCardFlow.note)
    await m.answer('📝 To‘lov izohi:')


@router.message(AdminCardFlow.note)
async def card_save(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    async with SessionLocal() as s:
        for key,value in {'payment_card_number':data['number'],'payment_card_owner':data['owner'],'payment_note':clip(m.text,500)}.items():
            row=await s.get(SystemSetting,key)
            if row: row.value=value
            else: s.add(SystemSetting(key=key,value=value))
        await write(s,m.from_user.id,'PAYMENT_CARD_UPDATE')
        await s.commit()
    await state.clear()
    await m.answer('✅ Karta ma’lumotlari saqlandi.')


@router.callback_query(F.data == 'a:paygroup')
async def paygroup(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s: current=await get(s,'payment_chat_id','')
    await state.set_state(AdminSettingFlow.value)
    await state.update_data(key='payment_chat_id')
    await c.answer()
    await c.message.answer(f'💬 Hozirgi: <code>{current or "—"}</code>\nYangi chat ID:')


@router.callback_query(F.data == 'a:roles')
async def roles(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s: rows=list((await s.execute(select(AdminRole).order_by(AdminRole.id))).scalars())
    await c.answer()
    await c.message.answer('<blockquote><b>👮 Admin roles</b></blockquote>\n' + '\n'.join(f'<code>{r.user_id}</code> · {r.role} · {"ON" if r.active else "OFF"}' for r in rows) or 'Role ACL hozircha ADMIN_IDS bilan boshqariladi.')


@router.callback_query(F.data == 'a:audit')
async def audit(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    async with SessionLocal() as s: rows=list((await s.execute(select(AuditLog).order_by(desc(AuditLog.id)).limit(25))).scalars())
    await c.answer()
    await c.message.answer('<blockquote><b>📜 Audit</b></blockquote>\n' + '\n'.join(f'• {r.created_at:%m-%d %H:%M} · {r.actor_id} · {r.action} · {r.target or ""}' for r in rows) or 'Audit bo‘sh.')


@router.callback_query(F.data == 'a:cache')
async def cache(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await c.answer()
    await c.message.answer('🧹 Redis/Valkey: FSM, cache, lock, rate-limit va dedupe. Business state PostgreSQL’da.')


@router.callback_query(F.data == 'a:health')
async def health(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await c.answer()
    await c.message.answer('🩺 /health — process\n/ready — PostgreSQL + Redis\nWebhook — FastAPI route')


@router.callback_query(F.data == 'a:dbstats')
async def dbstats(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    models=[('users',User),('orders',Order),('payments',Payment),('gifts',Gift),('star_packages',StarPackage),('contests',Contest),('tickets',Ticket)]
    async with SessionLocal() as s: vals={name:int(await s.scalar(select(func.count()).select_from(model)) or 0) for name,model in models}
    await c.answer()
    await c.message.answer('<blockquote><b>🗄 DB stats</b></blockquote>\n' + '\n'.join(f'• {k}: <b>{v}</b>' for k,v in vals.items()))


@router.callback_query(F.data == 'a:security')
async def security(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    await c.answer()
    await c.message.answer('<blockquote><b>🔐 Security</b></blockquote>✅ Row locks\n✅ Idempotency\n✅ Receipt hash\n✅ Rate limit\n✅ Audit log\n✅ Manual fulfillment')


@router.callback_query(F.data == 'a:settings')
async def settings_view(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        return await deny(c)
    keys=('stars_price','min_stars','max_stars','min_topup','max_topup','referral_bonus','cashback_percent','payment_chat_id','maintenance')
    async with SessionLocal() as s: vals={k:await get(s,k,'—') for k in keys}
    await c.answer()
    await c.message.answer('<blockquote><b>⚙️ System settings</b></blockquote>\n' + '\n'.join(f'• {k}: <b>{v}</b>' for k,v in vals.items()))

# -------- Explicit contest action selectors for the 4x15 admin menu --------
async def _contest_action_picker(c: CallbackQuery, action: str, title: str):
    if not is_admin(c.from_user.id): return await deny(c)
    async with SessionLocal() as s:
        rows=list((await s.execute(select(Contest).order_by(desc(Contest.id)).limit(20))).scalars())
    if not rows: return await c.answer('🏆 Konkurslar hali mavjud emas.',show_alert=True)
    cb={'edit':'a:cedit','pause':'a:cp','resume':'a:cr','finish':'a:cf','delete':'a:cd'}[action]
    kb=[[InlineKeyboardButton(text=f'{"🟢" if x.active else "🔴"} #{x.id} · {x.title}',callback_data=f'{cb}:{x.id}')] for x in rows]
    kb.append([InlineKeyboardButton(text='↩️ Orqaga',callback_data='adm:menu:marketing')])
    await c.answer(); await c.message.answer(f'<blockquote><b>{title}</b></blockquote>Kerakli konkursni tanlang:',reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@router.callback_query(F.data=='a:contestedit')
async def contest_edit_menu(c: CallbackQuery): return await _contest_action_picker(c,'edit','✏️ Konkursni tahrirlash')
@router.callback_query(F.data=='a:contestpause')
async def contest_pause_menu(c: CallbackQuery): return await _contest_action_picker(c,'pause','⏸ Konkursni to‘xtatish')
@router.callback_query(F.data=='a:contestresume')
async def contest_resume_menu(c: CallbackQuery): return await _contest_action_picker(c,'resume','▶️ Konkursni davom ettirish')
@router.callback_query(F.data=='a:contestfinish')
async def contest_finish_menu(c: CallbackQuery): return await _contest_action_picker(c,'finish','🏁 Konkursni tugatish')
@router.callback_query(F.data=='a:contestdelete')
async def contest_delete_menu(c: CallbackQuery): return await _contest_action_picker(c,'delete','🗑 Konkursni butunlay o‘chirish')
