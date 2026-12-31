from __future__ import annotations

import asyncio
import datetime as dt
import threading
import time
from pathlib import Path
from urllib.parse import quote

import hmac

import stripe
from fastapi import BackgroundTasks, FastAPI, Form, HTTPException, Request
from fastapi.responses import (FileResponse, JSONResponse, RedirectResponse,
                               Response, StreamingResponse)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import delete as sa_delete, func, select, update as sa_update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from . import (account_view, auth, billing, db, letters, mailer, provisioner,
               settings, trials)

stripe.api_key = settings.STRIPE_SECRET_KEY
# The library waits 80 seconds by default. The account page reads from it.
stripe.default_http_client = stripe.RequestsClient(timeout=15)

app = FastAPI(title="Screenboard Studio — Storefront")
db.init_db()


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Baseline hardening on every public response — and the session read,
    so every template can render the header account widget."""
    email = auth.read_session(request.cookies.get(auth.SESSION_COOKIE, ""))
    request.state.account_email = email
    request.state.is_owner = bool(email) and email.lower() in settings.OWNER_EMAILS
    request.state.account_avatar = ""
    request.state.account_name = email  # header shows first name when known
    if email and not request.url.path.startswith(("/static", "/healthz")):
        def _acct() -> tuple[str, str]:
            with db.session() as s:
                acct = s.scalar(select(db.Account).where(
                    db.Account.email == email))
                return (acct.name if acct else "", acct.picture if acct else "")
        # Sync DB work off the event loop — this middleware wraps every
        # request, including long-poll proxying.
        name, picture = await run_in_threadpool(_acct)
        request.state.account_avatar = auth.avatar_url(email, picture)
        if name.strip():
            request.state.account_name = name.split()[0]
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/static/fonts/"):
        # The address pages are served on studio hosts and use these fonts;
        # a browser refuses a font from another host without this.
        resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


PREVIEW_COOKIE = "sb_preview"
_PREVIEW_EXEMPT = ("/static", "/healthz", "/stripe/webhook", "/api/site-text",
                   "/robots.txt", "/sitemap.xml", "/preview/unlock", "/admin")


def _preview_open(request: Request) -> bool:
    """True when the visitor may pass the coming-soon gate."""
    if not settings.PREVIEW_PASSWORD:
        return True
    cookie = request.cookies.get(PREVIEW_COOKIE, "")
    return hmac.compare_digest(cookie, auth._sign("preview:" + settings.PREVIEW_PASSWORD))


@app.middleware("http")
async def coming_soon_gate(request: Request, call_next):
    path = request.url.path
    if _preview_open(request) or path.startswith(_PREVIEW_EXEMPT):
        return await call_next(request)
    if request.method in ("GET", "HEAD"):
        return templates.TemplateResponse(
            request, "coming_soon.html", {"error": False}, status_code=200)
    return JSONResponse({"detail": "coming soon"}, status_code=403)


@app.post("/preview/unlock")
def preview_unlock(request: Request, password: str = Form("")):
    if not settings.PREVIEW_PASSWORD:
        return RedirectResponse("/", status_code=303)
    if not hmac.compare_digest(password.strip(), settings.PREVIEW_PASSWORD):
        import time
        time.sleep(0.5)  # guessing stays slow
        return templates.TemplateResponse(
            request, "coming_soon.html", {"error": True}, status_code=200)
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(PREVIEW_COOKIE,
                    auth._sign("preview:" + settings.PREVIEW_PASSWORD),
                    max_age=30 * 86400, httponly=True, samesite="lax",
                    secure=_cookies_secure(request))
    return resp


def _cookies_secure(request: Request) -> bool:
    """Railway terminates TLS upstream, so request.url.scheme can read
    'http' on a fully-HTTPS deployment — the public BASE_URL is the truth
    about whether Secure cookies are safe to require."""
    return (request.url.scheme == "https"
            or settings.BASE_URL.startswith("https"))


def _set_session(resp, request: Request, email: str) -> None:
    resp.set_cookie(auth.SESSION_COOKIE, auth.make_session(email),
                    max_age=auth.SESSION_DAYS * 86400, httponly=True,
                    samesite="lax", secure=_cookies_secure(request))


# A code held across the sign-in round trip. Redeeming needs an identity,
# but asking someone to find their code again after signing in is the kind
# of small cruelty that loses a trial. The cookie is signed (a forged one
# could only redeem a code the forger already knows) and short-lived.
TRIAL_COOKIE = "sb_trial"
TRIAL_COOKIE_TTL = 1800


def _stash_trial_code(resp, request: Request, code: str) -> None:
    code = (code or "").strip()[:32]
    resp.set_cookie(TRIAL_COOKIE, f"{code}|{auth._sign('trial:' + code)}",
                    max_age=TRIAL_COOKIE_TTL, httponly=True, samesite="lax",
                    secure=_cookies_secure(request))


def _consume_trial_code(request: Request, resp, email: str) -> str:
    """Redeem a stashed code the moment an identity exists. Returns the
    redirect path the caller should use instead of its own. Failures are
    carried to /trial as stated errors — never swallowed, never fatal to
    the sign-in itself."""
    raw = request.cookies.get(TRIAL_COOKIE, "")
    code, _, sig = raw.partition("|")
    if not code or not hmac.compare_digest(sig, auth._sign("trial:" + code)):
        return ""
    resp.delete_cookie(TRIAL_COOKIE)
    with db.session() as s:
        try:
            purchase = trials.redeem(s, code, email)
            provisioner.ensure_workspace_row(s, purchase)
        except trials.TrialError as e:
            return f"/trial?error={e.why}&code={quote(code)}"
    threading.Thread(target=provisioner.reconcile, daemon=True).start()
    return "/account?trial=1"


def _redirect_keeping(resp, location: str):
    """Change where a prepared response points without losing the cookies
    already set on it (the session — losing it would sign the user
    straight back out)."""
    out = RedirectResponse(location, status_code=303)
    for key, value in resp.raw_headers:
        if key.lower() == b"set-cookie":
            out.raw_headers.append((key, value))
    return out


def _login_account(email: str, name: str = "", google_sub: str = "",
                   picture: str = "") -> None:
    """First sign-in creates the account; later ones refresh it. Signup and
    sign-in deliberately converge — identity is the verified email."""
    import datetime as dt
    with db.session() as s:
        acct = s.scalar(select(db.Account).where(db.Account.email == email))
        if acct is None:
            acct = db.Account(email=email, name=name, google_sub=google_sub,
                              picture=picture)
            s.add(acct)
        else:
            if name and not acct.name:
                acct.name = name
            if google_sub and not acct.google_sub:
                acct.google_sub = google_sub
            if picture:
                acct.picture = picture
        acct.last_login_at = dt.datetime.now(dt.timezone.utc)
        s.commit()


@app.on_event("startup")
def _reconcile_on_start():
    """Converge workspaces toward the purchases table on boot — catches
    anything missed while the service was down. reconcile() never raises."""
    import threading
    threading.Thread(target=provisioner.reconcile, daemon=True).start()


@app.on_event("startup")
def _clock_on_start():
    """Trials lapse and failed builds need retrying whether or not anyone
    visits the store."""
    import threading
    threading.Thread(target=provisioner.run_clock, args=(threading.Event(),),
                     daemon=True).start()


@app.on_event("startup")
def _fleet_update_on_start():
    """Updates follow the push (user ruling 2026-08-12): this deploy IS
    the release event, so a boot on a commit the fleet has not seen
    triggers the tenant fleet update automatically. The manual door
    (/admin/tenants/update and scripts/update_tenants.sh) remains as the
    fallback; auto_update_tenants() skips outside Railway."""
    import threading

    def run():
        out = provisioner.auto_update_tenants()
        print(f"[fleet] auto-update: {out}", flush=True)

    threading.Thread(target=run, daemon=True).start()

_here = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=_here / "static"), name="static")
# Brand icons at /icons/ per brand spec — the webmanifest's src paths and
# both sites' head snippets agree on this root.
app.mount("/icons", StaticFiles(directory=_here / "static" / "icons"), name="icons")
templates = Jinja2Templates(directory=_here / "templates")
# Canonical URLs and og:url must always name the PUBLIC host, never
# whatever Host header arrived — BASE_URL is the truth (SEO pass).
templates.env.globals["base_url"] = settings.BASE_URL.rstrip("/")

# Plan slug -> Stripe mode + price env var. Slugs appear in checkout URLs and
# in session metadata; kind/tier are derived by splitting on the hyphen.
PLANS = {
    "download-personal": {"mode": "payment", "price": lambda: settings.STRIPE_PRICE_DOWNLOAD_PERSONAL},
    "download-business": {"mode": "payment", "price": lambda: settings.STRIPE_PRICE_DOWNLOAD_BUSINESS},
    "cloud-personal": {"mode": "subscription", "price": lambda: settings.STRIPE_PRICE_CLOUD_PERSONAL},
    "cloud-business": {"mode": "subscription", "price": lambda: settings.STRIPE_PRICE_CLOUD_BUSINESS},
}


def _ready() -> dict[str, bool]:
    return {slug: bool(settings.STRIPE_SECRET_KEY and plan["price"]())
            for slug, plan in PLANS.items()}


@app.get("/healthz")
def healthz():
    """Liveness, serving revision, and which optional gates are open —
    booleans only, never values; lets ops verify configuration landed
    without touching a dashboard."""
    import os
    return {"ok": True,
            "rev": os.environ.get("RAILWAY_GIT_COMMIT_SHA", "local")[:12],
            "stripe": bool(settings.STRIPE_SECRET_KEY),
            "mail": mailer.configured(),
            "google_auth": auth.google_configured(),
            "session_secret": bool(settings.SESSION_SECRET),
            "provisioning": settings.railway_configured(),
            "export": bool(settings.ADMIN_EXPORT_TOKEN)}


@app.get("/")
def index(request: Request):
    ready = _ready()
    return templates.TemplateResponse(request, "index.html", {
        "ready": ready,
        "all_ready": all(ready.values()),
        "trials_open": settings.trials_open(),
        "trial_days": settings.TRIAL_DAYS,
    })


@app.get("/pipeline")
def pipeline(request: Request):
    """The method page — static marketing, no data dependencies."""
    return templates.TemplateResponse(request, "pipeline.html", {})


# ------------------------------------------------------------------- SEO
# Crawl surface (SEO pass, user request 2026-08-03): the four public pages
# index and sitemap; everything transactional or private is disallowed
# here AND carries a noindex meta (belt and braces — robots.txt is a
# request, the meta is the instruction).

_PUBLIC_PATHS = ("/", "/pipeline", "/terms", "/privacy")


@app.get("/robots.txt")
def robots_txt():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(
        "User-agent: *\n"
        "Disallow: /account\n"
        "Disallow: /success\n"
        "Disallow: /signin\n"
        "Disallow: /auth/\n"
        "Disallow: /checkout/\n"
        "Disallow: /download/\n"
        "Disallow: /admin/\n"
        "Disallow: /studio/\n"
        f"Sitemap: {settings.BASE_URL.rstrip('/')}/sitemap.xml\n")


@app.get("/sitemap.xml")
def sitemap_xml():
    base = settings.BASE_URL.rstrip("/")
    urls = "\n".join(
        f"  <url><loc>{base}{p}</loc></url>" for p in _PUBLIC_PATHS)
    return Response(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n</urlset>\n", media_type="application/xml")


# --------------------------------------------- owner page-text rewrites
# Debug tool (user request 2026-08-03): the store owner rewrites page copy
# in place. Reads are public (the overrides ARE the page copy every
# visitor sees); writes exist only for signed-in OWNER_EMAILS accounts.

def _require_owner(request: Request) -> None:
    if not getattr(request.state, "is_owner", False):
        raise HTTPException(404)


@app.get("/api/site-text")
def api_get_site_text() -> dict:
    with db.session() as s:
        rows = s.scalars(select(db.SiteText)).all()
        return {"overrides": {r.original: r.replacement for r in rows}}


@app.put("/api/site-text")
async def api_put_site_text(request: Request, body: dict) -> dict:
    _require_owner(request)
    overrides = body.get("overrides")
    if not isinstance(overrides, dict):
        raise HTTPException(422, "overrides must be an object of text → text")
    clean = {str(k)[:500]: str(v)[:500] for k, v in overrides.items()
             if str(k).strip()}
    with db.session() as s:
        s.execute(sa_delete(db.SiteText))
        for orig, repl in clean.items():
            s.add(db.SiteText(original=orig, replacement=repl))
        s.commit()
    return {"overrides": clean}


@app.delete("/api/site-text")
def api_clear_site_text(request: Request) -> dict:
    _require_owner(request)
    with db.session() as s:
        s.execute(sa_delete(db.SiteText))
        s.commit()
    return {"overrides": {}}


@app.get("/checkout/{plan}")
def checkout(request: Request, plan: str, workspace: int = 0, new: int = 0):
    """Buy a plan. `workspace` carries on a code trial's own studio, for its
    signed-in owner only. Someone on such a trial who arrives without saying
    is asked, because the other answer used to cost them their work: a new,
    empty studio, and the old one closed on its date (found 2026-12-30)."""
    if plan not in PLANS:
        raise HTTPException(404)
    price = PLANS[plan]["price"]()
    if not (settings.STRIPE_SECRET_KEY and price):
        raise HTTPException(503, "Stripe is not configured yet")
    email = request.state.account_email
    cloud = PLANS[plan]["mode"] == "subscription"
    if workspace and not email:
        return RedirectResponse("/signin", status_code=303)
    if cloud and email and not new:
        with db.session() as s:
            if workspace:
                if not trials.keepable(s, workspace, email):
                    raise HTTPException(404)
            else:
                ws = trials.keepable_for(s, email)
                if ws:
                    return templates.TemplateResponse(request, "keep.html", {
                        "plan": plan, "ws_id": ws.id,
                        "name": ws.subdomain or ws.prev_subdomain})
    metadata = {"plan": plan}
    if workspace:
        metadata |= {"workspace": str(workspace), "account": email}
    try:
        checkout_session = stripe.checkout.Session.create(
            mode=PLANS[plan]["mode"],
            line_items=[{"price": price, "quantity": 1}],
            success_url=f"{settings.BASE_URL}/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{settings.BASE_URL}/{'account' if workspace else ''}",
            metadata=metadata,
            **({"customer_email": email} if email else {}),
        )
    except stripe.StripeError as e:
        # A misconfigured price/key must read as a stated condition, not a
        # mystery 500. Stripe's message names the offending object (price
        # ids are not secrets); the buyer sees that checkout is down.
        raise HTTPException(503, f"Checkout is unavailable: {getattr(e, 'user_message', None) or str(e)}")
    return RedirectResponse(checkout_session.url, status_code=303)


def _sget(obj, key, default=None):
    """Read a field off a StripeObject or a plain dict. Stripe's objects
    support attribute access but not dict .get(); tests use dicts."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _fulfill(checkout_session) -> db.Purchase:
    """Record a paid Checkout session, creating the license for downloads.
    Idempotent on stripe_session_id — safe to call from both the webhook and
    the /success page."""
    with db.session() as s:
        existing = s.scalar(select(db.Purchase).where(
            db.Purchase.stripe_session_id == checkout_session.id))
        if existing:
            if existing.kind == "cloud":
                provisioner.ensure_workspace_row(s, existing)
            _detach_loaded(s, existing)
            return existing

        plan = _sget(checkout_session.metadata, "plan") or (
            "cloud" if checkout_session.mode == "subscription" else "download")
        kind, _, tier = plan.partition("-")
        # Card trial: the window is carried on the session's metadata so
        # fulfillment needs no extra Stripe call. Stripe's own trial_end
        # is authoritative and corrects this date on the first
        # customer.subscription.updated event.
        trial_days = int(_sget(checkout_session.metadata, "trial_days") or 0)
        purchase = db.Purchase(
            kind=kind,
            tier=tier,
            email=_sget(checkout_session.customer_details, "email") or "",
            stripe_session_id=checkout_session.id,
            stripe_customer_id=checkout_session.customer or "",
            stripe_subscription_id=checkout_session.subscription or "",
            stripe_payment_intent=_sget(checkout_session, "payment_intent") or "",
            trial_kind="card" if trial_days else "",
            trial_ends_at=(dt.datetime.utcnow() + dt.timedelta(days=trial_days)
                           if trial_days else None),
        )
        # Subscribing from a trial carries on that studio. The account was
        # written by us at checkout; ownership is checked again regardless.
        account = _sget(checkout_session.metadata, "account") or ""
        kept = trials.keepable(
            s, int(_sget(checkout_session.metadata, "workspace") or 0), account)
        if kept:
            purchase.email = account
        s.add(purchase)
        if kind == "download":
            purchase.license = db.License()
        try:
            if kept:
                # One transaction: there is no moment when the trial still
                # owns the studio, or when nobody does. The flush inserts the
                # purchase, so it can lose the race below too.
                s.flush()
                kept.purchase.status = "CONVERTED"
                kept.purchase_id = purchase.id
            s.commit()
        except IntegrityError:
            # Webhook and /success fulfilled the same session at once; the
            # unique stripe_session_id makes exactly one insert win. Read
            # the winner and serve it — the buyer must never see a 500.
            s.rollback()
            existing = s.scalar(select(db.Purchase).where(
                db.Purchase.stripe_session_id == checkout_session.id))
            if existing.kind == "cloud":
                provisioner.ensure_workspace_row(s, existing)
            _detach_loaded(s, existing)
            return existing
        s.refresh(purchase)
        if kind == "cloud":
            provisioner.ensure_workspace_row(s, purchase)
        _detach_loaded(s, purchase)
        purchase.just_made = True   # for the caller that mails the license
        return purchase


def _after_buying(purchase: db.Purchase, background: BackgroundTasks) -> None:
    """What follows a fulfillment, whichever door it came through. Only the
    one that created the purchase mails the key."""
    if purchase.kind == "cloud":
        background.add_task(provisioner.reconcile)
    elif getattr(purchase, "just_made", False) and purchase.license:
        background.add_task(letters.bought_download, purchase.email,
                            purchase.license.token)


def _detach_loaded(s, *purchases: db.Purchase) -> None:
    """Load everything the page reads, then detach — the detached-safe rule
    from the DetachedInstanceError production bug."""
    for purchase in purchases:
        s.refresh(purchase)
        for row in (purchase.license, purchase.workspace):
            if row is not None:
                s.refresh(row)
    s.expunge_all()


@app.get("/success")
def success(request: Request, background: BackgroundTasks, session_id: str = "",
            name_error: str = "", claim: str = ""):
    if not session_id:
        return RedirectResponse("/")
    try:
        checkout_session = stripe.checkout.Session.retrieve(session_id)
    except stripe.StripeError:
        # Garbage or foreign session ids are a visitor problem, not a 500.
        return RedirectResponse("/")
    if checkout_session.payment_status not in ("paid", "no_payment_required"):
        return templates.TemplateResponse(request, "pending.html", {})
    purchase = _fulfill(checkout_session)
    _after_buying(purchase, background)
    bought = "trial-card" if purchase.on_trial else "bought"
    if purchase.email == request.state.account_email:
        return RedirectResponse(
            "/account?" + ("trial=card" if purchase.on_trial else "new=1"),
            status_code=303)
    # Buying signs nobody in: the address typed at Stripe proves nothing. The
    # order link opens what it bought, without the card or the receipts.
    return _account_html(request, [purchase], mine=False, notice=bought,
                         email=purchase.email, session_id=session_id,
                         name_error=name_error, claim=claim)


@app.get("/account/status")
def account_status(request: Request):
    """Tiny poll target for the account page: is anything still being
    built, and has it landed?

    The success page has had one of these since checkout existed. The
    account page never did — and a TRIAL redeem lands on /account, not on
    /success, so a customer who redeemed a code sat under "it appears
    right here the moment it's ready" while the page did nothing at all
    (user-hit 2026-08-22, ten minutes). The copy made a promise only this
    endpoint can keep.

    State only, never credentials — the same contract as /success/status.
    """
    email = request.state.account_email
    if not email:
        return {"pending": 0, "failed": 0, "active": 0}
    out = {"pending": 0, "failed": 0, "active": 0}
    with db.session() as s:
        for purchase in s.scalars(select(db.Purchase).where(
                db.Purchase.email == email)):
            ws = purchase.workspace
            # A download has no studio, so there is nothing to wait for.
            if purchase.status != "PAID" or purchase.kind != "cloud":
                continue
            state = (ws.status if ws else "PENDING") or "PENDING"
            if state == "ACTIVE":
                out["active"] += 1
            elif state == "FAILED":
                out["failed"] += 1
            else:
                out["pending"] += 1
    return out


@app.get("/success/status")
def success_status(session_id: str = ""):
    """Tiny poll target for the success page: is the workspace ready yet?
    session_id is the same capability the success page itself uses; the
    response carries state only, never credentials."""
    if not session_id:
        raise HTTPException(404)
    with db.session() as s:
        purchase = s.scalar(select(db.Purchase).where(
            db.Purchase.stripe_session_id == session_id))
        if not purchase:
            return {"workspace": "NONE"}
        ws = purchase.workspace
        return {"workspace": ws.status if ws else "PENDING"}


def available_versions() -> list[tuple[str, Path]]:
    """Every staged versioned release, newest first. Versions are parsed
    from filenames (screenboard-studio-<v>.zip) — the directory IS the
    registry; versioned zips are immutable by CI rule."""
    import re as _re
    out = []
    for f in settings.DOWNLOAD_FILE.parent.glob("screenboard-studio-*.zip"):
        m = _re.fullmatch(r"screenboard-studio-([0-9][0-9A-Za-z.\-]*)\.zip", f.name)
        if m:
            out.append((m.group(1), f))
    def key(item):
        # Typed tuples, not bare values — a version like 2026.08.01-rc
        # would make int < str comparisons raise and 500 the account page.
        return [(0, int(x), "") if x.isdigit() else (1, 0, x)
                for x in _re.split(r"[.\-]", item[0])]
    return sorted(out, key=key, reverse=True)


@app.get("/download/{token}")
def download(token: str, version: str = ""):
    """The current release by default; any past version via ?version=.
    Versions resolve only through the staged-file registry — never from
    the raw parameter — so the token gate stays the only door."""
    with db.session() as s:
        lic = s.scalar(select(db.License).where(db.License.token == token))
        if not lic or lic.purchase.status != "PAID":
            raise HTTPException(404)
        lic.downloads_used += 1
        s.commit()
    versions = available_versions()
    if version:
        match = next((f for v, f in versions if v == version), None)
        if match is None:
            raise HTTPException(404, "no such version")
        path = match
    elif versions:
        path = versions[0][1]
    else:
        path = settings.DOWNLOAD_FILE
    if not path.exists():
        raise HTTPException(503, "Release artifact is not staged on the server yet")
    return FileResponse(path, filename=path.name, media_type="application/zip")


@app.get("/terms")
def terms(request: Request):
    return templates.TemplateResponse(request, "terms.html", {})


@app.get("/privacy")
def privacy(request: Request):
    return templates.TemplateResponse(request, "privacy.html", {})


def _auth_page(request: Request, state: str = "in", **ctx):
    return templates.TemplateResponse(request, "signin.html", {
        "state": state, "google_ready": auth.google_configured(),
        "mail_ready": mailer.configured(), "email": "", "error": "", **ctx})


@app.get("/signin")
def signin_page(request: Request, trial: int = 0):
    """One page for new and returning people: a sign-in link makes the
    account if there is none. `trial` says a typed code is being held."""
    if request.state.account_email:
        return RedirectResponse("/account")
    return _auth_page(request, code_held=bool(trial))


@app.get("/signup")
@app.get("/recover")
def old_signin_doors():
    return RedirectResponse("/signin", status_code=308)


# Last magic-link send per address — one mail a minute is plenty for a
# human and starves a mail-bomb loop. In-process on purpose: a restart
# forgiving the throttle is harmless.
_magic_last: dict[str, float] = {}


@app.post("/auth/email")
def auth_email(request: Request, background: BackgroundTasks,
               email: str = Form("")):
    """Send a magic link. The answer is the same for every address; creating
    and signing in converge at the link — the inbox is the proof."""
    if not mailer.configured():
        return _auth_page(request)
    email = email.strip().lower()
    if "@" not in email:
        return _auth_page(request, error="Type the whole email address.")
    now = time.time()
    if now - _magic_last.get(email, 0) >= 60:
        _magic_last[email] = now
        with db.session() as s:
            # Opportunistic hygiene: dead tokens never accumulate forever.
            s.execute(sa_delete(db.LoginToken).where(
                db.LoginToken.expires_at
                < dt.datetime.utcnow() - dt.timedelta(days=1)))
            t = db.LoginToken(email=email)
            s.add(t)
            s.commit()
            link = f"{settings.BASE_URL}/auth/verify?token={t.token}"
        # The SMTP round trip goes out AFTER the response (user-hit
        # 2026-08-06: 20 seconds to reach "check your inbox"). Nothing is
        # lost: the response never depended on the send succeeding, because
        # it must be identical for every address.
        background.add_task(_send_magic_link, email, link)
    return _auth_page(request, "sent", email=email[:320])


def _send_magic_link(email: str, link: str) -> None:
    """Runs after the response. A failure is recorded for the owner and
    never reaches the visitor — telling them the send failed would leak
    which addresses exist."""
    try:
        mailer.send(email, "Sign in to Screenboard Studio",
                    "Open this link, then press Sign in. It works once, for "
                    f"30 minutes.\n\n{link}\n\nNot you? Ignore this email. "
                    "Nothing happens without the link." + letters.SIGN)
        mailer.record("magic link", email, "")
    except mailer.MailError as e:
        mailer.record("magic link", email, str(e))
        print(f"[auth] magic link send failed for {email}: {e}")


def _live_token(s, token: str) -> db.LoginToken | None:
    t = s.scalar(select(db.LoginToken).where(db.LoginToken.token == token))
    return t if t and not t.used and t.expires_at >= dt.datetime.utcnow() else None


@app.get("/auth/verify")
def auth_verify_page(request: Request, token: str = ""):
    """Shows a button and changes nothing. Some mail scanners open every link
    they deliver, and opening it used to spend it (2026-12-30)."""
    with db.session() as s:
        t = _live_token(s, token)
        if t:
            return _auth_page(request, "confirm", email=t.email, token=token)
        old = s.scalar(select(db.LoginToken).where(db.LoginToken.token == token))
        return _auth_page(request, "expired", email=old.email if old else "")


@app.post("/auth/verify")
def auth_verify(request: Request, token: str = Form("")):
    with db.session() as s:
        t = _live_token(s, token)
        # The UPDATE decides, so two presses at once cannot both win.
        won = t and s.execute(sa_update(db.LoginToken).where(
            db.LoginToken.id == t.id, db.LoginToken.used == 0)
            .values(used=1)).rowcount
        if not won:
            return _auth_page(request, "expired", email=t.email if t else "")
        email = t.email
        s.commit()
    _login_account(email)
    resp = RedirectResponse("/account", status_code=303)
    _set_session(resp, request, email)
    pending = _consume_trial_code(request, resp, email)
    if pending:
        return _redirect_keeping(resp, pending)
    return resp


@app.get("/auth/google")
def auth_google(request: Request):
    if not auth.google_configured():
        raise HTTPException(404)
    state = auth.make_state()
    resp = RedirectResponse(auth.google_auth_url(state), status_code=303)
    # The callback must come from the browser that started the flow —
    # the state cookie is the binding (login-CSRF guard).
    resp.set_cookie(auth.STATE_COOKIE, state, max_age=auth.STATE_TTL,
                    httponly=True, samesite="lax",
                    secure=_cookies_secure(request))
    return resp


@app.get("/auth/google/callback")
def auth_google_callback(request: Request, code: str = "", state: str = ""):
    if not auth.google_configured():
        raise HTTPException(404)
    state_cookie = request.cookies.get(auth.STATE_COOKIE, "")
    if not code or not auth.check_state(state, state_cookie):
        return _auth_page(request, error="Google didn’t finish signing you in. "
                                         "Try again.")
    try:
        ident = auth.google_identity(code)
    except auth.AuthError as e:
        print(f"[auth] {e}", flush=True)
        return _auth_page(request, error="Google didn’t finish signing you in. "
                                         "Try again.")
    _login_account(ident["email"], ident["name"], ident["sub"],
                   ident.get("picture", ""))
    resp = RedirectResponse("/account", status_code=303)
    resp.delete_cookie(auth.STATE_COOKIE)
    _set_session(resp, request, ident["email"])
    pending = _consume_trial_code(request, resp, ident["email"])
    if pending:
        return _redirect_keeping(resp, pending)
    return resp


@app.post("/auth/logout")
def auth_logout(then: str = Form("")):
    resp = RedirectResponse("/signin" if then == "/signin" else "/",
                            status_code=303)
    resp.delete_cookie(auth.SESSION_COOKIE)
    return resp


@app.post("/studio/name")
def name_studio(request: Request, background: BackgroundTasks,
                workspace_id: int = Form(0), name: str = Form(""),
                session_id: str = Form("")):
    """Claim or rename a studio's subdomain. Owner-only: the signed-in
    email must match the purchase — or, on the success page, the Stripe
    session id is the same capability that page already trusts to show
    the workspace itself (a fresh buyer has not signed in yet). The
    wildcard router serves the new name the moment reconcile commits it;
    the old name then reads as unclaimed."""
    email = request.state.account_email
    if not email and not session_id:
        return RedirectResponse("/signin", status_code=303)
    back = (f"/success?session_id={quote(session_id)}" if session_id
            else "/account")
    typed = name.strip()[:63]
    name = provisioner.slug(name)
    err = ""
    with db.session() as s:
        ws = s.get(db.Workspace, workspace_id)
        owner_ok = ws and (
            (email and ws.purchase.email == email)
            or (session_id and ws.purchase.stripe_session_id == session_id))
        if not owner_ok:
            raise HTTPException(404)
        if ws.subdomain != name:
            err = provisioner.name_problem(s, name, ws.id)
            if not err:
                old_name = ws.subdomain
                ws.subdomain = name
                # The door must tell the truth on the very next render —
                # never wait for the background reconcile (a user renamed,
                # refreshed, and was handed their OLD address, 2026-08-04).
                if settings.TENANT_DOMAIN_BASE:
                    ws.url = f"https://{name}.{settings.TENANT_DOMAIN_BASE}"
                    ws.domain_live = 0  # re-probed by reconcile before doors prefer it
                if old_name and old_name != name:
                    ws.prev_subdomain = old_name  # forwards until reclaimed
                try:
                    s.commit()
                except IntegrityError:
                    # Two buyers claimed the same name in the same instant;
                    # the partial unique index picks exactly one winner.
                    s.rollback()
                    err = "taken"
    if err:
        sep = "&" if "?" in back else "?"
        return RedirectResponse(
            f"{back}{sep}name_error={err}&claim={quote(typed)}", status_code=303)
    background.add_task(provisioner.reconcile)
    sep = "&" if "?" in back else "?"
    return RedirectResponse(f"{back}{sep}named=1", status_code=303)


_name_checks: dict[str, list[float]] = {}


@app.get("/studio/name/check")
def check_studio_name(request: Request, name: str = "", workspace_id: int = 0):
    """Is this name free? Asked when typing stops. Saving checks again:
    someone else can take it in between. Signed in and rate limited, so the
    list of studios cannot be read out through it."""
    email = request.state.account_email
    if not email:
        raise HTTPException(401)
    now = time.time()
    recent = [t for t in _name_checks.get(email, []) if now - t < 60]
    if len(recent) >= 40:
        raise HTTPException(429)
    _name_checks[email] = recent + [now]
    name = provisioner.slug(name)
    with db.session() as s:
        return {"name": name,
                "problem": provisioner.name_problem(s, name, workspace_id)}


# --------------------------------------------- the door's render preview
# The store cannot read a tenant's disk, so it asks the studio — with the
# studio's own access token, server-side. The token never reaches a
# browser and the tenant is never called from one. Cached briefly so a
# page reload does not hammer a customer's service.

_preview_cache: dict[int, tuple[float, dict]] = {}
_PREVIEW_TTL = 300


def _studio_for(request: Request, ws_id: int):
    """The workspace this signed-in account owns, or None. Ownership is
    the gate on every preview route — a studio's work is nobody else's."""
    email = request.state.account_email
    if not email:
        return None
    with db.session() as s:
        ws = s.get(db.Workspace, ws_id)
        if not ws or ws.purchase.email != email or ws.status != "ACTIVE":
            return None
        door = ws.railway_url or ws.url
        return {"id": ws.id, "door": door, "token": ws.access_token}


def _ask_studio(studio: dict) -> dict:
    """One brief server-to-server call, cached. Any failure is 'no
    preview' — a door that cannot reach its studio still renders."""
    import time

    hit = _preview_cache.get(studio["id"])
    if hit and time.time() - hit[0] < _PREVIEW_TTL:
        return hit[1]
    out = {"found": False}
    try:
        import httpx
        r = httpx.get(f"{studio['door']}/api/preview-render",
                      cookies={"sb_session": studio["token"]},
                      timeout=4.0, follow_redirects=False)
        if r.status_code == 200:
            out = r.json()
    except Exception:
        pass  # the hatch is the correct fallback, stated by the caller
    _preview_cache[studio["id"]] = (time.time(), out)
    return out


@app.get("/studio/{ws_id}/preview.img")
def studio_preview_image(request: Request, ws_id: int):
    """Streams the panel through the store so the studio's credential
    stays server-side. Owner-gated by _studio_for. A 404 leaves the
    plain box with the studio’s name standing."""
    studio = _studio_for(request, ws_id)
    if not studio:
        raise HTTPException(404)
    info = _ask_studio(studio)
    if not info.get("found"):
        raise HTTPException(404)
    try:
        import httpx
        r = httpx.get(f"{studio['door']}{info['image']}",
                      cookies={"sb_session": studio["token"]}, timeout=8.0)
        if r.status_code != 200:
            raise HTTPException(404)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(404)
    return Response(content=r.content,
                    media_type=r.headers.get("content-type", "image/png"),
                    headers={"Cache-Control": "private, max-age=300"})


# ------------------------------------------------------------ cancellation
# Offer every production as an archive, then end the subscription and delete
# the studio at once (user ruling 2026-12-27). Stripe's own portal cannot ask
# the question, so canceling lives here.

# Archives this process has sent to the last byte: (workspace, slug). In
# memory on purpose — a restart asks for the download again, which is the
# safe way to be wrong.
_archives_sent: set[tuple[int, str]] = set()
# Being sent now, and until when to believe it without another byte. A browser
# tells the page nothing when a download is stopped.
_archives_going: dict[tuple[int, str], float] = {}


def _cancelable(request: Request, ws_id: int) -> dict | None:
    """The studio this account can cancel: its own, and still paid for."""
    email = request.state.account_email
    if not email:
        return None
    with db.session() as s:
        ws = s.get(db.Workspace, ws_id)
        if not ws or ws.purchase.email != email or ws.purchase.status != "PAID":
            return None
        return {"id": ws.id, "live": ws.status == "ACTIVE",
                "door": ws.railway_url or ws.url, "token": ws.access_token,
                "name": (f"{ws.subdomain}.{settings.TENANT_DOMAIN_BASE}"
                         if ws.subdomain and settings.TENANT_DOMAIN_BASE
                         else ws.subdomain or "Your studio"),
                "trial": ws.purchase.on_trial,
                "code_trial": ws.purchase.trial_kind == "code",
                "sub": ws.purchase.stripe_subscription_id}


def _size(n) -> str:
    """A studio on an older build sends no size, and none is shown."""
    if not isinstance(n, (int, float)) or n < 0:
        return ""
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    return f"{max(1, round(n / 1e6))} MB"


def _studio_productions(studio: dict) -> list[dict] | None:
    """Every production in the studio, or None when it will not say. The
    difference matters: "nothing to download" on a studio that merely failed
    to answer would talk someone into deleting their work."""
    if not studio["live"]:
        return []   # never finished building, so nothing was ever made in it
    import httpx
    try:
        r = httpx.get(f"{studio['door']}/api/projects", params={"sizes": 1},
                      cookies={"sb_session": studio["token"]},
                      timeout=10.0, follow_redirects=False)
        if r.status_code != 200:
            return None
        d = r.json()
        if d.get("first_run"):
            return []
        return [{"slug": str(p["slug"]), "name": str(p.get("name") or p["slug"]),
                 "size": _size(p.get("bytes")),
                 "sent": (studio["id"], str(p["slug"])) in _archives_sent}
                for p in d["projects"]]
    except Exception:
        return None


# Keys travel in the address bar, never sentences.
CANCEL_ERRORS = {
    "archive": "That production couldn’t be downloaded. Nothing was deleted. "
               "Try again.",
    "left": "Some productions haven’t been downloaded yet. Nothing was deleted.",
    "billing": "Your subscription couldn’t be ended just now, so nothing was "
               "deleted. Try again, or email help@screenboardstudio.com.",
}


@app.get("/studio/{ws_id}/cancel")
def cancel_page(request: Request, ws_id: int, error: str = ""):
    if not request.state.account_email:
        return RedirectResponse("/signin", status_code=303)
    studio = _cancelable(request, ws_id)
    if not studio:
        raise HTTPException(404)
    productions = _studio_productions(studio)
    return templates.TemplateResponse(request, "cancel.html", {
        "ws_id": ws_id, "studio": studio["name"], "trial": studio["trial"],
        "reachable": productions is not None, "productions": productions or [],
        "left": sum(not p["sent"] for p in productions or []),
        "error": CANCEL_ERRORS.get(error, "")})


@app.get("/studio/{ws_id}/archive")
def studio_archive(request: Request, ws_id: int, slug: str = ""):
    """One production's archive, streamed through the store so the studio's
    credential stays server-side. Counted as sent only when every byte the
    studio promised has gone out."""
    studio = _cancelable(request, ws_id)
    if not studio or not studio["live"]:
        raise HTTPException(404)
    import httpx
    key = (ws_id, slug)
    # The studio packs the file before the first byte, which can take minutes.
    _archives_going[key] = time.time() + 620
    client = httpx.Client(timeout=httpx.Timeout(15, read=600),
                          cookies={"sb_session": studio["token"]})
    try:
        r = client.send(client.build_request(
            "GET", f"{studio['door']}/api/projects/backup",
            params={"slug": slug}), stream=True)
        failed = r.status_code != 200
    except httpx.HTTPError:
        failed = True
    if failed:
        client.close()
        _archives_going.pop(key, None)
        return RedirectResponse(f"/studio/{ws_id}/cancel?error=archive",
                                status_code=303)
    size = int(r.headers.get("content-length") or 0)

    def body():
        out = 0
        try:
            for chunk in r.iter_raw(1 << 20):
                out += len(chunk)
                _archives_going[key] = time.time() + 120
                yield chunk
            if out and out == size:
                _archives_sent.add(key)
        finally:
            _archives_going.pop(key, None)
            r.close()
            client.close()
    return StreamingResponse(body(), media_type="application/zip", headers={
        "Content-Disposition": r.headers.get(
            "content-disposition", 'attachment; filename="screenboard-backup.zip"'),
        "Cache-Control": "no-store",
        **({"Content-Length": str(size)} if size else {})})


@app.get("/studio/{ws_id}/archive/status")
def studio_archive_status(request: Request, ws_id: int):
    if not _cancelable(request, ws_id):
        raise HTTPException(404)
    now = time.time()
    return {"sent": [slug for w, slug in list(_archives_sent) if w == ws_id],
            "going": [k[1] for k, until in list(_archives_going.items())
                      if k[0] == ws_id and until > now]}


def _stop_billing(studio: dict) -> str:
    """End the subscription now. Returns "" or a CANCEL_ERRORS key. Nothing
    may be deleted unless this succeeds: a customer billed for a studio that
    no longer exists is the worst outcome available here."""
    if studio["code_trial"]:
        return ""   # no card, no Stripe object
    refused = "billing"
    if not studio["sub"]:
        return refused
    try:
        stripe.Subscription.cancel(studio["sub"])
        return ""
    except stripe.StripeError as e:
        try:   # already ended there, which is all we wanted
            if _sget(stripe.Subscription.retrieve(studio["sub"]), "status") == "canceled":
                return ""
        except stripe.StripeError:
            pass
        print(f"[cancel] workspace {studio['id']}: {e}", flush=True)
        return refused


@app.post("/studio/{ws_id}/cancel")
def cancel_studio(request: Request, background: BackgroundTasks, ws_id: int,
                  skip: str = Form("")):
    if not request.state.account_email:
        return RedirectResponse("/signin", status_code=303)
    studio = _cancelable(request, ws_id)
    if not studio:
        # A second click, or a stale tab: the account page says where it is.
        return RedirectResponse("/account", status_code=303)

    def back(why: str):
        return RedirectResponse(f"/studio/{ws_id}/cancel?error={why}",
                                status_code=303)
    if skip != "1":
        # Only the ticked box deletes unsaved work. Otherwise it is checked
        # against what was really sent, on a fresh list: a production made
        # since the page loaded counts too, and a studio that will not
        # answer has not said that it is empty.
        productions = _studio_productions(studio)
        if productions is None or not all(p["sent"] for p in productions):
            return back("left")
    # Marked before Stripe is told, because its webhook can beat this
    # request to the reconcile. Inert while the purchase is still PAID.
    with db.session() as s:
        s.get(db.Workspace, ws_id).erase_volume = 1
        s.commit()
    refused = _stop_billing(studio)
    with db.session() as s:
        ws = s.get(db.Workspace, ws_id)
        if refused:
            ws.erase_volume = 0
        else:
            ws.purchase.status = "CANCELED"
        s.commit()
    if refused:
        return back(refused)
    background.add_task(_delete_studio, ws_id)
    return RedirectResponse(
        f"/account?ended={'trial' if studio['trial'] else '1'}", status_code=303)


def _delete_studio(ws_id: int) -> None:
    """Reconcile until it is gone. Nothing else retries promptly, and this
    is a promise made to someone who has just left."""
    for wait in (0, 15, 60):
        time.sleep(wait)
        provisioner.reconcile()
        with db.session() as s:
            ws = s.get(db.Workspace, ws_id)
            if ws.status == "REVOKED":
                _archives_sent.difference_update(
                    {k for k in _archives_sent if k[0] == ws_id})
                return
            detail = ws.detail
    print(f"[cancel] workspace {ws_id} is still not deleted: {detail}", flush=True)


NOTICES = {
    "bought": ("Thank you. It’s yours", "A receipt is on its way to {email}."),
    "trial": ("Your trial has started", "No card needed."),
    "trial-card": ("Your trial has started", "You weren’t charged today."),
    "ended": ("Your subscription has ended",
              "Your studio is being deleted. You won’t be charged again."),
    "ended-trial": ("Your trial has ended",
                    "Your studio is being deleted. You won’t be charged."),
    "stripe": ("Stripe isn’t answering",
               "Your card and receipts are kept there. Try again in a few minutes."),
}


def _account_html(request: Request, purchases: list[db.Purchase], *,
                  mine: bool, email: str, facts: dict | None = None,
                  notice: str = "", session_id: str = "", name_error: str = "",
                  claim: str = "", named: int = 0):
    title, text = NOTICES.get(notice, ("", ""))
    name = provisioner.slug(claim)
    problem = {"short": "Use at least 2 letters or numbers.",
               "taken": f"{name} is taken. Try another."}.get(name_error, "")
    return templates.TemplateResponse(request, "account.html", {
        **account_view.page(purchases, facts or {}, mine),
        "mine": mine, "email": email, "session_id": session_id,
        "notice": {"title": title, "text": text.format(email=email),
                   "ok": notice != "stripe"} if title else None,
        "tenant_base": settings.TENANT_DOMAIN_BASE,
        "claim": claim[:63], "name_problem": problem, "named": bool(named),
        "versions": [v for v, _ in available_versions()]})


@app.get("/account")
def account_page(request: Request, name_error: str = "", named: int = 0,
                 claim: str = "", new: int = 0, trial: str = "",
                 ended: str = "", problem: str = ""):
    email = request.state.account_email
    if not email:
        return RedirectResponse("/signin", status_code=303)
    facts = {}
    with db.session() as s:
        purchases = s.scalars(select(db.Purchase).where(
            db.Purchase.email == email).order_by(db.Purchase.id.desc())).all()
        for p in purchases:
            if p.kind == "cloud" and p.status == "PAID" and p.stripe_subscription_id:
                facts[p.id] = billing.subscription(p.stripe_subscription_id)
                if facts[p.id]:
                    billing.note(p, facts[p.id])
        s.commit()
        _detach_loaded(s, *purchases)
    notice = ("bought" if new else "trial-card" if trial == "card"
              else "trial" if trial else
              "ended-trial" if ended == "trial" else "ended" if ended else
              "stripe" if problem == "stripe" else "")
    return _account_html(request, purchases, mine=True, email=email, facts=facts,
                         notice=notice, name_error=name_error, claim=claim,
                         named=named)


@app.get("/studio/{ws_id}/card")
@app.get("/studio/{ws_id}/receipts")
def stripe_pages(request: Request, ws_id: int):
    """Stripe's own page for the card, or for the receipts. It holds the
    card; we never see it."""
    if not request.state.account_email:
        return RedirectResponse("/signin", status_code=303)
    if not _cancelable(request, ws_id):
        raise HTTPException(404)
    with db.session() as s:
        customer = s.get(db.Workspace, ws_id).purchase.stripe_customer_id
    if not customer:
        raise HTTPException(404)
    card = request.url.path.endswith("/card")
    back = f"{settings.BASE_URL}/" + (f"studio/{ws_id}/card/done" if card
                                      else "account")
    try:
        return RedirectResponse(billing.portal(customer, card, back),
                                status_code=303)
    except stripe.StripeError as e:
        print(f"[billing] portal for workspace {ws_id}: {e}", flush=True)
        return RedirectResponse("/account?problem=stripe", status_code=303)


@app.get("/studio/{ws_id}/card/done")
def card_changed(request: Request, ws_id: int):
    """Back from Stripe. A new card is put to work before the page is shown."""
    studio = _cancelable(request, ws_id)
    if not studio:
        return RedirectResponse("/account", status_code=303)
    try:
        billing.use_new_card(studio["sub"])
    except stripe.StripeError as e:
        print(f"[billing] new card for workspace {ws_id}: {e}", flush=True)
        return RedirectResponse("/account?problem=stripe", status_code=303)
    return RedirectResponse("/account", status_code=303)


@app.get("/signin/key")
def key_page(request: Request):
    return templates.TemplateResponse(request, "key.html", {"missed": False})


@app.post("/signin/key")
def key_signin(request: Request, token: str = Form("")):
    """For someone who cannot reach their email. The key opens what it
    bought and nothing more: it starts no session, so whoever holds one
    cannot rename, end or see the card of anything. Keys are unguessable
    24-byte values; misses pay a small delay and get one uniform message."""
    token = token.strip()
    if token:
        with db.session() as s:
            lic = s.scalar(select(db.License).where(db.License.token == token))
            ws = None if lic else s.scalar(select(db.Workspace).where(
                db.Workspace.access_token == token))
            found = (lic.purchase if lic else ws.purchase if ws else None)
            if found and found.status == "PAID":
                _detach_loaded(s, found)
                return _account_html(request, [found], mine=False,
                                     email=found.email)
    time.sleep(0.5)
    return templates.TemplateResponse(request, "key.html", {"missed": True})


def _admin_gate(request: Request, token: str) -> None:
    """One gate for every /admin endpoint, satisfied two ways.

    A signed-in OWNER_EMAILS account passes — that is what makes the
    browser console usable without pasting a secret into the address bar.
    Otherwise the shared token is required, as a query param (curl-
    friendly, existing runbooks) or, preferred, an Authorization bearer
    header; query strings land in access logs.

    Both are closed sets: OWNER_EMAILS is operator-configured and the
    session is HMAC-signed. Failure is always 404 — an admin surface must
    not confirm its own existence.
    """
    if getattr(request.state, "is_owner", False):
        return
    supplied = token or request.headers.get(
        "authorization", "").removeprefix("Bearer ").strip()
    if not settings.ADMIN_EXPORT_TOKEN:
        raise HTTPException(404)
    if not hmac.compare_digest(supplied, settings.ADMIN_EXPORT_TOKEN):
        raise HTTPException(404)


@app.get("/admin")
def admin_home(request: Request, token: str = "", ok: str = ""):
    """The owner's one page: debug tools, trial codes, and the operations
    that were previously curl-only. Signed in as an owner, no token is
    needed anywhere on it — every form posts back with the session."""
    _admin_gate(request, token)
    supplied = "" if getattr(request.state, "is_owner", False) else (
        token or request.headers.get(
            "authorization", "").removeprefix("Bearer ").strip())
    with db.session() as s:
        codes = [{"code": c.code, "days": c.days, "tier": c.tier,
                  "uses": c.uses, "max_uses": c.max_uses, "note": c.note,
                  "state": c.state(),
                  "expires_at": c.expires_at.strftime("%Y-%m-%d") if c.expires_at else "",
                  "created_at": c.created_at.strftime("%Y-%m-%d")}
                 for c in s.scalars(select(db.TrialCode).order_by(
                     db.TrialCode.id.desc())).all()]
        people = [{"email": p.email, "kind": p.trial_kind, "tier": p.tier,
                   "status": p.status, "code": p.trial_code,
                   "days_left": p.trial_days_left,
                   "ends": p.trial_ends_at.strftime("%Y-%m-%d") if p.trial_ends_at else "",
                   "studio": (p.workspace.subdomain if p.workspace else ""),
                   "studio_state": (p.workspace.status if p.workspace else "NONE")}
                  for p in s.scalars(select(db.Purchase).where(
                      db.Purchase.kind == "cloud",
                      db.Purchase.trial_kind != "").order_by(
                          db.Purchase.id.desc())).all()]
        counts = {
            "purchases": s.scalar(select(func.count()).select_from(db.Purchase)) or 0,
            "studios": s.scalar(select(func.count()).select_from(
                db.Workspace).where(db.Workspace.status == "ACTIVE")) or 0,
            "rewrites": s.scalar(select(func.count()).select_from(db.SiteText)) or 0,
        }
    return templates.TemplateResponse(request, "admin.html", {
        "codes": codes, "people": people, "token": supplied, "counts": counts,
        "mail_ready": mailer.configured(), "mail_log": mailer.recent(),
        "max_days": settings.TRIAL_CODE_MAX_DAYS,
        "trial_days": settings.TRIAL_DAYS,
        "trials_open": settings.trials_open(),
        "preview_gate": bool(settings.PREVIEW_PASSWORD),
        "ok": ok[:120]})


@app.post("/admin/ops")
def admin_ops(request: Request, background: BackgroundTasks,
              token: str = Form(""), action: str = Form("")):
    """The operations that used to be curl-only, as buttons. Each one is
    the same function the token endpoints call — nothing new can happen
    here that could not happen before."""
    _admin_gate(request, token)
    if action == "reconcile":
        out = provisioner.reconcile()
        msg = (f"reconcile — {out['provisioned']} provisioned, "
               f"{out['revoked']} revoked, {out.get('expired', 0)} trials expired")
    elif action == "test-mail":
        # The one place the real SMTP error is visible. Same code path as
        # a magic link, sent to the owner who pressed the button.
        to = request.state.account_email or (settings.OWNER_EMAILS
                                             and sorted(settings.OWNER_EMAILS)[0])
        if not to:
            msg = "mail test needs a signed-in owner address"
        elif not mailer.configured():
            msg = "mail test — SMTP is not configured (SMTP_HOST / SMTP_FROM unset)"
        else:
            try:
                mailer.send(to, "Screenboard Studio — mail test",
                            "This is the mail self-test from /admin.\n\n"
                            "If you are reading it, sign-in links and "
                            "license recovery can reach this inbox.\n\n"
                            "— Screenboard Studio")
                mailer.record("self-test", to, "")
                msg = f"mail test sent to {to} — check that inbox"
            except mailer.MailError as e:
                mailer.record("self-test", to, str(e))
                msg = f"mail test FAILED — {e}"
    elif action == "update-tenants":
        out = provisioner.update_tenants()
        msg = (f"fleet update — {len(out['updated'])} studios rebuilding"
               + (f", {len(out['failed'])} failed" if out["failed"] else ""))
    else:
        msg = "unknown action"
    return RedirectResponse(f"/admin?ok={quote(msg)}"
                            + (f"&token={quote(token)}" if token else ""),
                            status_code=303)


# The product refuses a render below this; the fleet view must not
# disagree with it about when a studio has stopped working.
STORAGE_REFUSING = 350 * 1024 * 1024
STORAGE_TIGHT = 1024 * 1024 * 1024
_storage_cache: dict[str, tuple[float, list]] = {}
_STORAGE_TTL = 30.0
_KINDS = {"boards": "Takes and boards", "rejected": "Rejected takes",
          "kept": "Replaced productions", "rest": "Everything else"}


async def _ask_storage(client, ws) -> dict:
    """One studio's volume, server-to-server. A studio that will not answer
    is UNREACHABLE — never 0 bytes free. A dead studio must not read as a
    critically full one, which is the mistake that would send someone to
    fix the wrong thing during an incident.

    E1 (RULE_PASS 2026-08-16) splits that further: a studio that ANSWERS
    but returns no figure is up, and calling it UNREACHABLE sends an
    operator looking for a dead host. It reads CANNOT MEASURE."""
    door = ws["door"]
    row = {"studio": ws["subdomain"] or str(ws["id"]), "state": "UNREACHABLE",
           "free": None, "total": None, "used_pct": None, "top": ""}
    if not door:
        return row
    try:
        r = await client.get(f"{door}/api/storage",
                             cookies={"sb_session": ws["token"]}, timeout=6.0)
        if r.status_code != 200:
            return row
        d = r.json()
    except Exception:
        return row
    total, free = int(d.get("total") or 0), int(d.get("free") or 0)
    if not total:
        # It answered. It is up. It simply could not measure its volume —
        # a different fact from silence, and a different thing to go and do.
        row["state"] = "CANNOT MEASURE"
        return row
    # What takes the most room. Older builds sent a list, largest first.
    top = (d.get("breakdown") or [{}])[0]
    if d.get("kinds"):
        kind, size = max(d["kinds"].items(), key=lambda kv: int(kv[1] or 0))
        top = {"kind": _KINDS.get(kind, kind), "bytes": size}
    row.update({
        "free": free, "total": total,
        "used_pct": round((total - free) / total * 100),
        "top": f"{top.get('kind', '')} {_gb(top.get('bytes', 0))}".strip(),
        "state": ("REFUSING" if free < STORAGE_REFUSING
                  else "TIGHT" if free < STORAGE_TIGHT else "OK"),
    })
    return row


def _gb(n: int) -> str:
    n = int(n or 0)
    for unit, size in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{n} B"


@app.get("/admin/storage")
async def admin_storage(request: Request, token: str = ""):
    """Every live studio's volume on one page. /api/storage on a tenant
    answers only that studio's own session, so a full disk could only be
    found by opening each studio in turn (2026-08-07). Same gate and same
    server-to-server call the preview door already uses."""
    _admin_gate(request, token)
    hit = _storage_cache.get("all")
    if hit and time.time() - hit[0] < _STORAGE_TTL:
        return {"studios": hit[1], "cached": True}

    with db.session() as s:
        live = [{"id": w.id, "subdomain": w.subdomain,
                 "door": w.railway_url or w.url, "token": w.access_token}
                for w in s.scalars(select(db.Workspace).where(
                    db.Workspace.status == "ACTIVE")).all()]
    rows: list = []
    if live:
        import httpx
        async with httpx.AsyncClient(follow_redirects=False) as client:
            rows = list(await asyncio.gather(
                *[_ask_storage(client, w) for w in live]))
    # Worst first: the reason to open this is to find the studio in trouble.
    order = {"REFUSING": 0, "TIGHT": 1, "UNREACHABLE": 2,
             "CANNOT MEASURE": 3, "OK": 4}
    rows.sort(key=lambda r: (order.get(r["state"], 9),
                             r["free"] if r["free"] is not None else 1 << 62))
    _storage_cache["all"] = (time.time(), rows)
    return {"studios": rows, "cached": False, "headline": _fleet_headline(rows)}


def _fleet_headline(rows: list) -> str:
    """The fleet's worst state, in a sentence, so the page answers the
    operator's question before the table is read (E1, 2026-08-16). The
    table stays whole beneath it — collapsing a healthy fleet to one line
    optimises for the day nothing is wrong, which is the day nobody opens
    this page."""
    if not rows:
        return "No live studios."
    n = len(rows)
    def count(state):
        return sum(1 for r in rows if r["state"] == state)
    refusing, tight = count("REFUSING"), count("TIGHT")
    dark, blind = count("UNREACHABLE"), count("CANNOT MEASURE")
    if refusing:
        worst = min((r for r in rows if r["state"] == "REFUSING"),
                    key=lambda r: r["free"] if r["free"] is not None else 0)
        return (f"{refusing} of {n} studios are REFUSING writes — worst is "
                f"{worst['studio']} at {_gb(worst['free'])} free.")
    if tight:
        worst = min((r for r in rows if r["state"] == "TIGHT"),
                    key=lambda r: r["free"] if r["free"] is not None else 0)
        return (f"{tight} of {n} studios are TIGHT — worst is "
                f"{worst['studio']} at {_gb(worst['free'])} free.")
    if dark or blind:
        bits = []
        if dark:
            bits.append(f"{dark} not answering")
        if blind:
            bits.append(f"{blind} answering but unable to measure")
        return (f"Every studio that reported is OK, but {' and '.join(bits)}"
                f" — nothing is known about {dark + blind} of {n}.")
    return f"All {n} studios OK."


@app.get("/admin/railway-capabilities")
def admin_railway_capabilities(request: Request, token: str = ""):
    """What Railway's API offers for volumes. Read-only introspection with
    a fixed query — asked because one studio's volume is far smaller than
    another's and the fix depends on whether it can be grown from here."""
    _admin_gate(request, token)
    from . import railway
    if not settings.railway_configured():
        return {"configured": False}
    try:
        return {"configured": True, **railway.volume_capabilities()}
    except Exception as e:
        return {"configured": True, "error": str(e)[:400]}


@app.get("/admin/wildcard")
def admin_wildcard(request: Request, token: str = "", attach: str = ""):
    """One-time ops tool for the wildcard tenant router: list the Railway
    project's services, and with ?attach=<service_id> attach
    *.TENANT_DOMAIN_BASE to that service (the storefront), returning the
    DNS records Railway wants. Replaces hunting through Railway's UI.
    Gated exactly like /admin/export; harmlessly idempotent — Railway
    rejects a duplicate attach with a stated error."""
    _admin_gate(request, token)
    if not (settings.railway_configured() and settings.TENANT_DOMAIN_BASE):
        raise HTTPException(503, "railway or TENANT_DOMAIN_BASE not configured")
    from . import railway
    out: dict = {"base": settings.TENANT_DOMAIN_BASE}
    try:
        out["services"] = railway.list_services()
        if attach:
            out["attached"] = f"*.{settings.TENANT_DOMAIN_BASE}"
            out["dns_records"] = railway.create_custom_domain_records(
                attach, f"*.{settings.TENANT_DOMAIN_BASE}")
    except railway.RailwayError as e:
        out["error"] = str(e)
    return out


@app.get("/admin/reconcile")
def admin_reconcile(request: Request, token: str = ""):
    """Run provisioner.reconcile() on demand — same gate as /admin/export.
    Ops use: after a DNS change, flip domain_live the moment the branded
    address serves instead of waiting for the next deploy or webhook."""
    _admin_gate(request, token)
    return provisioner.reconcile()


@app.get("/admin/tenants/update")
def admin_update_tenants(request: Request, token: str = "", status: int = 0):
    """Fleet update: rebuild every ACTIVE tenant studio from the current
    repo head. Same gate as /admin/export. Run after each product release
    (see DEPLOYMENT.md runbook) — the cloud edition promises updates land
    the day they ship. ?status=1 lists recent deployments per studio
    instead of triggering anything."""
    _admin_gate(request, token)
    if status:
        from sqlalchemy import select as _sel
        from . import railway
        out = {}
        with db.session() as s:
            for ws in s.scalars(_sel(db.Workspace).where(
                    db.Workspace.status == "ACTIVE")).all():
                try:
                    out[ws.subdomain or ws.railway_service_id] = (
                        railway.list_deployments(ws.railway_service_id))
                except railway.RailwayError as e:
                    out[ws.subdomain or ws.railway_service_id] = str(e)
        return out
    return provisioner.update_tenants()


@app.get("/admin/export")
def admin_export(request: Request, token: str = ""):
    """Entitlement-data backup: purchases, licenses, workspaces as JSON.
    Exists only when ADMIN_EXPORT_TOKEN is configured; fetch it on a
    schedule and keep the file — losing this data means losing the record
    of who owns what."""
    _admin_gate(request, token)
    def row(o, cols):
        return {c: (v.isoformat() if hasattr(v := getattr(o, c), "isoformat") else v)
                for c in cols}
    with db.session() as s:
        return {
            "purchases": [row(p, ("id", "kind", "tier", "email",
                                  "stripe_session_id", "stripe_customer_id",
                                  "stripe_subscription_id",
                                  "stripe_payment_intent", "status", "created_at"))
                          for p in s.scalars(select(db.Purchase)).all()],
            "licenses": [row(l, ("id", "purchase_id", "token",
                                 "downloads_used", "created_at"))
                         for l in s.scalars(select(db.License)).all()],
            "workspaces": [row(w, ("id", "purchase_id", "status", "subdomain", "railway_url", "domain_live", "access_token",
                                   "railway_service_id", "railway_volume_id",
                                   "url", "detail", "created_at"))
                           for w in s.scalars(select(db.Workspace)).all()],
        }


# ------------------------------------------------------------------ trials
# Two doors into the same product: a card-backed trial that converts
# itself, and an operator-granted code that expires on our clock. Both
# produce an ordinary cloud entitlement — see app/trials.py.


def _trial_context(request: Request, **extra) -> dict:
    """Everything the trial page needs to state its own conditions."""
    email = request.state.account_email
    held = False
    if email:
        with db.session() as s:
            held = trials.has_entitlement(s, email)
    ctx = {"trial_days": settings.TRIAL_DAYS,
           "trials_open": settings.trials_open(),
           # Each edition is offered only when its own price exists —
           # same readiness rule the pricing cards use.
           "trial_ready": {
               "personal": bool(settings.TRIAL_DAYS and settings.STRIPE_SECRET_KEY
                                and settings.STRIPE_PRICE_CLOUD_PERSONAL),
               "business": bool(settings.TRIAL_DAYS and settings.STRIPE_SECRET_KEY
                                and settings.STRIPE_PRICE_CLOUD_BUSINESS)},
           "email": email, "held": held,
           "prices": {
               "personal": billing.list_price(settings.STRIPE_PRICE_CLOUD_PERSONAL),
               "business": billing.list_price(settings.STRIPE_PRICE_CLOUD_BUSINESS)},
           "first_charge": billing.day(dt.datetime.utcnow() + dt.timedelta(
               days=settings.TRIAL_DAYS)),
           "code_prefix": trials.CODE_PREFIX}
    ctx.update(extra)
    return ctx


TRIAL_ERRORS = {
    **trials.REFUSALS,
    "closed": "Free trials aren’t open right now.",
    "edition": "That plan can’t be tried yet.",
}


@app.get("/trial")
def trial_page(request: Request, error: str = "", code: str = ""):
    return templates.TemplateResponse(request, "trial.html", _trial_context(
        request, error=TRIAL_ERRORS.get(error, ""), code=code[:32]))


@app.get("/trial/start")
@app.get("/trial/start/{plan}")
def trial_start(request: Request, plan: str = "cloud-personal"):
    """Card trial: an ordinary subscription that begins in trial. The
    payment method is captured now and Stripe converts on day N with no
    action from us — so the buyer's only decision at the end is whether
    to cancel, which is the honest shape for a trial that says it will
    charge. The plan's real price id is used; nothing separate exists."""
    if plan not in PLANS or PLANS[plan]["mode"] != "subscription":
        raise HTTPException(404)
    if not settings.trials_open():
        # Gates are stated, never errored (STORE_DESIGN_SYSTEM §5).
        return RedirectResponse("/trial?error=closed", status_code=303)
    price = PLANS[plan]["price"]()
    if not price:
        return RedirectResponse("/trial?error=edition", status_code=303)
    email = request.state.account_email
    try:
        checkout_session = stripe.checkout.Session.create(
            mode="subscription",
            line_items=[{"price": price, "quantity": 1}],
            # The card is taken now; nothing is charged until the trial
            # ends. Without this Stripe may skip collection entirely and
            # the conversion silently fails on day N.
            payment_method_collection="always",
            subscription_data={"trial_period_days": settings.TRIAL_DAYS},
            success_url=f"{settings.BASE_URL}/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{settings.BASE_URL}/trial",
            metadata={"plan": plan, "trial_days": str(settings.TRIAL_DAYS)},
            **({"customer_email": email} if email else {}),
        )
    except stripe.StripeError as e:
        raise HTTPException(503, f"Checkout is unavailable: "
                                 f"{getattr(e, 'user_message', None) or str(e)}")
    return RedirectResponse(checkout_session.url, status_code=303)


@app.post("/trial/redeem")
def trial_redeem(request: Request, background: BackgroundTasks,
                 code: str = Form("")):
    """Code trial: no payment method, no Stripe object — the operator
    granted this time deliberately. Redemption needs a signed-in account
    because the trial belongs to an identity, not to a browser."""
    email = request.state.account_email
    if not email:
        # Keep the code across the sign-in round trip; it redeems itself
        # the instant an identity exists (see _consume_trial_code).
        resp = RedirectResponse("/signin?trial=1", status_code=303)
        _stash_trial_code(resp, request, code)
        return resp
    with db.session() as s:
        try:
            purchase = trials.redeem(s, code, email)
        except trials.TrialError as e:
            return RedirectResponse(
                f"/trial?error={e.why}&code={quote(code.strip()[:32])}",
                status_code=303)
        provisioner.ensure_workspace_row(s, purchase)
    background.add_task(provisioner.reconcile)
    return RedirectResponse("/account?trial=1", status_code=303)


def _admin_back(token: str, msg: str) -> str:
    """Admin forms return to the hub. A token-authenticated caller keeps
    carrying its token; an owner session needs nothing."""
    return f"/admin?ok={quote(msg)}" + (f"&token={quote(token)}" if token else "")


def _handle_new_card(customer_id: str) -> None:
    """Charge the customer's new card for each subscription they still have."""
    with db.session() as s:
        subs = list(s.scalars(select(db.Purchase.stripe_subscription_id).where(
            db.Purchase.stripe_customer_id == customer_id,
            db.Purchase.stripe_subscription_id != "",
            db.Purchase.status == "PAID"))) if customer_id else []
    for sub_id in subs:
        try:
            billing.use_new_card(sub_id)
        except stripe.StripeError as e:
            print(f"[billing] new card for {sub_id}: {e}", flush=True)


def _handle_subscription_updated(obj) -> dict | None:
    """Keep our copy of a subscription honest: a card trial's window, and
    whether the last payment went through.

    Stripe's subscription is the authority on all of it. Never touches
    entitlement: a conversion or a declined card does not change status, and
    only `customer.subscription.deleted` cancels. Returns what to tell the
    customer when a payment has failed.
    """
    sub_id = _sget(obj, "id") or ""
    if not sub_id:
        return None
    trial_end = _sget(obj, "trial_end")
    sub_status = _sget(obj, "status") or ""
    billing.forget(sub_id)
    with db.session() as s:
        purchase = s.scalar(select(db.Purchase).where(
            db.Purchase.stripe_subscription_id == sub_id))
        if not purchase:
            return None
        purchase.stripe_status = sub_status[:24]
        if sub_status == "trialing" and trial_end:
            purchase.trial_kind = "card"
            purchase.trial_ends_at = dt.datetime.utcfromtimestamp(int(trial_end))
        elif sub_status in ("active", "past_due", "unpaid"):
            purchase.trial_kind = ""
            purchase.trial_ends_at = None
        told = None
        if sub_status in billing.FAILED:
            # The event is a snapshot; ask what is true now, for the card
            # that was declined and when it is tried again.
            facts = billing.subscription(sub_id) or {}
            if facts:
                billing.note(purchase, facts)
            told = {"purchase_id": purchase.id,
                    "invoice": facts.get("invoice", "")
                    or str(_sget(obj, "latest_invoice") or ""),
                    "card": facts.get("card", ""), "due": facts.get("due")}
        else:
            purchase.payment_due_at = None
        s.commit()
        return told


@app.get("/admin/trials")
def admin_trials(request: Request, token: str = ""):
    """The trial console moved into the one admin page; the old address
    keeps working because it is in the runbook."""
    _admin_gate(request, token)
    return RedirectResponse("/admin" + (f"?token={quote(token)}" if token else ""),
                            status_code=303)


@app.post("/admin/trials/new")
def admin_trials_new(request: Request, token: str = Form(""),
                     days: int = Form(14), tier: str = Form("personal"),
                     max_uses: int = Form(1), valid_days: str = Form("0"),
                     valid_days_custom: int = Form(0),
                     note: str = Form("")):
    """`valid_days` is the code's own shelf life, counted from minting —
    a different clock from `days`, which is the trial's length counted
    from redemption. "custom" defers to the number beside the picker."""
    _admin_gate(request, token)
    if str(valid_days).strip().lower() == "custom":
        shelf = max(0, int(valid_days_custom or 0))
    else:
        try:
            shelf = max(0, int(valid_days or 0))
        except ValueError:
            shelf = 0  # an unparseable pick means no expiry, never a 500
    shelf = min(shelf, settings.TRIAL_CODE_MAX_DAYS)
    with db.session() as s:
        trials.create_code(s, days=days, tier=tier, max_uses=max_uses,
                           note=note, valid_days=shelf)
    return RedirectResponse(_admin_back(token, "code minted"),
                            status_code=303)


@app.post("/admin/trials/disable")
def admin_trials_disable(request: Request, token: str = Form(""),
                         code: str = Form("")):
    """Withdraw a code. Trials already redeemed from it are untouched —
    ending someone's granted time is a separate, deliberate act."""
    _admin_gate(request, token)
    with db.session() as s:
        row = s.scalar(select(db.TrialCode).where(
            db.TrialCode.code == trials.normalize(code)))
        if row:
            row.disabled = 1
            s.commit()
    return RedirectResponse(_admin_back(token, "code withdrawn"),
                            status_code=303)


@app.post("/admin/trials/end")
def admin_trials_end(request: Request, background: BackgroundTasks,
                     token: str = Form(""), email: str = Form("")):
    """End a code trial now — the studio is revoked on the next reconcile
    (which this schedules). Card trials are never ended here: Stripe owns
    a subscription with a payment method on it."""
    _admin_gate(request, token)
    with db.session() as s:
        for p in s.scalars(select(db.Purchase).where(
                db.Purchase.email == email.strip().lower(),
                db.Purchase.trial_kind == "code",
                db.Purchase.status == "PAID")).all():
            p.status = "EXPIRED"
            # The 30 days to get it back run from today, not the old date.
            p.trial_ends_at = min(p.trial_ends_at or dt.datetime.utcnow(),
                                  dt.datetime.utcnow())
        s.commit()
    background.add_task(provisioner.reconcile)
    return RedirectResponse(_admin_back(token, "trial ended"),
                            status_code=303)


@app.post("/stripe/webhook")
async def stripe_webhook(request: Request, background: BackgroundTasks):
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, sig, settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "invalid signature")

    if event["type"] in ("checkout.session.completed",
                         "checkout.session.async_payment_succeeded"):
        checkout_session = stripe.checkout.Session.retrieve(
            event["data"]["object"]["id"])
        # completed fires even for delayed-payment methods still pending —
        # fulfilling would hand out licenses for money that never arrives.
        # Unpaid sessions wait for async_payment_succeeded.
        if checkout_session.payment_status in ("paid", "no_payment_required"):
            _after_buying(_fulfill(checkout_session), background)
    elif event["type"] in ("charge.refunded", "charge.dispute.created"):
        obj = event["data"]["object"]
        pi = _sget(obj, "payment_intent") or ""
        # charge.refunded also fires for a PARTIAL refund, which is a
        # goodwill gesture, not the end of the license. Stripe sets
        # `refunded` only once the whole charge has gone back.
        if event["type"] == "charge.refunded" and not _sget(obj, "refunded", False):
            pi = ""
        if pi:
            with db.session() as s:
                purchase = s.scalar(select(db.Purchase).where(
                    db.Purchase.stripe_payment_intent == pi))
                if purchase and purchase.status == "PAID":
                    purchase.status = "REFUNDED"
                    s.commit()
            # Download gate reads status; cloud studios get revoked.
            background.add_task(provisioner.reconcile)
    elif event["type"] == "customer.subscription.updated":
        failed = await run_in_threadpool(_handle_subscription_updated,
                                         event["data"]["object"])
        if failed:
            background.add_task(letters.payment_failed, **failed)
    elif event["type"] == "customer.updated":
        # Only when the card itself changed. Someone who changes it at Stripe
        # and closes the page never comes back through /card/done.
        before = _sget(event["data"], "previous_attributes")
        if _sget(_sget(before, "invoice_settings"), "default_payment_method",
                 "none") != "none":
            await run_in_threadpool(_handle_new_card, event["data"]["object"]["id"])
    elif event["type"] == "customer.subscription.deleted":
        sub_id = event["data"]["object"]["id"]
        with db.session() as s:
            purchase = s.scalar(select(db.Purchase).where(
                db.Purchase.stripe_subscription_id == sub_id))
            if purchase:
                purchase.status = "CANCELED"
                s.commit()
        background.add_task(provisioner.reconcile)
    return {"received": True}


# The public ASGI entrypoint. `store` is the FastAPI storefront; `app` —
# what uvicorn serves — wraps it in the wildcard tenant router, so
# *.TENANT_DOMAIN_BASE studio hosts proxy to their tenant service and
# every storefront host passes straight through (see tenant_proxy.py).
from .tenant_proxy import TenantProxy  # noqa: E402

store = app
app = TenantProxy(store)
