"""Cloud workspace provisioning — purchases in, workspaces out.

The `purchases` table is the entitlement truth: every PAID cloud purchase
deserves an ACTIVE workspace; every CANCELED one gets its workspace
revoked. `reconcile()` converges reality toward that statement and is safe
to run any time, from anywhere (startup, after fulfillment, after webhook
events) — every step is idempotent and every failure lands on the
workspace row as a stated detail, never a crash.

The Railway client is injected so tests drive the whole machine with a
fake; missing Railway config is a first-class state (workspaces queue as
PENDING with the condition stated).
"""
from __future__ import annotations

import datetime as dt
import re
import secrets
import threading
import time

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError

from . import db, railway as railway_client, settings

MOUNT_PATH = "/workspace"

# --- studio naming --------------------------------------------------------
# A studio's subdomain is buyer-claimed (the Slack model); until claimed it
# carries a random two-word slug — never the bare purchase number, which
# would publish the customer count in certificate-transparency logs.

RESERVED_SUBDOMAINS = {
    "www", "api", "app", "apps", "mail", "smtp", "imap", "admin", "store",
    "shop", "status", "docs", "help", "support", "blog", "cdn", "static",
    "assets", "studio", "studios", "screenboard", "billing", "account",
    "accounts", "auth", "login", "signup", "download", "downloads", "dev",
    "staging", "test", "demo", "ftp", "ns1", "ns2",
}

_ADJ = ("amber", "brass", "cedar", "cobalt", "copper", "crimson", "ember",
        "flint", "gilded", "granite", "indigo", "iron", "ivory", "jade",
        "lunar", "mesa", "noble", "ochre", "onyx", "opal", "quartz", "raven",
        "saffron", "sable", "silver", "slate", "solar", "sterling", "stone",
        "summit", "timber", "topaz", "umber", "velvet", "walnut", "winter")
_NOUN = ("anvil", "atlas", "banner", "beacon", "canyon", "circuit", "comet",
         "compass", "crane", "delta", "engine", "falcon", "forge", "frame",
         "gantry", "hangar", "kestrel", "lantern", "ledger", "loom",
         "meadow", "orbit", "otter", "panther", "pillar", "prairie",
         "quarry", "ridge", "rocket", "saddle", "signal", "spur", "vault",
         "willow", "wren")

_SUBDOMAIN_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])\Z")


def is_random_slug(name: str) -> bool:
    """True while a studio still wears its auto-assigned adjective-noun
    slug — the account page says "Claim name" then, "Rename" after. A
    buyer who deliberately claims a wordlist pair reads as unclaimed;
    harmless, the button still renames."""
    parts = name.split("-")
    if len(parts) == 3 and parts[2].isdigit():
        parts = parts[:2]
    return len(parts) == 2 and parts[0] in _ADJ and parts[1] in _NOUN


def valid_subdomain(name: str) -> bool:
    return bool(_SUBDOMAIN_RE.fullmatch(name)) and name not in RESERVED_SUBDOMAINS


def slug(text: str) -> str:
    """What a typed name becomes. account.js does the same as you type."""
    text = re.sub(r"[\s_.]+", "-", (text or "").lower())
    text = re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "", text))
    return text.strip("-")[:63].strip("-")


def name_problem(s, name: str, ws_id: int = 0) -> str:
    """Why a studio may not take this name: "short", "taken", or ""."""
    if len(name) < 2:
        return "short"
    if not valid_subdomain(name):
        return "taken"   # reserved; to the person asking it is the same thing
    holder = s.scalar(select(db.Workspace).where(
        db.Workspace.subdomain == name, db.Workspace.id != ws_id))
    return "taken" if holder else ""


def random_subdomain(s) -> str:
    """An unclaimed studio's slug: adjective-noun, digits appended only on
    collision. Checked against the table so it is unique at assignment."""
    for _ in range(64):
        slug = f"{secrets.choice(_ADJ)}-{secrets.choice(_NOUN)}"
        if _ != 0:
            slug += f"-{secrets.randbelow(90) + 10}"
        taken = s.scalar(select(db.Workspace).where(
            db.Workspace.subdomain == slug))
        if not taken and slug not in RESERVED_SUBDOMAINS:
            return slug
    return f"studio-{secrets.token_hex(4)}"
START_COMMAND = "uvicorn app.main:app --host 0.0.0.0 --port $PORT"
NOT_CONFIGURED = ("Railway provisioning is not configured — set "
                  "RAILWAY_PROJECT_TOKEN (from the tenants project's "
                  "Settings → Tokens)")


def ensure_workspace_row(s, purchase: db.Purchase) -> db.Workspace:
    """One workspace row per cloud purchase, created PENDING. Idempotent."""
    ws = s.scalar(select(db.Workspace).where(
        db.Workspace.purchase_id == purchase.id))
    if ws is None:
        for _ in range(3):  # random slug can race the unique index
            ws = db.Workspace(purchase_id=purchase.id,
                              subdomain=random_subdomain(s),
                              detail="" if settings.railway_configured()
                              else NOT_CONFIGURED)
            s.add(ws)
            try:
                s.commit()
                break
            except IntegrityError:
                s.rollback()
                existing = s.scalar(select(db.Workspace).where(
                    db.Workspace.purchase_id == purchase.id))
                if existing:  # concurrent fulfill won the row itself
                    return existing
        s.refresh(ws)
    return ws


def reopen(s, ws: db.Workspace) -> None:
    """A studio that was closed is paid for again. Queue it to be built on
    the volume it left behind, under its old name if nobody took it. The
    token and the at-rest key are the row's own, so the work opens as it was.
    Does not commit."""
    ws.status = "PENDING"
    ws.build_started_at = dt.datetime.utcnow()
    ws.railway_service_id = ""
    ws.url = ws.railway_url = ""   # both named the deleted service
    ws.domain_live = 0
    ws.reattach = 1 if ws.railway_volume_id else 0
    ws.detail = ""
    if not ws.subdomain:
        old = ws.prev_subdomain
        ws.subdomain = (old if old and not name_problem(s, old, ws.id)
                        else random_subdomain(s))
        if ws.subdomain == old:
            ws.prev_subdomain = ""


def _is_owner(purchase: db.Purchase) -> bool:
    return (purchase.email or "").strip().lower() in settings.OWNER_EMAILS


def _provision(s, ws: db.Workspace, purchase: db.Purchase, railway) -> None:
    """Build the tenant service. Any exception marks the row FAILED with
    the error; reconcile retries on its next run."""
    try:
        name = f"tenant-{purchase.id}-{purchase.tier or 'personal'}"
        if not ws.railway_service_id:
            ws.railway_service_id = railway.create_service(name)
            s.commit()
        if not ws.railway_volume_id:
            ws.railway_volume_id = railway.create_volume(
                ws.railway_service_id, MOUNT_PATH)
            s.commit()
        if ws.reattach:
            railway.attach_volume(ws.railway_volume_id,
                                  ws.railway_service_id, MOUNT_PATH)
            ws.reattach = 0
            s.commit()
        _ensure_secret_key(s, ws)
        variables = {
            "SCREENBOARD_HOME": MOUNT_PATH,
            "SCREENBOARD_ACCESS_TOKEN": ws.access_token,
            # Wraps the studio's API keys on its volume. Deliberately a
            # variable, not a file — the volume must not carry the key that
            # opens it.
            "SCREENBOARD_SECRET_KEY": ws.secret_key,
            # Railway's edge proxies every request; uvicorn must trust its
            # X-Forwarded-Proto so cookies see the real (https) scheme.
            "FORWARDED_ALLOW_IPS": "*",
        }
        if _is_owner(purchase):
            # Debug tools exist only on the store owner's own studios —
            # linked to the account, never shipped to customers.
            variables["SCREENBOARD_DEBUG_TOOLS"] = "1"
        railway.upsert_variables(ws.railway_service_id, variables)
        railway.set_start_command(ws.railway_service_id, START_COMMAND)
        try:
            railway.configure_graceful_deploys(ws.railway_service_id)
        except Exception:
            pass  # a tenant without drain still works; next update retries
        if not ws.railway_url:
            # Never inferred from a branded url: a studio named while it is
            # being built has one before it has a real address.
            ws.railway_url = (ws.url if ws.url.endswith(".up.railway.app") else
                              f"https://{railway.create_domain(ws.railway_service_id)}")
            ws.url = ws.url or ws.railway_url
        railway.redeploy(ws.railway_service_id)
        ws.status = "ACTIVE"
        ws.detail = ""
        s.commit()
        _ensure_custom_domain(s, ws, purchase, railway)
        return
    except Exception as e:
        _say("build", ws, e)
        ws.status = "FAILED"
        ws.detail = str(e)[:600]
    s.commit()


def _domain_serves(domain: str) -> bool:
    """Does the branded address actually answer over TLS? A domain can be
    'attached' at Railway yet unverified (e.g. attached while DNS pointed
    elsewhere) — the edge then 404s and no certificate exists. Probing the
    tenant's open healthz is the truth."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"https://{domain}/api/healthz",
                                    timeout=8) as r:
            return r.status == 200
    except Exception:
        return False


def _ensure_custom_domain(s, ws: db.Workspace, purchase: db.Purchase,
                          railway) -> None:
    """Point the workspace at its branded address. The address is served
    by the storefront's wildcard router (*.TENANT_DOMAIN_BASE is attached
    to the storefront service ONCE — see docs/DEPLOYMENT.md), so claiming
    or renaming a studio needs no DNS work and no Railway domain calls.
    Per-tenant Railway custom domains are retired; any still attached
    from the earlier design are removed. Non-fatal by design: the
    railway.app URL keeps working regardless."""
    base = settings.TENANT_DOMAIN_BASE
    if not base or not ws.railway_service_id:
        return
    if not ws.subdomain:  # pre-naming workspaces get their slug here
        for _ in range(3):
            ws.subdomain = random_subdomain(s)
            try:
                s.commit()
                break
            except IntegrityError:
                s.rollback()
    try:
        for d in railway.list_custom_domains(ws.railway_service_id):
            railway.delete_custom_domain(d["id"])
        ws.detail = ""
    except Exception as e:
        ws.detail = f"legacy custom-domain cleanup pending: {str(e)[:400]}"
    new_url = f"https://{ws.subdomain}.{base}"
    if ws.url != new_url:
        ws.url = new_url
        ws.domain_live = 0  # the new address re-verifies before doors use it
    s.commit()
    try:
        # The tenant app redirects direct railway-host browser hits to
        # this address (stale-origin fix) — applies on the next rebuild.
        railway.upsert_variables(ws.railway_service_id,
                                 {"SCREENBOARD_PUBLIC_URL": new_url})
    except Exception:
        pass  # next reconcile retries


def _revoke(s, ws: db.Workspace, railway, reason: str = "") -> None:
    """Subscription gone → service deleted. REVOKED is only ever stamped
    after the delete succeeds — a terminal status on a still-running
    service would host it unbilled forever. The workspace row (and its
    token) is kept as the record of what existed; the subdomain is
    released so the name can be claimed again (REVOKED rows must not
    squat names the router already serves as unclaimed)."""
    try:
        if ws.railway_service_id:
            railway.delete_service(ws.railway_service_id)
            # Forgotten as soon as it is gone: a retry after the volume call
            # fails must not trip over a service that no longer exists.
            ws.railway_service_id = ""
            s.commit()
        if ws.erase_volume and ws.railway_volume_id:
            railway.delete_volume(ws.railway_volume_id)
            ws.railway_volume_id = ""
            reason = "canceled by the owner — service and volume deleted"
        ws.status = "REVOKED"
        # Released, but remembered: a trial that subscribes gets it back.
        ws.prev_subdomain = ws.subdomain or ws.prev_subdomain
        ws.subdomain = ""
        ws.detail = reason or "subscription canceled — service deleted"
    except Exception as e:
        _say("shutdown", ws, e)
        ws.detail = f"revoke failed, will retry: {str(e)[:500]}"
    s.commit()


def _ensure_secret_key(s, ws) -> str:
    """This studio's at-rest wrap key, generated once and never rotated
    here — rotating it would make every credential already stored on that
    volume unreadable, and the studio would silently lose its API keys."""
    if not ws.secret_key:
        import secrets as _secrets
        ws.secret_key = _secrets.token_urlsafe(32)
        s.commit()
    return ws.secret_key


def _say(what: str, ws: db.Workspace, why) -> None:
    """A Railway failure in the log, with its reason. It used to reach only
    the workspace row, so an expired token stopped every studio update for
    two months and the log said nothing but which studios (2026-12-27)."""
    print(f"[railway] {what} failed for "
          f"{ws.subdomain or ws.railway_service_id or ws.id} "
          f"(purchase {ws.purchase_id}): {str(why)[:400]}", flush=True)


def update_tenants(railway=railway_client) -> dict:
    """Push the current product build to every ACTIVE tenant studio —
    the cloud edition sells 'updates land the day they ship', and tenant
    services otherwise stay frozen on the build they were provisioned
    with. Per-service failures are recorded, never raised; a studio that
    misses an update catches it on the next run."""
    return _push_build(railway)[0]


def _push_build(railway, only: set[int] | None = None) -> tuple[dict, set[int]]:
    """The update itself, and the workspace ids that missed it."""
    import os
    sha = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "")
    out = {"updated": [], "failed": [], "commit": sha}
    missed: set[int] = set()
    if not settings.railway_configured():
        return out, missed
    with db.session() as s:
        active = s.scalars(select(db.Workspace).where(
            db.Workspace.status == "ACTIVE")).all()
        for ws in active:
            if not ws.railway_service_id:
                continue
            if only is not None and ws.id not in only:
                continue
            try:
                try:  # existing tenants gain graceful drain before the build
                    railway.configure_graceful_deploys(ws.railway_service_id)
                except Exception:
                    pass
                railway.deploy_latest(ws.railway_service_id, sha)
                out["updated"].append(ws.subdomain or ws.railway_service_id)
                if ws.detail.startswith("update failed"):
                    ws.detail = ""
                    s.commit()
            except Exception as e:
                _say("update", ws, e)
                missed.add(ws.id)
                ws.detail = f"update failed, will retry: {str(e)[:400]}"
                s.commit()
                out["failed"].append(ws.subdomain or ws.railway_service_id)
    return out, missed


# One auto-update at a time — concurrent boots (Railway restarts mid-
# deploy) would otherwise both trigger fleet rebuilds.
_fleet_lock = threading.Lock()
# Studios that missed the last update, for the clock to try again. None when
# nobody did.
_missed: dict | None = None


def _fleet_marker(s) -> str:
    st = s.get(db.FleetState, 1)
    return st.last_updated_sha if st is not None else ""


def _set_fleet_marker(s, sha: str) -> None:
    st = s.get(db.FleetState, 1)
    if st is None:
        s.add(db.FleetState(id=1, last_updated_sha=sha))
    else:
        st.last_updated_sha = sha
    s.commit()


def retry_missed_updates(railway=railway_client) -> dict:
    """Give the studios that missed an update another go, and only those: a
    whole-fleet run would rebuild the healthy ones every time. Backs off to
    hourly. Stands down if a newer release has reached the fleet since, so
    an old store that is still draining can never push studios backwards."""
    global _missed
    if _missed is None or time.monotonic() < _missed["next"]:
        return {}
    if not _fleet_lock.acquire(blocking=False):
        return {}
    try:
        with db.session() as s:
            if _fleet_marker(s) != _missed["marker"]:
                _missed = None
                return {}
        out, still = _push_build(railway, only=_missed["ids"])
        if still:
            wait = min(_RETRY_MAX, _missed["wait"] * 2)
            _missed.update(ids=still, wait=wait, next=time.monotonic() + wait)
        else:
            _missed = None
            with db.session() as s:
                _set_fleet_marker(s, out["commit"])
        return out
    finally:
        _fleet_lock.release()


def auto_update_tenants(railway=railway_client) -> dict:
    """Fleet auto-update on boot (user ruling 2026-08-12: "update
    automatically when you push changes"). Railway redeploys the
    storefront on every push to main; a freshly booted storefront that
    finds itself running a commit the fleet has not been pushed to runs
    the same update the /admin/tenants/update door runs — no operator,
    no token. The FleetState marker advances only when every studio
    updated cleanly; the clock retries the ones that missed it, and so
    does the next boot. Local
    runs and tests have no RAILWAY_GIT_COMMIT_SHA and skip."""
    import os
    global _missed
    sha = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "")
    if not sha or not settings.railway_configured():
        return {"skipped": "no commit sha or railway not configured"}
    if not _fleet_lock.acquire(blocking=False):
        return {"skipped": "auto-update already running"}
    try:
        with db.session() as s:
            marker = _fleet_marker(s)
            if marker == sha:
                return {"skipped": "fleet already on this commit",
                        "commit": sha}
        out, missed = _push_build(railway)
        if missed:
            _missed = {"ids": missed, "marker": marker, "wait": SWEEP_EVERY,
                       "next": time.monotonic() + SWEEP_EVERY}
        else:
            _missed = None
            with db.session() as s:
                _set_fleet_marker(s, sha)
        return out
    finally:
        _fleet_lock.release()


# reconcile() is spawned from startup, /success, the webhook, and studio
# naming — often concurrently. Every step is idempotent, but two runs
# interleaving through _provision can still double-create Railway
# resources, so one runs at a time. An overlapping call does not wait, but it
# is not lost either: it asks the running one to go round again. It used to
# just skip, so a purchase or a cancellation that landed mid-run waited for
# the next deploy to be noticed.
_reconcile_lock = threading.Lock()
_reconcile_again = threading.Event()


def reconcile(railway=railway_client) -> dict:
    """Converge workspaces toward the purchases table. Returns a small
    summary for logs/ops. Never raises."""
    out = {"provisioned": 0, "revoked": 0, "pending": 0, "failed": 0,
           "expired": 0}
    while True:
        # Set BEFORE trying the lock: if it is held, its holder has not yet
        # looked at the flag and will see this.
        _reconcile_again.set()
        if not _reconcile_lock.acquire(blocking=False):
            return {**out, "skipped": "reconcile already running"}
        try:
            _reconcile_again.clear()
            _reconcile(railway, out)
        finally:
            _reconcile_lock.release()
        if not _reconcile_again.is_set():
            return out


# The clock (2026-12-27). Everything else that runs reconcile is an event —
# a deploy, a purchase, a cancellation — so on a quiet week a lapsed code
# trial kept its studio running, and a studio that failed to build waited.
SWEEP_EVERY = 600            # seconds between looks at the table
_RETRY_MAX = 3600            # a row that keeps failing is tried hourly
_retry: dict[int, tuple[float, float]] = {}  # purchase id -> (not before, wait)


def _due(s) -> list[int]:
    """Cloud purchases whose studio is not in the state they call for.
    A healthy live studio is never in this list."""
    ended = db.Purchase.status.in_(("CANCELED", "REFUNDED", "EXPIRED"))
    return list(s.scalars(
        select(db.Purchase.id)
        .outerjoin(db.Workspace, db.Workspace.purchase_id == db.Purchase.id)
        .where(db.Purchase.kind == "cloud", or_(
            and_(db.Purchase.status == "PAID",
                 or_(db.Workspace.id.is_(None),
                     db.Workspace.status.in_(("PENDING", "FAILED", "REVOKED")))),
            and_(ended,
                 or_(db.Workspace.status.in_(("ACTIVE", "FAILED", "PENDING")),
                     and_(db.Workspace.erase_volume == 1,
                          db.Workspace.railway_volume_id != "")))))))


def sweep_due(railway=railway_client) -> dict:
    """One tick of the clock: end what has lapsed, build what is waiting,
    and touch nothing else. Deliberately NOT a full reconcile — that
    re-sends variables to every live studio, and doing so on a timer could
    restart studios people are working in."""
    from . import trials
    out = {"provisioned": 0, "revoked": 0, "pending": 0, "failed": 0,
           "expired": 0}
    if not _reconcile_lock.acquire(blocking=False):
        return {**out, "skipped": "reconcile already running"}
    try:
        now = time.monotonic()
        with db.session() as s:
            out["expired"] = len(trials.expire_due(s))
            due = _due(s)
        for gone in set(_retry) - set(due):
            del _retry[gone]
        ready = {i for i in due if _retry.get(i, (0.0, 0.0))[0] <= now}
        if ready:
            _reconcile(railway, out, only=ready)
            with db.session() as s:
                still = ready & set(_due(s))
            for i in still:
                wait = min(_RETRY_MAX,
                           _retry.get(i, (0.0, SWEEP_EVERY / 2))[1] * 2)
                _retry[i] = (now + wait, wait)
    finally:
        _reconcile_lock.release()
    if _reconcile_again.is_set():
        reconcile(railway)  # an event arrived mid-sweep and left it to us
    return out


def run_clock(stop: threading.Event, railway=railway_client) -> None:
    """Sweep every SWEEP_EVERY seconds until `stop` is set. The first sweep
    waits a full interval: startup runs its own reconcile."""
    while not stop.wait(SWEEP_EVERY):
        try:
            out = sweep_due(railway)
            if any(out.values()):
                print(f"[clock] {out}", flush=True)
        except Exception as e:  # a database blip must not end the clock
            print(f"[clock] sweep failed, will retry: {e}", flush=True)
        try:
            out = retry_missed_updates(railway)
            if out:
                print(f"[fleet] retry: {out}", flush=True)
        except Exception as e:
            print(f"[fleet] retry failed, will try again: {e}", flush=True)
        try:
            from . import letters
            letters.remind_trials()
        except Exception as e:
            print(f"[mail] trial reminders failed, will retry: {e}", flush=True)


def _reconcile(railway, out: dict, only: set[int] | None = None) -> dict:
    with db.session() as s:
        # Code trials have no external clock — nothing but this sweep will
        # ever end one. It runs FIRST so a trial that lapsed since the last
        # pass is revoked in the same run, not the next one.
        from . import trials
        expired = trials.expire_due(s)
        if expired:
            out["expired"] = len(expired)
        cloud = s.scalars(select(db.Purchase).where(
            db.Purchase.kind == "cloud")).all()
        for purchase in cloud:
            if only is not None and purchase.id not in only:
                continue
            if purchase.status == "CONVERTED":
                continue   # its studio belongs to the subscription now
            ws = ensure_workspace_row(s, purchase)
            if purchase.status == "PAID" and ws.status == "REVOKED":
                # Closed, then paid for: a lapsed trial that subscribed, or
                # one that subscribed in the moment it was being closed.
                reopen(s, ws)
                s.commit()
            if purchase.status == "PAID" and ws.status in ("PENDING", "FAILED"):
                if not settings.railway_configured():
                    ws.detail = NOT_CONFIGURED
                    s.commit()
                    out["pending"] += 1
                    continue
                _provision(s, ws, purchase, railway)
                out["provisioned" if ws.status == "ACTIVE" else "failed"] += 1
            elif purchase.status == "PAID" and ws.status == "ACTIVE":
                # Standing upgrades for live workspaces (e.g. a custom
                # domain base configured after they were built).
                if settings.railway_configured():
                    if not ws.railway_url:
                        try:  # backfill the reliable door for older rows
                            doors = railway.service_domains(ws.railway_service_id)
                            if doors:
                                ws.railway_url = f"https://{doors[0]}"
                                s.commit()
                            else:
                                _say("address lookup", ws,
                                     "Railway lists no address")
                        except Exception as e:
                            _say("address lookup", ws, e)
                    _ensure_custom_domain(s, ws, purchase, railway)
                    if _is_owner(purchase):
                        try:  # standing upgrade: owner studios gain the flag
                            railway.upsert_variables(ws.railway_service_id, {
                                "SCREENBOARD_DEBUG_TOOLS": "1"})
                        except Exception:
                            pass  # next reconcile retries
                    try:
                        # Standing upgrade (2026-08-23): the at-rest wrap
                        # key. _provision only runs for PENDING/FAILED, so
                        # without this every studio that already existed —
                        # which is all of them — would keep its API keys in
                        # plaintext on the volume and never say why.
                        # upsert is idempotent and the key never changes,
                        # so this is a no-op after the first reconcile.
                        railway.upsert_variables(ws.railway_service_id, {
                            "SCREENBOARD_SECRET_KEY": _ensure_secret_key(s, ws)})
                    except Exception:
                        pass  # next reconcile retries
                    # Doors must open before they are offered: the branded
                    # address unlocks in the UI only once it provably
                    # serves. Probe is read-only — never a re-attach.
                    if (not ws.domain_live and ws.url
                            and ws.url != ws.railway_url
                            and _domain_serves(ws.url.replace("https://", ""))):
                        ws.domain_live = 1
                        s.commit()
            elif (purchase.status in ("CANCELED", "REFUNDED", "EXPIRED")
                  and (ws.status in ("ACTIVE", "FAILED", "PENDING")
                       or (ws.erase_volume and ws.railway_volume_id))):
                if (ws.railway_service_id
                        or (ws.erase_volume and ws.railway_volume_id)):
                    if settings.railway_configured():
                        _revoke(s, ws, railway,
                                "trial ended — service deleted"
                                if purchase.status == "EXPIRED" else "")
                    else:
                        # A real service exists but Railway credentials are
                        # missing — REVOKED here would be terminal while the
                        # studio kept running unbilled. Stay put, say why.
                        ws.detail = ("cancel pending — " + NOT_CONFIGURED)
                        s.commit()
                else:
                    ws.status = "REVOKED"
                    ws.subdomain = ""
                    ws.detail = ("trial ended before provisioning"
                                 if purchase.status == "EXPIRED"
                                 else "subscription canceled before provisioning")
                    s.commit()
                if ws.status == "REVOKED":
                    out["revoked"] += 1
    return out
