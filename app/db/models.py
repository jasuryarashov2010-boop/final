from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base

class User(Base):
    __tablename__='users'
    id: Mapped[int]=mapped_column(BigInteger, primary_key=True)
    username: Mapped[str|None]=mapped_column(String(64), index=True)
    first_name: Mapped[str|None]=mapped_column(String(255))
    last_name: Mapped[str|None]=mapped_column(String(255))
    balance: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    cashback: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    loyalty_points: Mapped[int]=mapped_column(Integer, default=0, nullable=False)
    loyalty_tier: Mapped[str]=mapped_column(String(20), default='BRONZE', nullable=False)
    blocked: Mapped[bool]=mapped_column(Boolean, default=False, nullable=False)
    trusted: Mapped[bool]=mapped_column(Boolean, default=False, nullable=False)
    notifications_enabled: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_active_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class SystemSetting(Base):
    __tablename__='system_settings'
    key: Mapped[str]=mapped_column(String(80), primary_key=True)
    value: Mapped[str]=mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class ProductSetting(Base):
    __tablename__='product_settings'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    service: Mapped[str]=mapped_column(String(20), unique=True, nullable=False)
    enabled: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)

class RequiredChannel(Base):
    __tablename__='required_channels'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    channel: Mapped[str]=mapped_column(String(255), unique=True, nullable=False)
    title: Mapped[str]=mapped_column(String(255), nullable=False)
    join_url: Mapped[str]=mapped_column(String(500), nullable=False)
    active: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int]=mapped_column(Integer, default=0, nullable=False)

class StarPackage(Base):
    __tablename__='star_packages'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    quantity: Mapped[int]=mapped_column(Integer, nullable=False)
    active: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)
    popular: Mapped[bool]=mapped_column(Boolean, default=False, nullable=False)
    featured: Mapped[bool]=mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int]=mapped_column(Integer, default=0, nullable=False)
    __table_args__=(UniqueConstraint('quantity', name='uq_star_package_qty'), Index('ix_star_packages_catalog','active','sort_order'))

class Gift(Base):
    __tablename__='gifts'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    name: Mapped[str]=mapped_column(String(120), nullable=False)
    emoji: Mapped[str]=mapped_column(String(16), nullable=False)
    stars_value: Mapped[int]=mapped_column(Integer, nullable=False)
    category: Mapped[str]=mapped_column(String(40), default='GENERAL', nullable=False)
    active: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)
    popular: Mapped[bool]=mapped_column(Boolean, default=False, nullable=False)
    is_new: Mapped[bool]=mapped_column(Boolean, default=False, nullable=False)
    featured: Mapped[bool]=mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int]=mapped_column(Integer, default=0, nullable=False)
    __table_args__=(Index('ix_gifts_catalog','active','sort_order'),)

class Quote(Base):
    __tablename__='quotes'
    id: Mapped[str]=mapped_column(String(48), primary_key=True)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), index=True, nullable=False)
    service: Mapped[str]=mapped_column(String(20), nullable=False)
    product_id: Mapped[int|None]=mapped_column(Integer)
    product_name_snapshot: Mapped[str|None]=mapped_column(String(120))
    quantity: Mapped[int]=mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    subtotal: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    discount: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    cashback_estimate: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    total: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    promo_code: Mapped[str|None]=mapped_column(String(50))
    target: Mapped[str|None]=mapped_column(String(64))
    delivery_mode: Mapped[str|None]=mapped_column(String(20))
    comment: Mapped[str|None]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), nullable=False)
    stars_rate_snapshot: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    used_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    __table_args__=(Index('ix_quotes_user_expires','user_id','expires_at'),)

class Order(Base):
    __tablename__='orders'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    code: Mapped[str]=mapped_column(String(40), unique=True, index=True, nullable=False)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), index=True, nullable=False)
    service: Mapped[str]=mapped_column(String(20), nullable=False)
    product_id: Mapped[int|None]=mapped_column(Integer)
    product_name_snapshot: Mapped[str|None]=mapped_column(String(120))
    quantity: Mapped[int]=mapped_column(Integer, nullable=False)
    target: Mapped[str]=mapped_column(String(64), nullable=False)
    delivery_mode: Mapped[str|None]=mapped_column(String(20))
    comment: Mapped[str|None]=mapped_column(Text)
    unit_price: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    subtotal: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    discount: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    total: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    cashback_awarded: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    promo_code: Mapped[str|None]=mapped_column(String(50))
    stars_rate_snapshot: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    status: Mapped[str]=mapped_column(String(20), default='PENDING', index=True, nullable=False)
    assigned_admin_id: Mapped[int|None]=mapped_column(BigInteger)
    admin_note: Mapped[str|None]=mapped_column(Text)
    idempotency_key: Mapped[str]=mapped_column(String(80), unique=True, nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    __table_args__=(Index('ix_orders_user_created','user_id','created_at'), Index('ix_orders_status_created','status','created_at'))

class OrderEvent(Base):
    __tablename__='order_events'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    order_id: Mapped[int]=mapped_column(ForeignKey('orders.id'), index=True, nullable=False)
    actor_id: Mapped[int|None]=mapped_column(BigInteger)
    event_type: Mapped[str]=mapped_column(String(40), nullable=False)
    status_from: Mapped[str|None]=mapped_column(String(20))
    status_to: Mapped[str|None]=mapped_column(String(20))
    note: Mapped[str|None]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class Payment(Base):
    __tablename__='payments'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    code: Mapped[str]=mapped_column(String(50), unique=True, index=True, nullable=False)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), index=True, nullable=False)
    amount: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    status: Mapped[str]=mapped_column(String(20), default='PENDING', index=True, nullable=False)
    receipt_file_id: Mapped[str]=mapped_column(String(255), nullable=False)
    receipt_hash: Mapped[str|None]=mapped_column(String(128), index=True)
    ocr_text: Mapped[str|None]=mapped_column(Text)
    ocr_amount: Mapped[Decimal|None]=mapped_column(Numeric(18,2))
    ocr_confidence: Mapped[Decimal|None]=mapped_column(Numeric(5,2))
    risk_score: Mapped[int]=mapped_column(Integer, default=0, nullable=False)
    risk_level: Mapped[str]=mapped_column(String(10), default='LOW', nullable=False)
    source_message_id: Mapped[int]=mapped_column(BigInteger, nullable=False)
    idempotency_key: Mapped[str]=mapped_column(String(100), unique=True, nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    reviewed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[int|None]=mapped_column(BigInteger)
    promo_code: Mapped[str|None]=mapped_column(String(50))
    promo_bonus: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    __table_args__=(UniqueConstraint('user_id','source_message_id',name='uq_payment_source'), Index('ix_payment_hash_status','receipt_hash','status'))

class PaymentEvent(Base):
    __tablename__='payment_events'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    payment_id: Mapped[int]=mapped_column(ForeignKey('payments.id'), index=True, nullable=False)
    actor_id: Mapped[int|None]=mapped_column(BigInteger)
    event_type: Mapped[str]=mapped_column(String(40), nullable=False)
    status_from: Mapped[str|None]=mapped_column(String(20))
    status_to: Mapped[str|None]=mapped_column(String(20))
    note: Mapped[str|None]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class BalanceLedger(Base):
    __tablename__='balance_ledger'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), index=True, nullable=False)
    entry_type: Mapped[str]=mapped_column(String(40), nullable=False)
    amount: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    balance_before: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    balance_after: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    reference: Mapped[str|None]=mapped_column(String(120))
    reason: Mapped[str]=mapped_column(Text, default='', nullable=False)
    idempotency_key: Mapped[str]=mapped_column(String(120), unique=True, nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class CashbackLedger(Base):
    __tablename__='cashback_ledger'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), index=True, nullable=False)
    entry_type: Mapped[str]=mapped_column(String(40), nullable=False)
    amount: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    balance_before: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    balance_after: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    reference: Mapped[str|None]=mapped_column(String(120))
    idempotency_key: Mapped[str]=mapped_column(String(120), unique=True, nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class PromoCode(Base):
    __tablename__='promo_codes'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    code: Mapped[str]=mapped_column(String(50), unique=True, index=True, nullable=False)
    discount_type: Mapped[str]=mapped_column(String(10), nullable=False)
    value: Mapped[Decimal]=mapped_column(Numeric(18,2), nullable=False)
    max_uses: Mapped[int]=mapped_column(Integer, default=1, nullable=False)
    uses: Mapped[int]=mapped_column(Integer, default=0, nullable=False)
    per_user_limit: Mapped[int]=mapped_column(Integer, default=1, nullable=False)
    min_order: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    max_discount: Mapped[Decimal|None]=mapped_column(Numeric(18,2))
    active: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)
    starts_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    service_type: Mapped[str|None]=mapped_column(String(20))
    product_id: Mapped[int|None]=mapped_column(Integer)

class PromoUse(Base):
    __tablename__='promo_uses'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    promo_id: Mapped[int]=mapped_column(ForeignKey('promo_codes.id'), nullable=False)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), nullable=False)
    order_id: Mapped[int|None]=mapped_column(ForeignKey('orders.id'))
    payment_id: Mapped[int|None]=mapped_column(ForeignKey('payments.id'))
    use_type: Mapped[str]=mapped_column(String(20), default='ORDER', nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__=(Index('ix_promouse_user_promo','user_id','promo_id'), Index('ix_promouse_payment','payment_id'))

class Referral(Base):
    __tablename__='referrals'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    referrer_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), nullable=False)
    referred_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), unique=True, nullable=False)
    source: Mapped[str]=mapped_column(String(30), default='start', nullable=False)
    reward_amount: Mapped[Decimal]=mapped_column(Numeric(18,2), default=0, nullable=False)
    rewarded_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class Contest(Base):
    __tablename__='contests'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    title: Mapped[str]=mapped_column(String(255), nullable=False)
    description: Mapped[str]=mapped_column(Text, nullable=False)
    prize: Mapped[str]=mapped_column(Text, nullable=False)
    image_file_id: Mapped[str|None]=mapped_column(String(255))
    starts_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), nullable=False)
    winners_count: Mapped[int]=mapped_column(Integer, default=1, nullable=False)
    active: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)
    finalized_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class ContestParticipant(Base):
    __tablename__='contest_participants'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    contest_id: Mapped[int]=mapped_column(ForeignKey('contests.id'), nullable=False)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), nullable=False)
    referral_count: Mapped[int]=mapped_column(Integer, default=0, nullable=False)
    joined_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__=(UniqueConstraint('contest_id','user_id',name='uq_contest_participant'), Index('ix_contest_rank','contest_id','referral_count'))

class ContestInvite(Base):
    __tablename__='contest_invites'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    contest_id: Mapped[int]=mapped_column(ForeignKey('contests.id'), nullable=False)
    referrer_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), nullable=False)
    referred_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__=(UniqueConstraint('contest_id','referred_id',name='uq_contest_invited_user'),)

class ContestWinner(Base):
    __tablename__='contest_winners'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    contest_id: Mapped[int]=mapped_column(ForeignKey('contests.id'), nullable=False)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), nullable=False)
    rank: Mapped[int]=mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__=(UniqueConstraint('contest_id','user_id',name='uq_contest_winner'),)

class Ticket(Base):
    __tablename__='tickets'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    code: Mapped[str]=mapped_column(String(40), unique=True, index=True, nullable=False)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), nullable=False)
    subject: Mapped[str]=mapped_column(String(255), nullable=False)
    status: Mapped[str]=mapped_column(String(20), default='OPEN', index=True, nullable=False)
    priority: Mapped[str]=mapped_column(String(10), default='NORMAL', nullable=False)
    category: Mapped[str]=mapped_column(String(30), default='GENERAL', nullable=False)
    assigned_admin_id: Mapped[int|None]=mapped_column(BigInteger)
    last_sender_role: Mapped[str|None]=mapped_column(String(10))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class TicketMessage(Base):
    __tablename__='ticket_messages'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int]=mapped_column(ForeignKey('tickets.id'), index=True, nullable=False)
    sender_id: Mapped[int]=mapped_column(BigInteger, nullable=False)
    sender_role: Mapped[str]=mapped_column(String(10), nullable=False)
    body: Mapped[str]=mapped_column(Text, nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class AuditLog(Base):
    __tablename__='audit_logs'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int]=mapped_column(BigInteger, nullable=False)
    action: Mapped[str]=mapped_column(String(120), index=True, nullable=False)
    target: Mapped[str|None]=mapped_column(String(120))
    details: Mapped[str|None]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class NotificationLog(Base):
    __tablename__='notification_logs'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    user_id: Mapped[int]=mapped_column(BigInteger, ForeignKey('users.id'), index=True, nullable=False)
    event_key: Mapped[str]=mapped_column(String(160), unique=True, nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class BroadcastJob(Base):
    __tablename__='broadcast_jobs'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    admin_id: Mapped[int]=mapped_column(BigInteger, nullable=False)
    body: Mapped[str]=mapped_column(Text, nullable=False, default='')
    source_chat_id: Mapped[int|None]=mapped_column(BigInteger)
    source_message_id: Mapped[int|None]=mapped_column(BigInteger)
    status: Mapped[str]=mapped_column(String(20), default='PENDING', index=True, nullable=False)
    sent_count: Mapped[int]=mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int]=mapped_column(Integer, default=0, nullable=False)
    cursor_user_id: Mapped[int|None]=mapped_column(BigInteger)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class AdminRole(Base):
    __tablename__='admin_roles'
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    user_id: Mapped[int]=mapped_column(BigInteger, unique=True, nullable=False)
    role: Mapped[str]=mapped_column(String(30), nullable=False)
    active: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)
