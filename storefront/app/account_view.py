"""What the account page says, worked out from the rows and from Stripe.

The template only places these. Every sentence that depends on a date, a
price or a state is decided here, where a test can read it.
"""
from __future__ import annotations

import datetime as dt

from . import billing, db, provisioner, settings, trials

SLOW_AFTER = 20 * 60   # a build older than this has hit a problem


def ready(plan: str) -> bool:
    price = {"cloud-personal": settings.STRIPE_PRICE_CLOUD_PERSONAL,
             "cloud-business": settings.STRIPE_PRICE_CLOUD_BUSINESS}.get(plan)
    return bool(settings.STRIPE_SECRET_KEY and price)


def tier(p: db.Purchase) -> str:
    return "Business" if p.tier == "business" else "Personal"


def _address(ws: db.Workspace) -> str:
    if settings.TENANT_DOMAIN_BASE and ws.subdomain:
        return f"{ws.subdomain}.{settings.TENANT_DOMAIN_BASE}"
    return (ws.url or "").replace("https://", "")


def _build_age(ws: db.Workspace) -> int:
    start = ws.build_started_at or ws.created_at
    return max(0, int((dt.datetime.utcnow()
                       - start.replace(tzinfo=None)).total_seconds()))


def studio(p: db.Purchase, facts: dict | None, mine: bool = True) -> dict | None:
    """One cloud purchase as the page shows it, or None when it owns nothing
    worth showing. `mine` is a real sign-in: a license key or an order link
    opens the studio, but the card, the address and the ending are not
    theirs to touch."""
    ws = p.workspace
    plan = f"cloud-{'business' if p.tier == 'business' else 'personal'}"
    keep = f"/checkout/{plan}?workspace={ws.id}" if ws and ready(plan) else ""
    if p.status == "EXPIRED":
        until = trials.back_until(p)
        return {"state": "over", "id": ws.id if ws else 0,
                "until": billing.day(until),
                "subscribe": (keep if until else
                              f"/checkout/{plan}?new=1" if ready(plan) else "")}
    if p.status != "PAID":
        return None
    claimed = bool(ws and ws.subdomain
                   and not provisioner.is_random_slug(ws.subdomain))
    age = _build_age(ws) if ws else 0
    state = ("live" if ws and ws.status == "ACTIVE" else
             "slow" if ws and (ws.status == "FAILED" or age >= SLOW_AFTER)
             else "build")
    out = {
        "state": state, "id": ws.id if ws else 0, "mine": mine,
        "claimed": claimed,
        "name": ws.subdomain if claimed else "Your studio",
        "address": _address(ws) if ws else "",
        "door": "", "elapsed": age, "slow_after": SLOW_AFTER,
        "plan": tier(p), "trial": p.on_trial, "chip": "", "notice": None,
        "price": "", "price_note": "", "card": "", "receipts": False,
        "end": "End trial" if p.on_trial else "End subscription",
    }
    if state == "live":
        # The branded address once it answers; the plain one until then.
        base = ws.url if ws.domain_live or not ws.railway_url else ws.railway_url
        out["door"] = f"{base}/login#{ws.access_token}"
    if p.on_trial and state == "live":
        n = p.trial_days_left
        out["chip"] = f"Trial, {n} day{'' if n == 1 else 's'} left"
    on = billing.day(p.trial_ends_at)
    if p.trial_kind == "code":
        out["price"] = "Free, no card needed"
        out["price_note"] = f"{on}: your studio closes, unless you subscribe"
        if mine:
            out["notice"] = {
                "title": f"Your trial ends on {on}",
                "text": "Subscribe before then and your studio carries on as it is.",
                "act": "Subscribe" if keep else "", "href": keep}
        return out
    if not mine:
        return out
    out["receipts"] = not p.on_trial
    if facts:
        out["card"] = facts["card"]
        out["price"] = f"{facts['price']} a month" if facts["price"] else ""
        if facts["ends"]:
            out["price_note"] = f"Ends {billing.day(facts['ends'])}"
        elif p.on_trial:
            out["price_note"] = (f"{on}: {out['price'] or 'your subscription'} "
                                 "starts, unless you end it")
            out["price"] = "$0 so far"
        elif facts["next"]:
            out["price_note"] = f"Next payment {billing.day(facts['next'])}"
    else:
        out["price"] = "Can\u2019t check this right now"
        if p.on_trial:
            out["price_note"] = f"{on}: your subscription starts, unless you end it"
    if p.payment_failed:
        by = (f"by {billing.day(p.payment_due_at)}" if p.payment_due_at else "now")
        out["price_note"] = "Your last payment didn\u2019t go through"
        out["notice"] = {
            "title": "Your last payment didn\u2019t go through",
            "text": f"{out['card'] or 'Your card'} was declined. Update it {by} "
                    "to keep your studio.",
            "act": "Update card", "href": f"/studio/{ws.id}/card" if ws else ""}
    return out


def page(purchases: list[db.Purchase], facts: dict[int, dict | None],
         mine: bool = True) -> dict:
    """The whole page: studios that are open or coming, then a lapsed trial
    if it is the only thing left or can still be had back, then licenses."""
    live, over = [], []
    for p in purchases:
        if p.kind != "cloud":
            continue
        view = studio(p, facts.get(p.id), mine)
        if view:
            (over if view["state"] == "over" else live).append(view)
    over = [o for o in over if o["until"]] or (over[:1] if not live else [])
    licenses = [{"key": p.license.token, "plan": tier(p)} for p in purchases
                if p.kind == "download" and p.license and p.status == "PAID"]
    return {
        "studios": live + over, "licenses": licenses,
        "ended": bool(not live and not over and not licenses
                      and any(p.kind == "cloud" and p.status == "CANCELED"
                              for p in purchases)),
        "counts": {
            "active": sum(v["state"] == "live" for v in live),
            "pending": sum(v["state"] != "live" for v in live)},
    }
