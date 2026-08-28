from __future__ import annotations
from datetime import datetime,timezone,timedelta
from html import escape
from aiogram import Router,F,Bot
from aiogram.filters import Command
from aiogram.types import Message,CallbackQuery,InlineKeyboardMarkup,InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy import select,desc,func
from app.config import settings
from app.db import *
from app.keyboards import main_menu,back,stars_grid,gifts_grid,delivery_kb,confirm
from app.states import *
from app.handlers.common import guard
from app.services.users import get_or_create,order_count,referral_count
from app.services.settings import service_enabled,get_int,get
from app.services.pricing import stars_rate,promo_discount,promo_bonus
from app.services.checkout import make_stars_quote,make_gift_quote,create_order_from_quote
from app.services.orders import list_orders,transition
from app.services.payments import receipt_digest,create_payment
from app.services.contest import active as active_contest,join as contest_join,leaderboard as contest_leader,register_invite
from app.services.referrals import stats
from app.services.tickets import create as create_ticket
from app.services.loyalty import cashback_percent_for
from app.utils.text import *
from app.ui.messages import stars_intro,gifts_intro,home
router=Router(name='user')

def err(e):
    return {'INVALID_NUMBER':'❌ Iltimos, faqat musbat son kiriting.','INVALID_QUANTITY':'❌ Miqdor ruxsat etilgan diapazondan tashqarida.','INVALID_USERNAME':'❌ Username noto‘g‘ri. Masalan: <code>@example_user</code>','INSUFFICIENT_BALANCE':'❌ Balansingiz yetarli emas.','QUOTE_INVALID':'❌ Buyurtma sessiyasi tugagan. Qaytadan urinib ko‘ring.','SERVICE_DISABLED':'🔧 Bu xizmat hozircha o‘chirilgan.','PROMO_NOT_FOUND':'❌ Promo-kod topilmadi.','PROMO_EXPIRED':'⏰ Promo-kod muddati tugagan.','PROMO_NOT_STARTED':'⏳ Promo-kod hali boshlanmagan.','PROMO_PER_USER_LIMIT':'❌ Bu promo-kod uchun sizning limitingiz tugagan.','PROMO_MAX_USES':'❌ Promo limiti tugagan.','GIFT_NOT_FOUND':'❌ Gift topilmadi.','CONTEST_NOT_ACTIVE':'❌ Konkurs hozir faol emas.','PROMO_INVALID':'❌ Promo-kod sozlamalari noto‘g‘ri yoki yaroqsiz.','PROMO_SERVICE':'❌ Bu promo-kod bu xizmatga mos emas.','PROMO_PRODUCT':'❌ Bu promo-kod ushbu mahsulotga tegishli emas.','PROMO_MIN_ORDER':'❌ Buyurtma summasi promo uchun yetarli emas.'}.get(str(e),'❌ Amalni bajarib bo‘lmadi.')

@router.message(Command('start'))
async def start(m:Message,bot:Bot,state:FSMContext):
    await state.clear(); ref_contest=None; ref_user=None
    arg=(m.text or '').split(maxsplit=1)[1] if len((m.text or '').split(maxsplit=1))==2 else ''
    if arg.startswith('c') and '_r' in arg:
        try: cid=int(arg.split('_r')[0][1:]); ref_user=int(arg.split('_r')[1]); ref_contest=cid
        except: pass
    elif arg.startswith('ref_'):
        try: ref_user=int(arg[4:])
        except: pass
    async with SessionLocal() as s:
        user,created=await get_or_create(s,m.from_user,ref_user)
        if ref_contest and created and ref_user:
            try: await register_invite(s,ref_contest,ref_user,m.from_user.id); await s.commit()
            except Exception: await s.rollback()
        rc=await referral_count(s,user.id)
        contest_ref={'referrals':rc}
    ok,_=await __import__('app.subscription',fromlist=['is_subscribed']).is_subscribed(bot,user.id,force=True)
    if not ok and user.id not in settings.admin_id_set:
        async with SessionLocal() as s: channels=list((await s.execute(select(RequiredChannel).where(RequiredChannel.active.is_(True)).order_by(RequiredChannel.sort_order,RequiredChannel.id))).scalars())
        kb=[[InlineKeyboardButton(text=f'📢 {c.title}',url=c.join_url)] for c in channels]+[[InlineKeyboardButton(text='✅ Obunani tekshirish',callback_data='sub:check')]]
        await m.answer(__import__('app.ui.messages',fromlist=['subscription_text']).subscription_text(channels),reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)); return
    await m.answer(home(user,contest_ref),reply_markup=main_menu(user.id in settings.admin_id_set))

@router.message(F.text=='⭐️ Stars olish')
async def stars_menu(m:Message,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    async with SessionLocal() as s:
        if not await service_enabled(s,'STARS'): await m.answer('🔧 <b>Stars</b> xizmati vaqtincha o‘chirilgan.'); return
        rows=list((await s.execute(select(StarPackage).where(StarPackage.active.is_(True)).order_by(StarPackage.sort_order,StarPackage.quantity))).scalars()); rate=await stars_rate(s); mn=await get_int(s,'min_stars',settings.min_stars); mx=await get_int(s,'max_stars',settings.max_stars)
    await m.answer(stars_intro(mn,mx,rate),reply_markup=stars_grid(rows,lambda q:plain(rate*q)))

@router.callback_query(F.data.startswith('stars:pkg:'))
async def stars_pkg(c:CallbackQuery,state:FSMContext,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    try: pid=int(c.data.rsplit(':',1)[1])
    except: return await c.answer('❌ Paket xatosi',show_alert=True)
    async with SessionLocal() as s:
        p=await s.get(StarPackage,pid)
        rate=await stars_rate(s) if p else 0
    if not p or not p.active:return await c.answer('❌ Paket mavjud emas.',show_alert=True)
    await state.clear(); await state.update_data(quantity=p.quantity); await state.set_state(StarsFlow.target); await c.answer('⭐ Paket tanlandi')
    await c.message.answer(f'<blockquote><b>⭐ {p.quantity} Stars</b></blockquote>💰 <b>{plain(rate*p.quantity)}</b>\n\n👤 Kimga yuboramiz?\n<code>@username</code>',reply_markup=back())

@router.callback_query(F.data=='stars:custom')
async def stars_custom(c:CallbackQuery,state:FSMContext,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    async with SessionLocal() as s:
        mn=await get_int(s,'min_stars',settings.min_stars)
        mx=await get_int(s,'max_stars',settings.max_stars)
    await state.clear(); await state.set_state(StarsFlow.quantity); await c.answer(); await c.message.answer(f'<blockquote><b>✍️ Boshqa miqdor</b></blockquote>⭐ Min: <b>{mn}</b>\n⭐ Max: <b>{mx}</b>\n\nMasalan: <code>735</code>',reply_markup=back())

@router.message(StarsFlow.quantity)
async def stars_qty(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    try: q=parse_positive_int(m.text)
    except ValueError: return await m.answer('❌ Faqat musbat butun son kiriting. Masalan: <code>500</code>')
    async with SessionLocal() as s:
        mn=await get_int(s,'min_stars',settings.min_stars)
        mx=await get_int(s,'max_stars',settings.max_stars)
    if not mn<=q<=mx:return await m.answer(f'❌ Miqdor <b>{mn}</b> dan <b>{mx}</b> gacha bo‘lishi kerak.')
    await state.update_data(quantity=q); await state.set_state(StarsFlow.target); await m.answer(f'⭐ <b>{q}</b> Stars\n\n👤 Kimga yuboramiz? <code>@username</code> yuboring.',reply_markup=back())

@router.message(StarsFlow.target)
async def stars_target(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    target=normalize_username(m.text)
    if not valid_username(target): return await m.answer('❌ Username noto‘g‘ri. Masalan: <code>@example_user</code>')
    d=await state.get_data(); q=int(d['quantity'])
    async with SessionLocal() as s:
        try: quote=await make_stars_quote(s,m.from_user.id,q,target); await s.commit()
        except Exception as e: await s.rollback(); return await m.answer(err(e))
    await state.update_data(quote_id=quote.id); await state.set_state(StarsFlow.promo)
    await m.answer(f'<blockquote><b>⭐ Buyurtma</b></blockquote>⭐ Miqdor: <b>{q}</b>\n👤 Kimga: <b>{target}</b>\n💰 Narx: <b>{money(quote.total)}</b>\n\n🎟 Promo bo‘lsa kiriting, bo‘lmasa <code>YO‘Q</code>.',reply_markup=back())

@router.message(StarsFlow.promo)
async def stars_promo(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    d=await state.get_data(); code=None if (m.text or '').strip().upper() in {'YO‘Q','YOQ','SKIP'} else (m.text or '').strip()
    async with SessionLocal() as s:
        old=await s.get(Quote,d.get('quote_id'))
        if not old:return await state.clear()
        try: q=await make_stars_quote(s,m.from_user.id,old.quantity,old.target,code); await s.commit()
        except Exception as e: await s.rollback(); return await m.answer(err(e))
        user=await s.get(User,m.from_user.id)
    await state.clear(); await m.answer(f'<blockquote><b>📋 Buyurtma tafsilotlari</b></blockquote>⭐ <b>{q.quantity}</b> Stars\n👤 {q.target}\n💰 <b>{money(q.total)}</b>\n💳 Balans: <b>{money(user.balance)}</b>\n🎁 Cashback: +{money(q.cashback_estimate)}',reply_markup=confirm('order',q.id))

@router.message(F.text=='🎁 Gift olish')
async def gifts_menu(m:Message,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    async with SessionLocal() as s:
        if not await service_enabled(s,'GIFTS'): return await m.answer('🔧 <b>Gift</b> xizmati vaqtincha o‘chirilgan.')
        rows=list((await s.execute(select(Gift).where(Gift.active.is_(True)).order_by(Gift.sort_order,Gift.id).limit(12))).scalars()); total=int(await s.scalar(select(func.count()).select_from(Gift).where(Gift.active.is_(True))) or 0); rate=await stars_rate(s)
    await m.answer(gifts_intro(rate),reply_markup=gifts_grid(rows,lambda sv:plain(sv*rate),0,max(1,(total+11)//12)))

async def render_gifts(c,mode='all',page=0,query=None):
    async with SessionLocal() as s:
        q=select(Gift).where(Gift.active.is_(True))
        if mode=='popular': q=q.where(Gift.popular.is_(True))
        elif mode=='new': q=q.where(Gift.is_new.is_(True))
        elif query: q=q.where(Gift.name.ilike(f'%{query}%'))
        total=int(await s.scalar(select(func.count()).select_from(q.subquery())) or 0); pages=max(1,(total+11)//12); page=max(0,min(page,pages-1)); rows=list((await s.execute(q.order_by(Gift.sort_order,Gift.id).offset(page*12).limit(12))).scalars()); rate=await stars_rate(s)
    await c.message.edit_reply_markup(reply_markup=gifts_grid(rows,lambda sv:plain(sv*rate),page,pages,mode,query or ''))

@router.callback_query(F.data.startswith('gift:page:'))
async def gift_page(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    parts=c.data.split(':'); page=int(parts[2]); mode=parts[3] if len(parts)>3 else 'all'; query=':'.join(parts[4:]) if len(parts)>4 else None; await render_gifts(c,mode,page,query); await c.answer()
@router.callback_query(F.data=='gift:popular')
async def gift_pop(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    await render_gifts(c,'popular',0); await c.answer('🔥')
@router.callback_query(F.data=='gift:new')
async def gift_new(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    await render_gifts(c,'new',0); await c.answer('🆕')
@router.callback_query(F.data=='gift:search')
async def gift_search(c:CallbackQuery,state:FSMContext,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    await state.set_state(GiftFlow.search); await c.answer(); await c.message.answer('🔎 Gift nomini yozing:',reply_markup=back())
@router.message(GiftFlow.search)
async def gift_search_query(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    q=(m.text or '').strip()[:40]
    if not q:return await m.answer('❌ Qidiruv so‘zi kiriting.')
    await state.clear(); async_dummy=None
    async with SessionLocal() as s:
        rows=list((await s.execute(select(Gift).where(Gift.active.is_(True),Gift.name.ilike(f'%{q}%')).order_by(Gift.sort_order,Gift.id).limit(12))).scalars()); rate=await stars_rate(s); total=int(await s.scalar(select(func.count()).select_from(Gift).where(Gift.active.is_(True),Gift.name.ilike(f'%{q}%'))) or 0)
    await m.answer(f'🔎 <b>{q}</b> · {total} ta natija',reply_markup=gifts_grid(rows,lambda sv:plain(sv*rate),0,max(1,(total+11)//12),'search',q))
@router.callback_query(F.data.startswith('gift:item:'))
async def gift_item(c:CallbackQuery,state:FSMContext,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    gid=int(c.data.rsplit(':',1)[1])
    async with SessionLocal() as s:
        g=await s.get(Gift,gid)
        rate=await stars_rate(s) if g else 0
    if not g or not g.active:return await c.answer('❌ Gift mavjud emas.',show_alert=True)
    await state.clear(); await state.update_data(gift_id=g.id,gift_name=g.name); await state.set_state(GiftFlow.target); await c.answer('🎁 Tanlandi')
    await c.message.answer(f'<blockquote><b>{escape(g.emoji)} {escape(g.name)}</b></blockquote>⭐ Qiymati: <b>{g.stars_value} Stars</b>\n💰 Narxi: <b>{plain(g.stars_value*rate)}</b>\n\n👤 Kimga yuboramiz? <code>@username</code>',reply_markup=back())
@router.message(GiftFlow.target)
async def gift_target(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    target=normalize_username(m.text)
    if not valid_username(target): return await m.answer('❌ Username noto‘g‘ri.')
    await state.update_data(target=target); await state.set_state(GiftFlow.delivery); await m.answer('🎁 Qanday yuborilsin?',reply_markup=delivery_kb())
@router.callback_query(F.data.startswith('gift:delivery:'))
async def gift_delivery(c:CallbackQuery,state:FSMContext,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    mode=c.data.rsplit(':',1)[1]; await state.update_data(delivery=mode); await state.set_state(GiftFlow.comment); await c.answer('✅ Tanlandi'); await c.message.answer('📝 Giftga izoh yozing yoki <code>YO‘Q</code> deb yuboring.',reply_markup=back())
@router.message(GiftFlow.comment)
async def gift_comment(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    comment=None if (m.text or '').strip().upper() in {'YO‘Q','YOQ','SKIP'} else clip(m.text,500); await state.update_data(comment=comment); await state.set_state(GiftFlow.promo); await m.answer('🎟 Promo-kod bo‘lsa kiriting, bo‘lmasa <code>YO‘Q</code>.',reply_markup=back())
@router.message(GiftFlow.promo)
async def gift_promo(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    d=await state.get_data(); code=None if (m.text or '').strip().upper() in {'YO‘Q','YOQ','SKIP'} else (m.text or '').strip()
    async with SessionLocal() as s:
        try: q=await make_gift_quote(s,m.from_user.id,d['gift_id'],d['target'],d.get('delivery'),d.get('comment'),code); await s.commit(); user=await s.get(User,m.from_user.id)
        except Exception as e: await s.rollback(); return await m.answer(err(e))
    await state.clear(); await m.answer(f'<blockquote><b>📋 Gift buyurtmasi</b></blockquote>🎁 <b>{q.product_name_snapshot}</b>\n👤 {q.target}\n🕶 {q.delivery_mode}\n📝 {q.comment or "Izohsiz"}\n💰 <b>{money(q.total)}</b>\n💳 Balans: <b>{money(user.balance)}</b>',reply_markup=confirm('order',q.id))
@router.callback_query(F.data.startswith('order:confirm:'))
async def order_confirm(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    qid=c.data.rsplit(':',1)[1]
    async with SessionLocal() as s:
        try: o=await create_order_from_quote(s,c.from_user.id,qid); await s.commit()
        except Exception as e: await s.rollback(); return await c.answer(err(e),show_alert=True)
    await c.answer('✅ Buyurtma qabul qilindi')
    await c.message.answer(f'<blockquote><b>✅ Buyurtma qabul qilindi</b></blockquote>🧾 <code>{o.code}</code>\n⏳ Buyurtma admin tomonidan qo‘lda bajariladi.\n🔔 Tayyor bo‘lganda xabar beramiz.')
@router.callback_query(F.data.startswith('order:cancel:'))
async def order_cancel(c:CallbackQuery,state:FSMContext): await state.clear(); await c.answer('❌ Bekor qilindi'); await c.message.answer('❌ Buyurtma bekor qilindi.')

@router.message(F.text=='💳 Hisob to‘ldirish')
async def topup(m:Message,bot:Bot,state:FSMContext):
    if not await guard(m,bot,m.from_user.id): return
    async with SessionLocal() as s:
        if not await service_enabled(s,'TOPUP'): return await m.answer('🔧 Top-up vaqtincha o‘chirilgan.')
        mn=await get_int(s,'min_topup',settings.min_topup); mx=await get_int(s,'max_topup',settings.max_topup); card=await get(s,'payment_card_number',''); owner=await get(s,'payment_card_owner',''); note=await get(s,'payment_note',"To'lov")
    await state.clear(); await state.set_state(TopupFlow.amount); await m.answer(f'<blockquote><b>💳 Hisob to‘ldirish</b></blockquote>📌 Min: <b>{money(mn)}</b>\n📌 Max: <b>{money(mx)}</b>\n\n💳 Karta: <code>{card}</code>\n👤 Egasi: <b>{owner}</b>\n📝 {note}\n\nTo‘ldirmoqchi bo‘lgan summani yuboring.',reply_markup=back())
@router.message(TopupFlow.amount)
async def topup_amount(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    try:
        amount=parse_positive_int(m.text)
    except ValueError:
        return await m.answer('❌ Summani butun musbat son ko‘rinishida kiriting. Masalan: <code>100000</code>')
    async with SessionLocal() as s:
        mn=await get_int(s,'min_topup',settings.min_topup)
        mx=await get_int(s,'max_topup',settings.max_topup)
    if not mn<=amount<=mx:
        return await m.answer(f'❌ Summa <b>{money(mn)}</b> – <b>{money(mx)}</b> oralig‘ida bo‘lishi kerak.')
    await state.update_data(amount=amount)
    await state.set_state(TopupFlow.promo)
    await m.answer(f'<blockquote><b>🎟 Promo-kod</b></blockquote>💰 To‘lov: <b>{money(amount)}</b>\nPromo-kod bo‘lsa yuboring, bo‘lmasa <code>YO‘Q</code> deb yozing.', reply_markup=back())

@router.message(TopupFlow.promo)
async def topup_promo(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    d=await state.get_data(); amount=int(d['amount'])
    raw=(m.text or '').strip()
    code=None if raw.upper() in {'YO‘Q','YOQ','SKIP','NONE'} else raw.upper()
    bonus=0; promo_label='—'
    if code:
        async with SessionLocal() as s:
            try:
                b,promo,status=await promo_bonus(s,m.from_user.id,code,amount,'TOPUP')
            except Exception as e:
                await s.rollback(); return await m.answer(err(e))
        if status!='OK': return await m.answer(err('PROMO_'+status))
        bonus=int(b); promo_label=code
    await state.update_data(promo_code=code,promo_bonus=bonus,promo_label=promo_label)
    await state.set_state(TopupFlow.receipt)
    await m.answer(f'<blockquote><b>📸 Chek yuborish</b></blockquote>💰 To‘lov: <b>{money(amount)}</b>\n🎁 Promo bonus: <b>+{money(bonus)}</b>\n🎟 Kod: <b>{promo_label}</b>\n\nIltimos, bank ilovangizdan olingan chek rasmini yuboring. <b>Soxta yoki tahrirlangan chek qabul qilinmaydi.</b>', reply_markup=back())

@router.message(TopupFlow.receipt,F.photo)
async def receipt(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    d=await state.get_data(); amount=int(d['amount']); photo=m.photo[-1]
    try:
        f=await bot.get_file(photo.file_id)
        import io
        out=io.BytesIO()
        await bot.download_file(f.file_path,out)
        content=out.getvalue()
        if not content: raise ValueError('EMPTY_RECEIPT')
        digest=receipt_digest(content)
    except Exception:
        return await m.answer('❌ Chekni yuklashda xatolik. Rasmni qayta yuboring.')
    async with SessionLocal() as s:
        try:
            p=await create_payment(s,m.from_user.id,amount,photo.file_id,m.message_id,digest,promo_code=d.get('promo_code'),promo_bonus=d.get('promo_bonus',0))
            await s.commit()
        except Exception:
            await s.rollback(); return await m.answer('❌ Chek allaqachon yuborilgan yoki server xatoligi yuz berdi.')
    await state.clear()
    await m.answer(f'<blockquote><b>✅ To‘lov cheki qabul qilindi</b></blockquote>🧾 <code>{p.code}</code>\n💰 Summa: <b>{money(p.amount)}</b>\n🎁 Bonus: <b>+{money(p.promo_bonus)}</b>\n🛡 Risk: <b>{p.risk_level}</b>\n\nAdmin tekshiruvdan so‘ng balansingiz avtomatik yangilanadi.')
    for aid in settings.admin_id_set:
        try:
            await bot.send_photo(aid,photo.file_id,caption=f'💳 <b>Yangi to‘lov</b>\n🧾 <code>{p.code}</code>\n👤 <code>{m.from_user.id}</code>\n💰 <b>{money(amount)}</b>\n🎁 Bonus: <b>+{money(p.promo_bonus)}</b>\n🛡 <b>{p.risk_level} · {p.risk_score}</b>',reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='✅ Tekshirish',callback_data=f'a:pay:{p.id}')]]))
        except Exception: pass

@router.message(TopupFlow.receipt)
async def receipt_nonphoto(m:Message):
    await m.answer('📸 Iltimos, chekni <b>rasm</b> sifatida yuboring.')

@router.message(F.text=='👤 Profilim')
async def profile(m:Message,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    async with SessionLocal() as s:
        u=await s.get(User,m.from_user.id); rc=await referral_count(s,u.id); oc=await order_count(s,u.id)
    await m.answer(f'<blockquote><b>👤 Shaxsiy kabinet</b></blockquote>🆔 ID: <code>{u.id}</code>\n👤 Username: <b>{u.username or "—"}</b>\n💰 Balans: <b>{money(u.balance)}</b>\n🎁 Cashback: <b>{money(u.cashback)}</b>\n👥 Referral: <b>{rc}</b>\n💎 Loyalty: <b>{u.loyalty_tier}</b>\n📦 Buyurtmalar: <b>{oc}</b>\n📅 Ro‘yxatdan o‘tgan: <b>{u.created_at:%Y-%m-%d %H:%M}</b>',reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='💰 Hisobim',callback_data='profile:balance'),InlineKeyboardButton(text='📦 Buyurtmalarim',callback_data='profile:orders')],[InlineKeyboardButton(text='🎁 Cashback',callback_data='profile:cashback'),InlineKeyboardButton(text='👥 Referral',callback_data='profile:referral')],[InlineKeyboardButton(text='↩️ Bosh menyu',callback_data='nav:home')]]))
@router.callback_query(F.data=='profile:balance')
async def profile_balance(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id):return
    async with SessionLocal() as s:u=await s.get(User,c.from_user.id)
    await c.answer(); await c.message.answer(f'<blockquote><b>💰 Hisobim</b></blockquote>💵 Asosiy balans: <b>{money(u.balance)}</b>\n🎁 Cashback: <b>{money(u.cashback)}</b>')
@router.message(F.text=='📦 Buyurtmalarim')
async def orders_msg(m:Message,bot:Bot):
    if not await guard(m,bot,m.from_user.id):return
    async with SessionLocal() as s: rows=await list_orders(s,m.from_user.id,15)
    if not rows:return await m.answer('📦 Hozircha buyurtmalar yo‘q.')
    kb=[[InlineKeyboardButton(text=f'{"✅" if o.status=="COMPLETED" else "🔄"} {o.code} · {money(o.total)}',callback_data=f'order:view:{o.id}')] for o in rows]
    await m.answer('<blockquote><b>📦 Buyurtmalarim</b></blockquote>Buyurtmani tanlang:',reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
@router.callback_query(F.data=='profile:orders')
async def profile_orders(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    async with SessionLocal() as s: rows=await list_orders(s,c.from_user.id,15)
    await c.answer()
    if not rows: return await c.message.answer('📦 <b>Buyurtmalarim</b>\nHozircha buyurtmalar yo‘q.')
    kb=[[InlineKeyboardButton(text=f'{"✅" if o.status=="COMPLETED" else "🔄"} {o.code} · {money(o.total)}',callback_data=f'order:view:{o.id}')] for o in rows]
    await c.message.answer('<blockquote><b>📦 Buyurtmalarim</b></blockquote>Buyurtmani tanlang:',reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
@router.callback_query(F.data.startswith('order:view:'))
async def order_view(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id):return
    oid=int(c.data.rsplit(':',1)[1])
    async with SessionLocal() as s:o=await s.get(Order,oid)
    if not o or o.user_id!=c.from_user.id:return await c.answer('❌ Topilmadi',show_alert=True)
    await c.answer(); await c.message.answer(f'<blockquote><b>🧾 {o.code}</b></blockquote>⭐/🎁 {o.service}\n🔢 Miqdor: <b>{o.quantity}</b>\n🎯 Kimga: <b>{o.target}</b>\n💰 Summa: <b>{money(o.total)}</b>\n📌 Status: <b>{o.status}</b>\n🕒 {o.created_at:%Y-%m-%d %H:%M}')
@router.callback_query(F.data=='profile:cashback')
async def profile_cashback(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id):return
    async with SessionLocal() as s:u=await s.get(User,c.from_user.id)
    await c.answer(); await c.message.answer(f'<blockquote><b>🎁 Cashback</b></blockquote>💰 Mavjud cashback: <b>{money(u.cashback)}</b>\n📈 Loyalty: <b>{u.loyalty_tier}</b>')
@router.message(F.text=='🎁 Cashback')
async def cashback_msg(m:Message,bot:Bot):
    if not await guard(m,bot,m.from_user.id):return
    async with SessionLocal() as s:u=await s.get(User,m.from_user.id)
    await m.answer(f'<blockquote><b>🎁 Cashback</b></blockquote>Mavjud: <b>{money(u.cashback)}</b>')
@router.message(F.text=='👥 Referral')
async def referral_msg(m:Message,bot:Bot):
    if not await guard(m,bot,m.from_user.id):return
    async with SessionLocal() as s: count,total=await stats(s,m.from_user.id)
    me=await bot.get_me(); link=f'https://t.me/{me.username}?start=ref_{m.from_user.id}'
    await m.answer(f'<blockquote><b>👥 Referral</b></blockquote>👥 Takliflar: <b>{count}</b>\n💰 Daromad: <b>{money(total)}</b>\n\n🔗 <code>{link}</code>')

@router.message(F.text=='🏆 Konkurs')
async def contest_menu(m:Message,bot:Bot):
    if not await guard(m,bot,m.from_user.id):return
    async with SessionLocal() as s:c=await active_contest(s)
    if not c:return await m.answer('<blockquote><b>🏆 Konkurs</b></blockquote>Hozircha faol konkurs yo‘q.\nTez orada yangi konkurs bo‘ladi!')
    me=await bot.get_me(); link=f'https://t.me/{me.username}?start=c{c.id}_r{m.from_user.id}'
    kb=[[InlineKeyboardButton(text='🏆 Ishtirok etish',callback_data=f'contest:join:{c.id}')],[InlineKeyboardButton(text='👥 Ishtirokchilar',callback_data=f'contest:leader:{c.id}')]]
    text=f'<blockquote><b>🏆 {escape(c.title)}</b></blockquote>🎁 Sovrin: <b>{escape(c.prize)}</b>\n\n{escape(c.description)}\n\n⏳ Tugash: <b>{local_dt(c.ends_at, settings.timezone)}</b>\n👑 G‘oliblar: <b>{c.winners_count}</b>\n\n🔗 <b>Sizning referral linkingiz:</b>\n<code>{escape(link)}</code>'
    if c.image_file_id: await m.answer_photo(c.image_file_id,caption=text,reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    else: await m.answer(text,reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
@router.callback_query(F.data.startswith('contest:join:'))
async def contest_join_cb(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    cid=int(c.data.rsplit(':',1)[1])
    async with SessionLocal() as s:
        try:
            p,created=await contest_join(s,cid,c.from_user.id)
            await s.commit()
        except Exception as e:
            await s.rollback()
            return await c.answer(err(e),show_alert=True)
    await c.answer('✅ Konkursga qo‘shildingiz!' if created else 'ℹ️ Siz allaqachon ishtirokchisiz.',show_alert=True)
@router.callback_query(F.data.startswith('contest:leader:'))
async def contest_leader_cb(c:CallbackQuery,bot:Bot):
    if not await guard(c,bot,c.from_user.id): return
    cid=int(c.data.rsplit(':',1)[1])
    async with SessionLocal() as s:
        from sqlalchemy import outerjoin
        stmt=(select(ContestParticipant,User.username,User.first_name)
              .outerjoin(User,User.id==ContestParticipant.user_id)
              .where(ContestParticipant.contest_id==cid)
              .order_by(desc(ContestParticipant.referral_count),ContestParticipant.joined_at)
              .limit(15))
        rows=list((await s.execute(stmt)).all())
        lines=[]
        for i,(p,username,first_name) in enumerate(rows,1):
            name=('@'+username) if username else (first_name or str(p.user_id))
            lines.append(f'{i}. <b>{escape(name)}</b> — {p.referral_count}')
    await c.answer(); await c.message.answer(('<blockquote><b>👥 Konkurs ishtirokchilari</b></blockquote>\n'+'\n'.join(lines)) if lines else '<blockquote><b>👥 Konkurs ishtirokchilari</b></blockquote>Hali ishtirokchilar yo‘q.')
@router.message(F.text=='💬 Adminga xabar')
async def support_start(m:Message,bot:Bot,state:FSMContext):
    if not await guard(m,bot,m.from_user.id):return
    await state.set_state(TicketFlow.subject); await m.answer('<blockquote><b>💬 Support</b></blockquote>Muammo mavzusini yozing:',reply_markup=back())
@router.message(TicketFlow.subject)
async def ticket_subject(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    await state.update_data(subject=clip(m.text or 'Murojaat',255)); await state.set_state(TicketFlow.body); await m.answer('📝 Murojaatingizni batafsil yozing.')
@router.message(TicketFlow.body)
async def ticket_body(m:Message,state:FSMContext,bot:Bot):
    if not await guard(m,bot,m.from_user.id): return
    d=await state.get_data()
    async with SessionLocal() as s:
        t=await create_ticket(s,m.from_user.id,d.get('subject','Murojaat'),m.text or ''); await s.commit()
    await state.clear(); await m.answer(f'✅ Ticket yaratildi: <code>{t.code}</code>\nAdmin javobini kuting.')

@router.message(F.text=='🎟 Promo-kod')
async def promo_user(m:Message,bot:Bot):
    if not await guard(m,bot,m.from_user.id):return
    await m.answer('<blockquote><b>🎟 Promo-kod</b></blockquote>Promo-kod xarid jarayonida kiritiladi. ⭐ Stars yoki 🎁 Gift tanlab, checkout vaqtida kodni yuboring.')
@router.message(F.text=='ℹ️ Yordam')
async def help_msg(m:Message,bot:Bot):
    await m.answer('<blockquote><b>ℹ️ Yordam</b></blockquote>⭐ Stars — paket yoki custom miqdor tanlang.\n🎁 Gifts — gift, qabul qiluvchi va yuborish turini tanlang.\n💳 Hisob — summa va chek yuboring.\n📦 Buyurtmalar — holatni ko‘ring.\n💬 Support — ticket oching.')
