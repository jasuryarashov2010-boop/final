from __future__ import annotations
import re
from zoneinfo import ZoneInfo
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

Q=Decimal('0.01')
USERNAME_RE=re.compile(r'^@[A-Za-z][A-Za-z0-9_]{4,31}$')
INT_RE=re.compile(r'^\d+(?:[ _.,]\d{3})*$')
DURATION_TOKEN_RE=re.compile(
    r'(\d+)\s*(soniyalar?|seconds?|minutes?|hours?|days?|weeks?|soat|daqiqa|kun|hafta|'
    r'sec|sek|second|minute|hour|day|week|m|min|h|hr|d|w|daq|s)'
)
DURATION_UNIT={
    's':1,'sec':1,'sek':1,'soniya':1,'soniyalar':1,'second':1,'seconds':1,
    'm':60,'min':60,'minute':60,'minutes':60,'daqiqa':60,'daq':60,
    'h':3600,'hr':3600,'hour':3600,'hours':3600,'soat':3600,
    'd':86400,'day':86400,'days':86400,'kun':86400,
    'w':604800,'week':604800,'weeks':604800,'hafta':604800,
}

def D(v): return Decimal(str(v)).quantize(Q,rounding=ROUND_HALF_UP)
def money(v): return f'{D(v):,.2f}'.replace(',',' ')+' so‘m'
def plain(v): return f'{D(v):,.0f}'.replace(',',' ')+' so‘m'
def clip(v,n): return (v or '').strip()[:n]
def normalize_username(v):
    v=(v or '').strip().replace(' ','')
    return v if v.startswith('@') else '@'+v
def valid_username(v): return bool(USERNAME_RE.fullmatch(v or ''))

def parse_positive_int(text):
    raw=(text or '').strip().lower()
    raw=raw.replace('so‘m','').replace("so'm",'').replace('sum','').strip()
    if not INT_RE.fullmatch(raw): raise ValueError('INVALID_NUMBER')
    n=int(re.sub(r'[ _.,]','',raw))
    if n<=0: raise ValueError('INVALID_NUMBER')
    return n

def parse_duration(text):
    s=(text or '').strip().lower().replace('ё','е').replace(',', ' ')
    if not s: raise ValueError('INVALID_DURATION')
    matches=list(DURATION_TOKEN_RE.finditer(s))
    if not matches: raise ValueError('INVALID_DURATION')
    remainder=DURATION_TOKEN_RE.sub('',s).strip()
    if remainder: raise ValueError('INVALID_DURATION')
    total=sum(int(m.group(1))*DURATION_UNIT[m.group(2)] for m in matches)
    if total<=0: raise ValueError('INVALID_DURATION')
    return total

def human_duration(seconds):
    seconds=int(seconds)
    if seconds%604800==0:return f'{seconds//604800} hafta'
    if seconds%86400==0:return f'{seconds//86400} kun'
    if seconds%3600==0:return f'{seconds//3600} soat'
    mins,sec=divmod(seconds,60)
    if sec==0:return f'{mins} daqiqa'
    if mins:return f'{mins} daqiqa {sec} soniya'
    return f'{sec} soniya'

def local_dt(dt, tz_name='Asia/Tashkent'):
    if dt is None: return '—'
    if dt.tzinfo is None: dt=dt.replace(tzinfo=ZoneInfo('UTC'))
    return dt.astimezone(ZoneInfo(tz_name)).strftime('%Y-%m-%d %H:%M')
