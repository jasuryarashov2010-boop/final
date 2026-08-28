from app.utils.text import money
from html import escape

def home(u,tier):
    return f'''<blockquote><b>✨ ENG TEZKOR VA ISHONCHLI XIZMATLAR</b></blockquote>
👋 <b>{escape(u.first_name or "Do‘st")}</b>, xush kelibsiz!

🆔 ID: <code>{u.id}</code>
💰 Balans: <b>{money(u.balance)}</b>
🎁 Cashback: <b>{money(u.cashback)}</b>
👥 Referral: <b>{tier['referrals']}</b>
💎 Status: <b>{u.loyalty_tier}</b>

<b>Kerakli xizmatni tanlang 👇</b>'''

def stars_intro(mn,mx,rate):
    return f'''<blockquote><b>⭐ Qancha Stars olasiz?</b></blockquote>
⚡️ <b>Tezkor xizmat</b>
✅ <b>Qo‘lda va nazorat ostida bajariladi</b>
📌 Min: <b>{mn}</b> Stars
📌 Max: <b>{mx}</b> Stars
💰 1 Stars: <b>{money(rate)}</b>

<b>Kerakli miqdorni tanlang 👇</b>'''

def gifts_intro(rate):
    return f'''<blockquote><b>🎁 Qanday Gift olmoqchisiz?</b></blockquote>
✨ Barcha giftlar <b>Stars narxi</b> asosida avtomatik hisoblanadi.
💰 Hozirgi kurs: <b>{money(rate)}</b> / Stars

<b>Giftni tanlang 👇</b>'''

def subscription_text(channels):
    body='''<blockquote><b>🔐 Kirishni tasdiqlash</b></blockquote>Botdan foydalanish uchun quyidagi kanallarga obuna bo‘ling:
'''
    return body+'\n'.join(f'📢 <b>{c.title}</b>' for c in channels)+'\n\n✅ Obunadan keyin tekshirish tugmasini bosing.'
