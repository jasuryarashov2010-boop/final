from io import BytesIO
from PIL import Image,ImageDraw,ImageFont
from aiogram.types import BufferedInputFile
from app.utils.text import money

def make_receipt(order,bot_name='STAR MARKET'):
    img=Image.new('RGB',(1000,1350),'#F4F8F5'); d=ImageDraw.Draw(img)
    try: font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',34); bold=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',48)
    except: font=bold=None
    y=70; d.text((70,y),bot_name,font=bold,fill='#163A2A'); y+=90
    d.text((70,y),'✅ BUYURTMA MUVAFFAQIYATLI BAJARILDI',font=font,fill='#1D6A46'); y+=80
    for label,value in [('Order ID',order.code),('Xizmat',order.service),('Miqdor',str(order.quantity)),('Kimga',order.target),('Narx',money(order.total)),('Status','COMPLETED')]:
        d.text((70,y),f'{label}: {value}',font=font,fill='#1D2722'); y+=65
    d.line((70,y,930,y),fill='#A9BDB2',width=3); y+=60
    d.text((70,y),'Ishonch bildirganingiz uchun rahmat! 🤍',font=font,fill='#1D6A46')
    bio=BytesIO(); img.save(bio,format='PNG'); bio.seek(0); return BufferedInputFile(bio.getvalue(),filename=f'{order.code}.png')
