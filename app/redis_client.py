from redis.asyncio import Redis
from app.config import settings
redis=Redis.from_url(settings.redis_url,decode_responses=True,socket_connect_timeout=3,socket_timeout=3)
async def ping():
    try: return bool(await redis.ping())
    except Exception: return False
async def close():
    try: await redis.aclose()
    except Exception: pass
async def get(key):
    try: return await redis.get(key)
    except Exception: return None
async def setex(key,seconds,value):
    try: await redis.set(key,value,ex=seconds)
    except Exception: pass
async def delete(key):
    try: await redis.delete(key)
    except Exception: pass
