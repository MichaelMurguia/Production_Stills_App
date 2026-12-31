"""The mails a customer gets without asking: what they bought, a payment
that failed, a trial about to end. Each says what happened, by when, and
where to go. Sign-in links live with the sign-in routes."""
from __future__ import annotations

import datetime as dt
import time

from sqlalchemy import select

from . import billing, db, mailer, settings

SIGN = "\n\nScreenboard Studio\nhelp@screenboardstudio.com"
_tried: dict[int, float] = {}   # purchase id -> when a reminder last failed


def _send(kind: str, to: str, subject: str, body: str) -> bool:
    if not mailer.configured() or not to:
        return False
    try:
        mailer.send(to, subject, body + SIGN)
        mailer.record(kind, to, "")
        return True
    except mailer.MailError as e:
        mailer.record(kind, to, str(e))
        print(f"[mail] {kind} failed: {e}", flush=True)
        return False


def bought_download(to: str, key: str) -> None:
    _send("license", to, "Your Screenboard Studio license",
          "Thank you. Screenboard Studio is yours.\n\n"
          f"Download it:\n{settings.BASE_URL}/download/{key}\n\n"
          f"Your license key:\n{key}\n\n"
          "Keep this email. The key still opens your download if you ever "
          "lose access to this address.\n\n"
          f"Older versions and how to install:\n{settings.BASE_URL}/account")


def payment_failed(purchase_id: int, invoice: str, card: str,
                   due: dt.datetime | None) -> None:
    """Once per failed invoice, however many times Stripe tells us."""
    with db.session() as s:
        p = s.get(db.Purchase, purchase_id)
        if not p or not p.payment_failed or p.failed_invoice == (invoice or "?"):
            return
        by = f"by {billing.day(due)}" if due else "now"
        if _send("payment failed", p.email, "Your last payment didn\u2019t go through",
                 f"{card or 'Your card'} was declined for your Screenboard "
                 f"Studio subscription.\n\nUpdate it {by} to keep your studio:\n"
                 f"{settings.BASE_URL}/account\n\n"
                 "Your studio is still open and your work is safe."):
            p.failed_invoice = invoice or "?"
            s.commit()


def remind_trials() -> int:
    """Two days before a trial ends, once. Trials that short to begin with
    are left alone: they were told the date this week."""
    if not mailer.configured():
        return 0
    now, sent = dt.datetime.utcnow(), 0
    with db.session() as s:
        for p in s.scalars(select(db.Purchase).where(
                db.Purchase.status == "PAID", db.Purchase.trial_kind != "",
                db.Purchase.trial_reminded == 0,
                db.Purchase.trial_ends_at > now,
                db.Purchase.trial_ends_at <= now + dt.timedelta(days=2))).all():
            if (p.trial_ends_at - p.created_at.replace(tzinfo=None)
                    <= dt.timedelta(days=2, hours=1)):
                continue
            if time.time() - _tried.get(p.id, 0) < 3600:
                continue
            on = billing.day(p.trial_ends_at)
            if p.trial_kind == "card":
                facts = billing.subscription(p.stripe_subscription_id)
                if not facts:       # never quote a price we did not just read
                    continue
                if facts["status"] != "trialing" or facts["ends"]:
                    continue
                body = (f"Your Screenboard Studio trial ends on {on}. That day "
                        f"your subscription starts: {facts['price']} a month, "
                        f"on {facts['card'] or 'your card'}. Your studio carries on "
                        "as it is.\n\nTo end it before then and pay nothing:\n"
                        f"{settings.BASE_URL}/account")
            else:
                price = billing.list_price(
                    settings.STRIPE_PRICE_CLOUD_BUSINESS if p.tier == "business"
                    else settings.STRIPE_PRICE_CLOUD_PERSONAL)
                cost = f" It costs {price} a month." if price else ""
                body = (f"Your Screenboard Studio trial ends on {on}, and your "
                        "studio closes then.\n\nSubscribe before that day and it "
                        f"carries on as it is, with all your work.{cost}\n"
                        f"{settings.BASE_URL}/account\n\n"
                        "If you do nothing, you won\u2019t be charged.")
            if _send("trial ending", p.email,
                     f"Your trial ends on {on}", body):
                p.trial_reminded = 1
                s.commit()
                sent += 1
            else:
                _tried[p.id] = time.time()
    return sent
