from __future__ import annotations
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore', case_sensitive=False)
    bot_token: str
    database_url: str
    redis_url: str
    webhook_base_url: str = ''
    webhook_secret: str = ''
    admin_ids: str = ''
    timezone: str = 'Asia/Tashkent'
    payment_chat_id: int | None = None
    payment_card_number: str = ''
    payment_card_owner: str = ''
    payment_note: str = "To'lov izohi"
    stars_price: int = 195
    min_stars: int = 50
    max_stars: int = 10000
    min_topup: int = 1000
    max_topup: int = 1_000_000
    referral_bonus: int = 500
    cashback_percent: int = 2
    welcome_bonus: int = 0
    database_pool_size: int = 3
    database_max_overflow: int = 2
    rate_limit_per_minute: int = 40

    @property
    def admin_id_set(self) -> set[int]:
        return {int(x.strip()) for x in self.admin_ids.split(',') if x.strip().lstrip('-').isdigit()}

    @property
    def normalized_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith('postgres://'):
            url = 'postgresql://' + url[len('postgres://'):]
        if url.startswith('postgresql://'):
            url = 'postgresql+asyncpg://' + url[len('postgresql://'):]
        return url

settings = Settings()
