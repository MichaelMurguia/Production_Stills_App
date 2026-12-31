"""What Stripe knows about a subscription, and the way to its own pages.

Every price, card and date on the account page is read here, from Stripe.
Nothing about a card is stored; what we keep is Stripe's word for the
subscription and when it tries the card again, so a failed payment shows on
the page even while Stripe is not answering.
"""
from __future__ import annotations

import datetime as dt
import time

import stripe

from . import db, settings

FAILED = ("past_due", "unpaid")
_CACHE_FOR = 60
_seen: dict[str, tuple[float, dict]] = {}
_prices: dict[str, tuple[float, str]] = {}


def get(obj, *path, default=None):
    """Walk Stripe objects or plain dicts; any gap is the default."""
    for key in path:
        if obj is None:
            return default
        if isinstance(key, int):
            obj = obj[key] if len(obj) > key else None
        elif isinstance(obj, dict):
            obj = obj.get(key)
        else:
            try:
                obj = obj[key]
            except (KeyError, TypeError):
                obj = getattr(obj, key, None)
    return default if obj is None else obj


def when(stamp) -> dt.datetime | None:
    return dt.datetime.utcfromtimestamp(int(stamp)) if stamp else None


def day(d: dt.datetime | None) -> str:
    """14 January 2027. strftime's no-padding flag differs by platform."""
    return f"{d.day} {d:%B %Y}" if d else ""


def money(price) -> str:
    cents, cur = get(price, "unit_amount"), get(price, "currency", default="usd")
    if cents is None:
        return ""
    amount = f"{cents / 100:.2f}".removesuffix(".00")
    return f"${amount}" if cur == "usd" else f"{amount} {cur.upper()}"


def list_price(price_id: str) -> str:
    """"$9.99" for a price id, or "" while Stripe is not answering."""
    if not (price_id and settings.STRIPE_SECRET_KEY):
        return ""
    hit = _prices.get(price_id)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    try:
        text = money(stripe.Price.retrieve(price_id))
    except stripe.StripeError:
        return hit[1] if hit else ""
    _prices[price_id] = (time.time(), text)
    return text


def _fetch(sub_id: str):
    return stripe.Subscription.retrieve(sub_id, expand=[
        "default_payment_method", "latest_invoice",
        "customer.invoice_settings.default_payment_method"])


def forget(sub_id: str) -> None:
    _seen.pop(sub_id, None)


def subscription(sub_id: str) -> dict | None:
    """The facts the account page shows, or None when Stripe will not say."""
    if not sub_id or not settings.STRIPE_SECRET_KEY:
        return None
    hit = _seen.get(sub_id)
    if hit and time.time() - hit[0] < _CACHE_FOR:
        return hit[1]
    try:
        sub = _fetch(sub_id)
    except stripe.StripeError as e:
        print(f"[billing] {sub_id}: {e}", flush=True)
        return None
    item = get(sub, "items", "data", 0)
    # The subscription's own card is the one Stripe charges.
    pm = (get(sub, "default_payment_method")
          or get(sub, "customer", "invoice_settings", "default_payment_method"))
    brand, last4 = get(pm, "card", "brand", default=""), get(pm, "card", "last4", default="")
    names = {"amex": "American Express", "jcb": "JCB", "unionpay": "UnionPay"}
    failed = get(sub, "status") in FAILED
    out = {
        "status": get(sub, "status", default=""),
        "price": money(get(item, "price")),
        # Newer Stripe versions keep the period on the item.
        "next": when(get(item, "current_period_end") or get(sub, "current_period_end")),
        "ends": when(get(sub, "cancel_at")),
        "trial_end": when(get(sub, "trial_end")),
        "card": f"{names.get(brand, brand.title())} ending {last4}" if last4 else "",
        "invoice": get(sub, "latest_invoice", "id", default="") if failed else "",
        "due": when(get(sub, "latest_invoice", "next_payment_attempt")) if failed else None,
    }
    _seen[sub_id] = (time.time(), out)
    return out


def note(purchase: db.Purchase, facts: dict) -> None:
    """Keep our copy in step with Stripe's. The caller commits."""
    purchase.stripe_status = facts["status"][:24]
    purchase.payment_due_at = facts["due"]


# ------------------------------------------------------- Stripe's own pages

_MARK = "screenboard-account-1"
_config: list[str] = []


def _portal_config() -> str:
    """The portal with the card and the receipts and nothing else. Ending a
    subscription has its own page here, which offers the work first; Stripe's
    cannot. Made once in the Stripe account, then found again."""
    if _config:
        return _config[0]
    for c in stripe.billing_portal.Configuration.list(active=True, limit=100).data:
        if get(c, "metadata", "screenboard") == _MARK:
            _config.append(c.id)
            return c.id
    made = stripe.billing_portal.Configuration.create(
        business_profile={"headline": "Screenboard Studio"},
        features={"payment_method_update": {"enabled": True},
                  "invoice_history": {"enabled": True},
                  "customer_update": {"enabled": False},
                  "subscription_cancel": {"enabled": False},
                  "subscription_update": {"enabled": False}},
        metadata={"screenboard": _MARK},
        idempotency_key=_MARK)
    _config.append(made.id)
    return made.id


def portal(customer: str, card: bool, back: str) -> str:
    """A one-time address on Stripe: straight to the card, or the receipts."""
    args = dict(customer=customer, configuration=_portal_config(), return_url=back)
    if card:
        args["flow_data"] = {
            "type": "payment_method_update",
            "after_completion": {"type": "redirect", "redirect": {"return_url": back}}}
    return stripe.billing_portal.Session.create(**args).url


def use_new_card(sub_id: str) -> None:
    """The portal puts a new card on the CUSTOMER. Checkout put the first one
    on the SUBSCRIPTION, and that one wins, so without this the old card would
    go on being charged. A payment that already failed is tried again at once:
    Stripe may have no attempts left of its own."""
    forget(sub_id)
    sub = _fetch(sub_id)
    new = get(sub, "customer", "invoice_settings", "default_payment_method", "id")
    old = get(sub, "default_payment_method", "id")
    if not new or new == old:
        return
    stripe.Subscription.modify(sub_id, default_payment_method=new)
    invoice = get(sub, "latest_invoice", "id")
    if get(sub, "status") in FAILED and invoice:
        try:
            stripe.Invoice.pay(invoice, payment_method=new,
                               idempotency_key=f"{invoice}-{new}")
        except stripe.StripeError as e:   # declined too; the page says so
            print(f"[billing] {invoice} still unpaid: {e}", flush=True)
    forget(sub_id)
