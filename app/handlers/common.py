from __future__ import annotations
from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from app.config import settings
from app.db import SessionLocal, User, RequiredChannel
from app.subscription import is_subscribed
from app.ui.messages import home, subscription_text
from app.keyboards import main_menu
from app.services.users import get_or_create, referral_count
from app.services.settings import get_bool
from app.redis_client import get as redis_get, setex as redis_setex, delete as redis_delete

router=Router(name='common')

async def _answer(event,text,**kwargs):
    if isinstance(event,Message): return await event.answer(text,**kwargs)
    return await event.message.answer(text,**kwargs)

async def guard(event,bot,user_id):
    if user_id in settings.admin_id_set:
        return True
    blocked_cached=await redis_get(f'blocked:v43:{user_id}')
    if blocked_cached is None:
        async with SessionLocal() as s:
            user=await s.get(User,user_id)
            blocked=bool(user and user.blocked)
            maintenance=await get_bool(s,'maintenance',False)
        await redis_setex(f'blocked:v43:{user_id}',15,'1' if blocked else '0')
    else:
        blocked=blocked_cached=='1'
        async with SessionLocal() as s:
            maintenance=await get_bool(s,'maintenance',False)
    if blocked:
        if isinstance(event,CallbackQuery): await event.answer('🚫 Akkauntingiz bloklangan.',show_alert=True)
        else: await event.answer('<blockquote><b>🚫 Kirish cheklangan</b></blockquote>Akkauntingiz vaqtincha bloklangan.')
        return False
    if maintenance:
        if isinstance(event,CallbackQuery): await event.answer('🔧 Texnik ishlar olib borilmoqda.',show_alert=True)
        else: await event.answer('<blockquote><b>🔧 Texnik xizmat</b></blockquote>Botda vaqtincha texnik ishlar olib borilmoqda. Admin panel ishlashda davom etadi.')
        return False
    ok,missing=await is_subscribed(bot,user_id)
    if ok: return True
    kb=[[InlineKeyboardButton(text=f'📢 {c.title}',url=c.join_url)] for c in missing]
    kb.append([InlineKeyboardButton(text='✅ Obunani tekshirish',callback_data='sub:check')])
    if isinstance(event,Message): await event.answer(subscription_text(missing),reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    else: await event.answer('🔐 Avval majburiy kanallarga obuna bo‘ling.',show_alert=True)
    return False

@router.callback_query(lambda c: c.data=='sub:check')
async def sub_check(c:CallbackQuery,bot):
    ok,missing=await is_subscribed(bot,c.from_user.id,force=True)
    if not ok:
        kb=[[InlineKeyboardButton(text=f'📢 {x.title}',url=x.join_url)] for x in missing]
        kb.append([InlineKeyboardButton(text='🔄 Qayta tekshirish',callback_data='sub:check')])
        await c.answer('❌ Hali barcha kanallarga obuna bo‘lmagansiz.',show_alert=True)
        await c.message.answer(subscription_text(missing),reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
        return
    async with SessionLocal() as s:
        u=await s.get(User,c.from_user.id)
        if not u: u,_=await get_or_create(s,c.from_user)
        rc=await referral_count(s,u.id)
    await c.answer('✅ Obuna tasdiqlandi!')
    await c.message.answer(home(u,{'referrals':rc}),reply_markup=main_menu(True if u.id in settings.admin_id_set else False))

@router.callback_query(lambda c: c.data=='nav:home')
async def home_cb(c:CallbackQuery,bot):
    if not await guard(c,bot,c.from_user.id): return
    async with SessionLocal() as s:
        u=await s.get(User,c.from_user.id)
        rc=await referral_count(s,u.id) if u else 0
    await c.answer()
    if u: await c.message.answer(home(u,{'referrals':rc}),reply_markup=main_menu(c.from_user.id in settings.admin_id_set))

@router.message(lambda m: m.text=='🏠 Bosh menyu')
async def home_message(m:Message,bot):
    if await guard(m,bot,m.from_user.id):
        async with SessionLocal() as s:
            u=await s.get(User,m.from_user.id); rc=await referral_count(s,u.id) if u else 0
        await m.answer(home(u,{'referrals':rc}),reply_markup=main_menu(m.from_user.id in settings.admin_id_set))
