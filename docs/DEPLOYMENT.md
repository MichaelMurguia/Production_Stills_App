# Deployment & Commerce — DevOps Reference

Written 2026-07-31 by the DevOps agent. This is the operational truth for how
this project is sold, hosted, and deployed. The app development agent must
read this before touching `storefront/` or anything deployment-related.

## Service registry (as of 2026-08-03)

Every external account this business runs on, why it exists, and where its
credentials live. Keep this table current when a service is added or
dropped. **Screenboard's services are deliberately separate from the
owner's other company** — SendGrid and the other org's Google Workspace are
NOT part of this project and must not be wired into it.

| Service | Role | Key facts | Credentials live |
|---|---|---|---|
| **GoDaddy** | Registrar + DNS for `screenboardstudio.com` | Records: `www` CNAME → Railway, `_railway-verify.www` TXT, Resend sending records, apex 301-forward → www. Free email forwarding NOT available on this domain | GoDaddy account |
| **Railway** (railway.com) | All hosting | Project "studioboards": storefront service (root dir `storefront`) + Postgres. Separate tenants project for cloud studios (project token). Deploys on push to `main`; usage-billed. **Per tenant: ~$0.60/mo compute (flat, worked in or not) plus $0.15/GB-mo for its volume, which is the line that actually grows — measured 2026-09-19, see `docs/TENANT_COST_FINDINGS.md`** | Railway dashboard; every app secret is a service Variable |
| **GitHub** | Repo + CI | `MichaelMurguia/Production_Stills_App`; Actions run both suites + release-zip + verify-deploy on every push; Railway watches `main` | GitHub account |
| **Stripe** | All payments | Live + sandbox are parallel universes: 4 products each, webhook endpoint each (`/stripe/webhook`). Sole-proprietor activation. TODO: set support email to `support@screenboardstudio.com` | Keys in Railway variables only |
| **Resend** | OUTBOUND transactional mail only (magic links, license recovery) — sends as `no-reply@`; **cannot receive mail** | Domain verified via GoDaddy DNS. **TODO: rotate the API key (exposed in a chat transcript 2026-08-03)** — new key → Railway `SMTP_PASS` → delete old | Key in Railway `SMTP_PASS` |
| **Google Cloud** | "Continue with Google" sign-in (OIDC) | OAuth web client, redirect `…/auth/google/callback` | `GOOGLE_CLIENT_ID/SECRET` in Railway |
| **Zoho Mail** (setup IN PROGRESS) | INBOUND mail — the human inbox | **Mail Lite purchased ($1/user/mo)**, own org, signup under the owner's personal address; `info@` is the mailbox, `help@`/`support@` to be aliases; destination workflow is forward-to-Gmail + Gmail Send-as via Zoho SMTP. Stalled at: Zoho refusing SMTP ("not available for your account") — the Mail Lite license is likely unassigned to the user. See "Open operational items" | Zoho account (Screenboard-owned) |
| **OpenRouter / fal.ai / OpenAI / Google AI Studio** | Owner's OWN render/narrative keys for the house studio and testing | These are BYOK app credentials, not business infrastructure — every customer brings their own. Never in the repo; live in each install's `settings.json`/`connectors.json` | Per-install, owner's accounts |

Renewal/billing sanity: GoDaddy (annual domain), Railway (monthly usage),
Stripe (per-transaction), Zoho Mail Lite ($1/user/mo),
Resend/GitHub/Google Cloud (free tiers at current volume).

## Open operational items (parked 2026-08-03)

**Email completion** — where it stopped and the exact remaining steps:

1. Zoho admin (mailadmin.zoho.com) → Subscription: confirm Mail Lite is
   active, then Users → `info@` → assign the Mail Lite license (buying
   and assigning are separate — the "SMTP not available for your
   account" error is this).
2. Zoho Mail → Settings → Mail Accounts → POP/IMAP → enable IMAP access.
3. Confirm GoDaddy has Zoho's 3 MX records on `@` (mx/10, mx2/20,
   mx3/50) + SPF merged + DKIM; test-mail `info@` lands in Zoho.
4. Zoho forwarding → owner's Gmail (verify code, keep copy in Zoho).
5. Gmail → Send mail as `info@screenboardstudio.com` via `smtp.zoho.com`
   :465 (app password if MFA). Fallback if Zoho SMTP keeps refusing:
   `smtp.resend.com`:465 user `resend` + the ROTATED key.
6. Aliases `help@` + `support@` on the `info@` user; test all three.
7. Stripe (live) → Business details → support email =
   `support@screenboardstudio.com`.

**Standing security item:** rotate the Resend API key (exposed in a chat
transcript 2026-08-03): Resend → new key → Railway `SMTP_PASS` → delete
old key.

**Resolved 2026-08-12:** the tenant fleet now updates itself on every
push (see "The tenant fleet updates itself" below) — the parked manual
fleet-update item is gone. Product roadmap items live in
CONNECTORS_PLAN.md (N5 on demand, N6 truth pass, fal starter set,
Role-01 Gemini fix, narrative-via-OpenRouter).

## The product

Screenboard Studio itself is the product, sold to other filmmakers two ways,
each in a Personal and a Business tier (four SKUs total, one Stripe product
each — prices as of 2026-08-01: $119 / $249.99 one-time, $9.99 / $29.99
monthly):

1. **Download license** — one-time Stripe payment; buyer receives a license
   token and downloads a packaged release zip. Runs on their hardware with
   their own render-engine API keys.
2. **Cloud subscription** — monthly Stripe subscription for a hosted
   workspace. Billing works today; workspace provisioning is NOT built yet
   (see "Not built" below).

Plan slugs are `download-personal`, `download-business`, `cloud-personal`,
`cloud-business` (checkout URLs and session metadata); the purchase row
stores kind and tier separately. **Displayed prices are hardcoded in
`storefront/app/templates/index.html` — changing a price in Stripe requires
updating that template in the same change.**

## The two-app architecture — the one rule that must never break

```
Production_Stills_App/          this repo
├── app/          INTERNAL — Screenboard Studio itself. Local tool.
│                 Holds user API keys (data/settings.json), screenplay,
│                 canon. NEVER deployed. No public exposure, ever.
└── storefront/   PUBLIC — the sales site. FastAPI + SQLAlchemy + Stripe.
                  Deploys to Railway. Contains no pipeline code and reads
                  nothing from app/ or data/ at runtime.
```

The boundary is enforced by Railway's **Root Directory = `storefront`**
setting: the deployed service builds and serves only that folder. Do not add
imports from `storefront/` into `app/` or vice versa. Do not "conveniently"
serve internal data from the storefront.

## Hosting

- **Provider:** Railway (railway.com), account owned by the user, GitHub repo
  attached. Deploys trigger on push to `main`.
- **Service config:** Root Directory `storefront`; build is Nixpacks
  (auto-detects Python); start command lives in `storefront/railway.json`
  (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- **Database:** Railway Postgres plugin, which injects `DATABASE_URL`.
  Locally the storefront falls back to SQLite (`storefront/storefront.db`,
  gitignored). `settings._db_url` rewrites Railway's `postgres://` / `postgresql://`
  to `postgresql+psycopg2://` — do not remove that shim. The driver must be
  named: SQLAlchemy 2.1 defaults to psycopg 3, which is not installed, and
  the store crash-looped 2026-10-12 → 10-18 on `No module named 'psycopg'`.
- **Logs/CLI:** `railway logs` after `railway link`. Rollback = redeploy a
  previous deployment from the Railway dashboard.

## Environment variables (set in Railway → service → Variables)

| Variable | Purpose |
|---|---|
| `STRIPE_SECRET_KEY` | Stripe API key (test key until launch) |
| `STRIPE_WEBHOOK_SECRET` | Signing secret for the webhook endpoint |
| `STRIPE_PRICE_DOWNLOAD_PERSONAL` | Price ID, one-time, "Screenboard Studio Download Personal" ($119) |
| `STRIPE_PRICE_DOWNLOAD_BUSINESS` | Price ID, one-time, "Screenboard Studio Download Business" ($249.99) |
| `STRIPE_PRICE_CLOUD_PERSONAL` | Price ID, monthly, "Screenboard Studio Cloud Personal" ($9.99/mo) |
| `STRIPE_PRICE_CLOUD_BUSINESS` | Price ID, monthly, "Screenboard Studio Cloud Business" ($29.99/mo) |
| `BASE_URL` | Public URL of the storefront, no trailing slash |
| `DATABASE_URL` | Injected by Railway Postgres; local default SQLite |
| `DOWNLOAD_FILE` | Optional override for the release zip path |
| `RAILWAY_PROJECT_TOKEN` | PREFERRED — a project token from the tenants project (Settings → Tokens). Scoped to that project only; project/environment ids resolve from it, so nothing else is needed |
| `RAILWAY_API_TOKEN` | Alternative: account token (Bearer auth); requires `RAILWAY_PROJECT_ID` too |
| `RAILWAY_PROJECT_ID` | Railway project that holds tenant workspaces (recommend a dedicated "screenboard-tenants" project) |
| `RAILWAY_ENVIRONMENT_ID` | OPTIONAL — auto-resolved ("production" by name, else the only environment); set only to override |
| `TENANT_REPO` | GitHub repo tenant services deploy from (default `MichaelMurguia/Production_Stills_App`) |
| `TENANT_BRANCH` | Branch tenants deploy (default `main`) |
| `TENANT_DOMAIN_BASE` | e.g. `screenboardstudio.com` — studios live at `<name>.<base>`, served by the **wildcard tenant router** built into the storefront (`app/tenant_proxy.py`): the storefront reverse-proxies each studio host to that tenant's `*.up.railway.app` service. **One-time setup, never per customer:** in the Railway dashboard attach the custom domain `*.<base>` to the STOREFRONT service (Settings → Networking) and create the DNS records Railway prints — the wildcard CNAME and, for the wildcard certificate, the `_acme-challenge` record it asks for. After that, claiming or renaming a studio is live the moment the row commits: no DNS, no certificates, no Railway domain calls, no per-service domain caps. Reconcile deletes any legacy per-tenant custom domains left from the pre-router design. The `railway.app` URL keeps working throughout, and account/success buttons keep using it until the branded address passes the health probe (`domain_live`) |

| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` / `SMTP_FROM` | Transactional mail for `/recover` AND magic-link sign-in (any SMTP endpoint — Resend/Postmark/SES). Unset → both state the gate |
| `PREVIEW_PASSWORD` | Pre-launch gate: while set, every store page serves the coming-soon overlay until this password is entered (signed 30-day cookie). Tenant studios, `/stripe/webhook`, `/healthz`, `/admin/*` and `/api/site-text` are never gated. Unset → site fully open |
| `OWNER_EMAILS` | Comma-separated store-owner account emails. Studios purchased under these addresses are provisioned with `SCREENBOARD_DEBUG_TOOLS=1` — the in-app Debug tools (mock engine, page-text edit) exist only there; customer studios and shipped zips never have them. Unset → no studio gets debug tools |
| `ADMIN_EXPORT_TOKEN` | Long random value enabling the `/admin/*` endpoints (export, reconcile, wildcard, tenants/update). Send it as `Authorization: Bearer <token>` (preferred — query `?token=…` still works but lands in access logs). Unset → the endpoints 404 |

Tenant services additionally get `FORWARDED_ALLOW_IPS=*` from the
provisioner so uvicorn trusts Railway's `X-Forwarded-Proto` and the
workspace session cookie is marked Secure. Existing tenants pick it up
on the next provision sweep; the app also forces Secure whenever it
detects Railway.
| `SESSION_SECRET` | Long random value signing account-session cookies. Unset → per-boot secret (sessions reset each deploy) — set in production |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | "Continue with Google" (OIDC). Create at console.cloud.google.com → Credentials → OAuth client (web) with redirect URI `https://www.screenboardstudio.com/auth/google/callback`. Unset → the button hides; magic links still work |

All provisioning variables are optional: while unset, cloud purchases
queue as PENDING workspaces with the condition stated on the row — nothing
crashes, and the success page honestly says the workspace is being
prepared. The SMTP and export variables are likewise optional gates.

## Transactional mail

`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`. Unset →
`mailer.configured()` is False and the sign-in/recovery pages render the
stated gate instead of failing.

**The port decides the handshake, and getting it wrong looks exactly like
a dead host.** Port **465** is implicit TLS — the server speaks TLS from
the first byte, so the client must open `SMTP_SSL` and must NOT call
`starttls()`. Ports **587** and **25** are plaintext-then-STARTTLS.
Calling `starttls()` against 465 hangs until the timeout and surfaces as
`Connection unexpectedly closed: timed out`, which says nothing about the
real cause. This shipped broken and cost a 20-second sign-in that never
delivered (2026-08-06); `mailer.send()` now picks by port. Note also that
many cloud hosts block outbound **25** entirely — prefer 587 or 465.

**Diagnosing it:** `/admin` → OPERATIONS → **Send a test email** runs the
real code path to the signed-in owner's address and reports the SMTP
error verbatim, including the host, port and handshake attempted. The
same block lists the last 10 sends with their outcome. This exists
because visitor-facing responses are deliberately uniform — a magic link
that fails looks identical to one that succeeds, by design, so the owner
needs a window that visitors do not get. The log is in memory and clears
on deploy; addresses are masked in it.

Both mail sends run as background tasks: the response goes out first and
the SMTP round trip happens after, so a slow or dead mail host can never
hold a page open again.

## Trials (built 2026-08-06)

Two doors, both landing on an ordinary cloud studio. See
`docs/WEBAPP_GUIDE.md` for how they work; this is what to set and how to
run them.

| Variable | Default | What it does |
|---|---|---|
| `TRIAL_DAYS` | `5` | Length of the card-backed trial. **`0` closes card trials** — the store still sells normally and the page states the gate. |
| `TRIAL_CODE_MAX_DAYS` | `365` | Ceiling on a minted code, so a typo in the console cannot grant a decade. |

Card trials need nothing else: they run on `STRIPE_PRICE_CLOUD_*`, the
same price ids the paid plans use. Stripe must be able to reach the
webhook (already configured) — add **`customer.subscription.updated`** to
the endpoint's event list. It records the trial's date and conversion, and
it is what tells the store **a payment failed**: without it no failed-payment
email goes out and the account page learns of it only when Stripe is read.
Entitlement is unaffected either way.

**Granting a free trial by hand** (the operator flow):

1. Open `https://www.screenboardstudio.com/admin`. **Signed in with an
   `OWNER_EMAILS` account, no token is needed** — an `ADMIN` link appears
   in the header, left of your avatar. Otherwise append
   `?token=$ADMIN_EXPORT_TOKEN` (or send it as a bearer header). The old
   `/admin/trials` address redirects here.
2. Mint a code: days of access, edition, how many times it may be
   redeemed, optional shelf life for the code itself, and a note saying
   who it is for — the note is the only record of *why*, so write it.
3. Send the person the code and `https://www.screenboardstudio.com/trial`.
   They sign in (Google or a mailed link), paste the code, and their
   studio provisions like any purchase.
4. The console's second table shows every trial, its days left, and its
   studio. **End now** expires a code trial immediately (the studio is
   revoked on the next reconcile, which that button schedules).
   **Withdraw** disables a code without touching trials already redeemed
   from it.

A code trial ends on our clock: the store checks every ten minutes, and
`reconcile()` also sweeps on every run (startup, webhook,
`/admin/reconcile`, naming). When a check does something the log says
`[clock]` and what. A card trial ends on
Stripe's — never end one from here; cancel it in Stripe if you must.

## Cancellation (2026-12-27)

Customers cancel from `/account`, which offers their archives before it
deletes anything. The store opens Stripe's portal with **its own
configuration, which has canceling turned off**, so the portal's default
settings in Stripe do not matter to it. A volume deleted by
our flow can be restored for 48 hours from the link Railway mails to the
account holder; after that it is gone. A volume left behind by a studio ended
any other way stays in the tenants project, and is billed, until removed by
hand. **Do not remove a lapsed trial's volume inside 30 days**: the account
page promises the work back if they subscribe, and `volumeAttach` puts that
volume on the new service. A partial refund changes nothing. A full refund ends a download
license; it does not end a cloud subscription.

## House entitlements (decided 2026-08-03)

Rows whose `stripe_session_id` starts `cs_test_` are the owner's sandbox-era
purchases, kept deliberately: the test-era cloud workspace is the **house
studio** — the owner's own instance holding tutorial and example projects.
Do NOT cancel, revoke, or "clean up" these rows or that tenant service; the
`cs_test_`/`cs_live_` prefix is the permanent discriminator (exclude
`cs_test_` from any revenue counting). Its sandbox subscription can no
longer emit processable webhooks (live signing secret), which is fine — the
house studio is permanent until deliberately removed. Open risk: tenant
volumes have no backup yet; the house studio's tutorial content shares that
exposure (see "Not built").

## Data safety (tier A, 2026-08-01)

The `purchases`/`licenses`/`workspaces` tables are the entitlement truth —
losing them means losing the record of who owns what. Two layers:

1. **Railway Postgres backups** — confirm the plugin's backup policy in the
   Railway dashboard (Database → Backups) and enable scheduled backups if
   they aren't on. This is a dashboard setting; do it once at go-live.
2. **App-level export** — set `ADMIN_EXPORT_TOKEN`, then fetch
   `https://www.screenboardstudio.com/admin/export?token=…` on a schedule
   (weekly cron, or by hand after each sale while volume is low) and keep
   the JSON somewhere safe. Wrong or missing token → 404; the endpoint
   never exists until configured.

## CI

`.github/workflows/ci.yml` runs both suites on every push and PR — in
isolated per-surface environments with a storefront boot-import check (the
2026-08-01 502 was a dependency masked by a shared install; isolation makes
that class turn red in CI). Railway deploys `main` on push regardless (it
cannot wait for CI) — so the standing rule is: suites green locally before
pushing to `main`, and a red X on `main` means roll back (Railway
dashboard → previous deployment) or fix forward immediately.

**Every deploy is verified automatically:** the `verify-deploy` job (main
pushes only) waits up to 10 minutes for `/healthz` to serve the pushed
commit, then probes `/`, `/terms`, `/privacy`, `/recover`. A red
`verify-deploy` means the site is down or serving a stale revision —
GitHub emails the pusher; roll back first, diagnose second.

Secrets live ONLY in Railway variables and local shells. Never in the repo,
never in `data/settings.json` (that file is for the internal app's
render-engine keys and is a different concern entirely).

## Stripe wiring

- Checkout: `GET /checkout/{plan}` for the four plan slugs
  (`download-personal|download-business` mode=payment,
  `cloud-personal|cloud-business` mode=subscription) redirects to
  Stripe-hosted Checkout. PCI stays Stripe's problem; no card data ever
  touches this code.
- Webhook: `POST /stripe/webhook`, signature-verified. Events subscribed:
  `checkout.session.completed` (fulfill),
  `customer.subscription.deleted` (mark purchase CANCELED), and
  `customer.subscription.updated` (a card trial's date and its conversion —
  and a failed or recovered payment; see the Trials section), and
  `customer.updated` (a card changed on Stripe's page by someone who never
  came back from it: their subscription is moved to the new card).
  `charge.refunded` / `charge.dispute.created` are also handled if
  subscribed.
- **Fulfillment is idempotent on `stripe_session_id`** — both the webhook and
  the `/success` page attempt it; first writer wins. Preserve this when
  editing: it is what makes local dev work without a webhook tunnel and
  production survive webhook retries.
- Local webhook testing: `stripe listen --forward-to
  localhost:8100/stripe/webhook`.

## Data model (storefront only)

`purchases` (kind download|cloud, email, stripe ids, status PAID|CANCELED)
and `licenses` (token gating `/download/<token>`, downloads_used counter).
Tables are created by `db.init_db()` at startup — schema changes currently
mean additive `create_all` only; introduce Alembic before any destructive
migration.

## Release artifact

Releases are VERSIONED (CalVer, the `VERSION` file at repo root):
`/download/<token>` serves the newest `screenboard-studio-<v>.zip`; any past
version stays available via `?version=` and the account page's ALL VERSIONS
list. Versioned zips are IMMUTABLE — changing `app/` after staging a version
turns CI red until VERSION is bumped and restaged. Package a release from
repo root (bump VERSION, commit, then):

```
python scripts/stage_release.py
```

The zip must never include user canon: `data/`, `project_state/`,
`projects/`, `settings.json`, or `context/01_ART_DIRECTION_BIBLE.md` — all
of these are untracked/gitignored (2026-07-31), so neither the zip nor
tenant deploy images can contain Beltminer work; cloud workspaces start
empty and fill only from their own volume. **Restage the zip after every
release of `app/` features** — a stale zip silently ships old product; the
CI `release-zip` job enforces this by diffing the staged zip against HEAD
and going red with the restage command when they drift.

**The tenant fleet updates itself on every push (since 2026-08-12).**
Tenant services do not follow pushes directly — but the storefront does,
and on every boot it compares its own `RAILWAY_GIT_COMMIT_SHA` to the
`fleet_state` marker and runs `provisioner.auto_update_tenants()` when
they differ (user ruling 2026-08-12: "update automatically when you push
changes"). So the push that deploys the storefront IS the fleet rollout:
no operator step, no token outside Railway. The marker advances only on
a zero-failure run; a partial rollout retries on the next boot. Watch it
in the deploy logs as `[fleet] auto-update: {...}`.

A studio that misses the update is retried by the store's clock, alone, after
ten minutes and then less often, down to hourly. Every Railway failure
(update, build, shutdown, address lookup) is logged with its reason as
`[railway] <what> failed for <studio>: <why>`. **The same reason for every
studio usually means the token**: replace `RAILWAY_PROJECT_TOKEN` (tenants
project, Settings, Tokens). An expired one stopped updates from October to
December 2026, and stops cancellations and new studios too.

**Manual fallback** (auto-update failed, or you need to push the fleet
without a storefront deploy):

```
GET https://www.screenboardstudio.com/admin/tenants/update?token=<ADMIN_EXPORT_TOKEN>
```

It rebuilds every ACTIVE studio from repo head via
`provisioner.update_tenants()` (per-service failures land on the
workspace row's `detail` and retry on the next run). Verify with any
tenant's `/api/healthz` — `rev` must match the released commit.

**Repeatable helper:** `scripts/update_tenants.sh` runs the call with the
token held OUTSIDE the repo — it reads `$ADMIN_EXPORT_TOKEN`, else the file
`~/.screenboard_admin_token` (override with `$SCREENBOARD_ADMIN_TOKEN_FILE`),
and sends it as `Authorization: Bearer` (out of access logs), never printing
it. Set the token once, in your own terminal:
`printf '%s' '<token>' > ~/.screenboard_admin_token && chmod 600 ~/.screenboard_admin_token`.
Then `scripts/update_tenants.sh --status` is a read-only probe (lists each
studio's recent deploys, triggers nothing) and `scripts/update_tenants.sh`
fires the fleet update. A wrong/absent token 404s, matching the gate.

**Watch it land — standard practice, don't eyeball it.** The update only
TRIGGERS the rebuilds; studios keep serving the old build until each new
image finishes (~minutes, graceful drain). After firing the update, run
`scripts/watch_tenants.py` as a listener: it discovers the ACTIVE studios,
polls each one's Railway build status AND its `/api/healthz`, and exits when
every studio serves the target commit (default: current git HEAD), or early
if a build FAILS. Exit 0 = all live, 2 = a build failed (check the workspace
row's `detail`; the next update run retries it), 1 = timeout. `--once` does a
single pass. Launch it in the background and report when it returns — a
studio that never flips means the build died, not that the release shipped.

## Upgrading packages

`requirements.txt` (the app, so every cloud studio and the download) and
`storefront/requirements.txt` (the store) pin every package exactly,
including the ones the others pull in, because an automatic SQLAlchemy upgrade took the store
down in October 2026. Nothing upgrades by itself, security fixes included, so
upgrades are a deliberate change: edit the versions, install the file into a
fresh Python 3.12 environment (the version CI uses), run that app's suite
there, and commit the file on its own so it can be reverted on its own. The
app's file must also install on Python 3.10, which `INSTALL.md` promises;
Pillow is pinned separately for it.

## Local development

```
cd storefront
pip install -r requirements.txt
uvicorn app.main:app --port 8100 --reload
```

Port 8100, so it can run beside the internal app. Unconfigured Stripe is a
first-class state: buy buttons render disabled with the unmet condition
stated (per the project's gate philosophy), checkout returns 503. Never make
missing config look like a crash.

## Status as of 2026-08-01 — sandbox proven, awaiting go-live

Deployed and serving at https://www.screenboardstudio.com (Railway service,
root dir `storefront`, Postgres attached, custom domain `www` via GoDaddy
CNAME + `_railway-verify.www` TXT; bare domain 301-forwards to www at the
registrar). Release zip staged. `/healthz` reports the serving commit.

**Full sandbox test pass 2026-08-01, all green:** download purchase →
license token → zip download; webhook `checkout.session.completed` 200;
subscription purchase; immediate cancellation → `customer.subscription.
deleted` 200 → purchase CANCELED; declined card leaves no record; bad
download token 404s; success-page revisit returns the same license
(idempotency). Bugs found and fixed during testing: DetachedInstanceError
when the webhook fulfills before the browser redirect, and StripeObject
field access (no dict `.get()`) — both regression-tested.

### Go-live checklist (the only remaining work)

1. Activate the Stripe account (business profile, bank account for payouts;
   website = https://www.screenboardstudio.com). Stripe reviews the site —
   `/terms` and `/privacy` exist for this; **read both pages yourself
   before submitting** (they are plain-language drafts, not legal advice).
2. In **live mode**, recreate the four products/prices (same names/amounts).
3. In live mode, add a webhook endpoint for the same URL and every event listed under
   "Webhook" above.
4. In Railway, replace all six `STRIPE_*` values with live ones
   (`sk_live_...`, four live `price_...`, live `whsec_...`).
5. Enable Railway Postgres backups and set `ADMIN_EXPORT_TOKEN`; pull one
   export and confirm it parses (see "Data safety").
6. Set the `SMTP_*` variables and send yourself a sign-in link from `/signin`.
7. Confirm the latest `main` is green in GitHub Actions.
8. Run one real purchase with a real card, then refund it from the Stripe
   dashboard. Confirm license + download + webhook 200.

Sandbox and live are fully parallel universes in Stripe: the sandbox
products/webhook stay intact for future testing; the code is identical in
both and driven purely by which keys are configured.

## Cloud workspace provisioning — setup & permissions (added 2026-07-31)

Built and tested against a fake Railway client; the first live provision is
a **supervised test** (like the Stripe sandbox pass) — if Railway's GraphQL
schema has drifted from `storefront/app/railway.py`, the workspace lands
FAILED with the exact API error recorded on the row.

What the operator must grant, one time:

1. **Railway API token** — railway.com → Account Settings → Tokens. A
   *team/account* token (not project-scoped) so the provisioner can create
   services. Set as `RAILWAY_API_TOKEN` on the **storefront** service.
   This token can control the whole Railway account — treat it like the
   Stripe secret key.
2. **A tenants project** — create an empty Railway project (recommend
   `screenboard-tenants`, separate from the storefront's project so tenant
   blast radius is isolated). Copy its project id and its production
   environment id (both visible in the project's URL / settings) into
   `RAILWAY_PROJECT_ID` and `RAILWAY_ENVIRONMENT_ID`.
3. **GitHub access** — the Railway GitHub app must have access to this
   repo in that project's scope (already true for the storefront; confirm
   for the tenants project on first provision).
4. **Cost awareness** — each tenant is one Railway service + one volume
   billed by usage to the operator's account. **Measured 2026-09-19
   (`docs/TENANT_COST_FINDINGS.md`), replacing the ≈$2–5/mo estimate
   written here on 2026-07-31, which was wrong in both directions:**
   compute is ~$0.60/mo and does NOT grow with use (60 MB RSS, 0.01% of a
   vCPU; generation is network wait and a 4K composite is 0.2s), while the
   volume grows without bound at $0.15/GB-mo and Railway cannot shrink a
   volume. A real production measures 266 MB of which 97% is images and
   93% of board bytes are unused takes. **A $9.99 Cloud Personal
   subscriber goes margin-negative around 55–60 GB of accumulated work** —
   not from a spike, from ordinary use. The per-service compute is not
   what to optimise; where the image bytes live is.

Lifecycle (all driven by `provisioner.reconcile()` — startup, after cloud
fulfillment, after subscription webhooks): PAID cloud purchase → service
created from `TENANT_REPO` (repo root, `uvicorn app.main:app`), volume at
`/workspace`, env `SCREENBOARD_HOME=/workspace` +
`SCREENBOARD_ACCESS_TOKEN=<workspace token>` +
`SCREENBOARD_SECRET_KEY=<workspace secret_key>`, generated
`*.up.railway.app` domain → row ACTIVE; buyer collects URL + token on the
success page (revisitable). CANCELED → service deleted, row REVOKED
(token kept as the record). Probe a tenant with `GET /api/healthz`.

**`SCREENBOARD_SECRET_KEY` is load-bearing and must never be rotated by
hand** (2026-08-23). It is the AES key wrapping that studio's API keys in
`settings.json` on the volume — held as a variable precisely so the volume
does not carry the key that opens it, which is what makes a volume
snapshot, a disk leak, or a restore onto another service useless. It is
generated once per workspace, stored in `workspaces.secret_key`, and
re-sent on every provision **and on every reconcile of an ACTIVE
workspace** — that standing upgrade is what carries it to studios
built before 2026-08-23, since `_provision` only runs for
PENDING/FAILED rows. Change it and the studio's stored credentials
become unreadable: the app reports them ABSENT (never hands ciphertext to
a provider), and the customer must paste their keys again. If a workspace
row is ever rebuilt, carry `secret_key` across with `access_token`.

This protects the studio's credentials from everyone except us — we hold
the variable. That is a disclosure, not a gap to be closed with a stronger
algorithm; do not write "we cannot read your key" anywhere.

## Not built (deliberate scope cuts, do not silently "fix")

- License recovery ("find my license by email") page.
- Transactional emails beyond Stripe's own receipts.
- Tenant volume backups / export-my-data — decide before real subscribers.
  **Moving blobs to object storage would close this as a side effect and cut
  the dominant cost line ~10× — see `docs/TENANT_COST_FINDINGS.md`.**

## Design language

The storefront mirrors the app's design system (tokens copied into
`storefront/app/static/store.css`): amber marks exactly one primary action
per view, Courier carries machine data (tokens, prices' terms, metadata),
square corners, no gradients, no emoji. `app/static/DESIGN_SYSTEM.md`
remains the canonical statement of that language; the storefront follows it
but does not add to its Uncanonized table (it is a separate surface).
