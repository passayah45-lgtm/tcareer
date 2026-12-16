"""Indicative English lesson prices. No checkout, settlement or provider calls."""
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext
from django.conf import settings
from django.utils import timezone
from .models import ExchangeRate

UNITS = {"USD": Decimal(".01"), "GNF": Decimal("1")}


def lesson_rate(now=None):
    now = now or timezone.now()
    # Only the guarded loopback settings define this illustrative, non-market rate.
    if getattr(settings, "CLASSROOM_LOCAL", False) and getattr(settings, "LESSON_DEMO_USD_GNF", None):
        return (Decimal(settings.LESSON_DEMO_USD_GNF), "Local demonstration", settings.LESSON_DEMO_RATE_DATE)
    row = ExchangeRate.objects.filter(from_currency_id="USD", to_currency_id="GNF",
        source__in=getattr(settings, "LESSON_APPROVED_FX_SOURCES", ())).first()
    if row and row.rate.is_finite() and row.rate > 0 and now-timedelta(hours=24) <= row.fetched_at <= now:
        return (row.rate, row.source, row.fetched_at.isoformat())
    return None


def equivalent(amount, original, target, rate):
    if original not in UNITS or target not in UNITS or not isinstance(amount, Decimal) or not amount.is_finite() or amount < 0:
        raise ValueError("Unsupported lesson price")
    quote = dict(currency=target, amount=None, source=None, as_of=None)
    with localcontext() as ctx:
        ctx.prec = 40
        if original == target or not amount:
            value = amount
        elif rate and rate[0].is_finite() and rate[0] > 0:
            unit, quote["source"], quote["as_of"] = rate
            value = amount * unit if original == "USD" else amount / unit
        else:
            return quote
        quote["amount"] = format(value.quantize(UNITS[target], rounding=ROUND_HALF_UP), "f")
    return quote

