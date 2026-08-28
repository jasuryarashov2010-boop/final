from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

def main_menu(admin=False):
    rows=[[KeyboardButton(text='🏆 Konkurs'),KeyboardButton(text='⭐️ Stars olish')],[KeyboardButton(text='🎁 Gift olish'),KeyboardButton(text='💳 Hisob to‘ldirish')],[KeyboardButton(text='👤 Profilim'),KeyboardButton(text='📦 Buyurtmalarim')],[KeyboardButton(text='🎁 Cashback'),KeyboardButton(text='👥 Referral')],[KeyboardButton(text='🎟 Promo-kod'),KeyboardButton(text='💬 Adminga xabar')],[KeyboardButton(text='ℹ️ Yordam')]]
    if admin: rows.append([KeyboardButton(text='🛠 Admin panel')])
    return ReplyKeyboardMarkup(keyboard=rows,resize_keyboard=True,input_field_placeholder='Bo‘limni tanlang…')

def kb_rows(rows): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t,callback_data=c) for t,c in r] for r in rows])
def back(): return kb_rows([[('↩️ Bosh menyu','nav:home')]])
def confirm(prefix,token): return kb_rows([[('✅ Tasdiqlash',f'{prefix}:confirm:{token}'),('❌ Bekor qilish',f'{prefix}:cancel:{token}')],[('↩️ Bosh menyu','nav:home')]])
def subscription(channels): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f'📢 {c.title}',url=c.join_url)] for c in channels]+[[InlineKeyboardButton(text='✅ Obunani tekshirish',callback_data='sub:check')]])
def stars_grid(items,price):
    b=InlineKeyboardBuilder();
    for p in items:
        badge=' 🔥' if p.popular else (' 💎' if p.featured else '')
        b.button(text=f'⭐ {p.quantity} · {price(p.quantity)}{badge}',callback_data=f'stars:pkg:{p.id}')
    b.adjust(2); b.row(InlineKeyboardButton(text='✍️ Boshqa miqdor',callback_data='stars:custom')); b.row(InlineKeyboardButton(text='↩️ Bosh menyu',callback_data='nav:home')); return b.as_markup()
def gifts_grid(items,price,page,pages,mode='all',query=''):
    b=InlineKeyboardBuilder()
    for g in items:
        badge=' 🔥' if g.popular else (' 🆕' if g.is_new else '')
        b.button(text=f'{g.emoji} {g.stars_value}⭐ · {price(g.stars_value)}{badge}',callback_data=f'gift:item:{g.id}')
    b.adjust(2)
    b.row(InlineKeyboardButton(text='🔎 Qidirish',callback_data='gift:search'),InlineKeyboardButton(text='🔥 Mashhur',callback_data='gift:popular'),InlineKeyboardButton(text='🆕 Yangi',callback_data='gift:new'))
    nav=[]
    if page>0: nav.append(InlineKeyboardButton(text='⬅️',callback_data=f'gift:page:{page-1}:{mode}:{query[:24]}'))
    if page<pages-1: nav.append(InlineKeyboardButton(text='➡️',callback_data=f'gift:page:{page+1}:{mode}:{query[:24]}'))
    if nav: b.row(*nav)
    b.row(InlineKeyboardButton(text='↩️ Bosh menyu',callback_data='nav:home')); return b.as_markup()
def delivery_kb(): return kb_rows([[('🕶 Anonim','gift:delivery:ANONYMOUS'),('👤 Profil bilan','gift:delivery:PROFILE')],[('↩️ Bosh menyu','nav:home')]])
def admin_home(): return kb_rows([[('🛍 Savdo','adm:menu:commerce'),('👥 Foydalanuvchilar','adm:menu:users')],[('📣 Marketing','adm:menu:marketing'),('⚙️ Tizim','adm:menu:system')],[('📊 Tezkor dashboard','adm:dashboard')]])
ADMIN_MENUS={
'commerce':['📊 Dashboard','📦 Buyurtmalar','💳 To‘lovlar','⭐ Stars','➕ Stars paket','🗑 Stars paket o‘chirish','🎁 Gifts','➕ Gift','🗑 Gift o‘chirish','💰 Stars narxi','🎟 Promo','➕ Promo','🎁 Cashback','💎 Loyalty','📏 Limitlar'],
'users':['🔎 CRM qidiruv','👤 User profili','➕ Balans','➖ Balans','🚫 Block','✅ Unblock','🟢 Trust','⚪ Untrust','📦 Pending orderlar','🔒 Claim order','✅ Complete order','↩️ Refund order','📝 Order note','🧾 Order history','📢 Broadcast'],
'marketing':['🏆 Contest','➕ Contest yaratish','✏️ Contest tahrirlash','⏸ Contest pause','▶️ Contest davom ettirish','🏁 Contest tugatish','🗑 Contest butunlay o‘chirish','📢 Kanallar','➕ Kanal qo‘shish','✏️ Kanal tahrirlash','🗑 Kanal o‘chirish','🎟 Promo ro‘yxati','👥 Referral sozlamalari','🏆 Leaderboard','📣 E’lonlar'],
'system':['💰 Finance','📈 Analytics','🛡 Risk Center','💬 Support','🔒 Maintenance','🔧 Services ON/OFF','💳 Payment card','💬 Payment group','👮 Roles','📜 Audit','🧹 Cache','🩺 Health','🗄 DB stats','🔐 Security','⚙️ System settings']}

def admin_menu(section):
    mapping={'commerce':'c','users':'u','marketing':'m','system':'s'}; prefix=mapping[section]
    b=InlineKeyboardBuilder()
    callbacks={
        'commerce':['a:dash','a:orders','a:payments','a:stars','a:starsadd','a:starsdel','a:gifts','a:giftadd','a:giftdel','a:price','a:promo','a:promoadd','a:cashback','a:loyalty','a:limits'],
        'users':['a:crm','a:userprofile','a:credit','a:debit','a:block','a:unblock','a:trust','a:untrust','a:pendingorders','a:claim','a:complete','a:refund','a:note','a:history','a:broadcast'],
        'marketing':['a:contest','a:contestadd','a:contestedit','a:contestpause','a:contestresume','a:contestfinish','a:contestdelete','a:channels','a:chadd','a:chedit','a:chdelete','a:promolist','a:referral','a:leaderboard','a:announce'],
        'system':['a:finance','a:analytics','a:risk','a:support','a:maintenance','a:services','a:card','a:paygroup','a:roles','a:audit','a:cache','a:health','a:dbstats','a:security','a:settings']}
    for t,cb in zip(ADMIN_MENUS[section],callbacks[section]): b.button(text=t,callback_data=cb)
    b.adjust(2); b.row(InlineKeyboardButton(text='↩️ Admin bosh sahifa',callback_data='a:panel')); return b.as_markup()
