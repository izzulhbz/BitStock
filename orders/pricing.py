"""Money and delivery-date rules (pure functions, no database).

Amounts are Decimal and rounded once, to cents, with ROUND_HALF_UP.
"""
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.conf import settings

from .enums import DeliveryMethod

CENT = Decimal("0.01")
SGT = ZoneInfo("Asia/Singapore")


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def gst_rate() -> Decimal:
    return Decimal(str(settings.ORDERS_GST_RATE))


def gst_on(amount: Decimal) -> Decimal:
    return money(amount * gst_rate())


def with_gst(amount: Decimal) -> Decimal:
    return money(amount * (1 + gst_rate()))


def add_working_days(start: date, days: int) -> date:
    d = start
    while days > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:  # Monday to Friday
            days -= 1
    return d


def promised_date(method: str | None, paid_at: datetime) -> date | None:
    """BR-04: Next day = next working day if paid by 14:00 SGT (else one more);
    Three day = three working days; One week = seven calendar days."""
    if not method:
        return None
    local = paid_at.astimezone(SGT)
    day = local.date()
    if method == DeliveryMethod.NEXT_DAY:
        late = local.hour >= settings.ORDERS_NEXT_DAY_CUTOFF_HOUR or day.weekday() >= 5
        return add_working_days(day, 2 if late else 1)
    if method == DeliveryMethod.THREE_DAY:
        return add_working_days(day, 3)
    return day + timedelta(days=7)
