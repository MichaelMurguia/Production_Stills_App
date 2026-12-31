"""Account lifecycle: magic links are single-use and uniform, sessions come
from signed cookies, the account page lists the email's purchases, Google
routes gate when unconfigured, and logout clears."""
from __future__ import annotations

import _offline  # noqa: F401 — no real network in tests

import os
import re
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmpdir = tempfile.mkdtemp(prefix="storefront-test-")
os.environ.setdefault(
    "DATABASE_URL",
    "sqlite:///" + os.path.join(_tmpdir, "test.db").replace("\\", "/"))

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, mailer, settings  # noqa: E402
from app.main import _fulfill, app  # noqa: E402


class StripeLike:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def dl_session(sid, email):
    return types.SimpleNamespace(
        id=sid, metadata=StripeLike(plan="download-business"), mode="payment",
        customer_details=StripeLike(email=email), customer="cus", subscription=None)


class AccountFlowTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.sent = []
        self._send = mailer.send
        self._host, self._from = settings.SMTP_HOST, settings.SMTP_FROM
        settings.SMTP_HOST, settings.SMTP_FROM = "smtp.test", "care@test"
        mailer.send = lambda to, subject, body: self.sent.append((to, body))
        settings.SESSION_SECRET = "test-secret"

    def tearDown(self):
        mailer.send = self._send
        settings.SMTP_HOST, settings.SMTP_FROM = self._host, self._from
        settings.SESSION_SECRET = ""
        settings.GOOGLE_CLIENT_ID = settings.GOOGLE_CLIENT_SECRET = ""

    def _link(self):
        m = re.search(r"/auth/verify\?token=[\w-]+", self.sent[-1][1])
        self.assertIsNotNone(m, "mail must carry the magic link")
        return m.group(0)

    def _press(self, link):
        return self.client.post("/auth/verify", data={"token": link.split("=", 1)[1]},
                                follow_redirects=False)

    def test_pages_render_and_google_hides_when_unconfigured(self):
        for p in ("/signin", "/signup"):
            r = self.client.get(p)
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("/auth/google", r.text)
        self.assertEqual(self.client.get("/auth/google", follow_redirects=False).status_code, 404)
        settings.GOOGLE_CLIENT_ID = "cid"
        settings.GOOGLE_CLIENT_SECRET = "sec"
        r = self.client.get("/signin")
        self.assertIn("/auth/google", r.text)
        g = self.client.get("/auth/google", follow_redirects=False)
        self.assertEqual(g.status_code, 303)
        self.assertIn("accounts.google.com", g.headers["location"])

    def test_magic_link_full_lifecycle(self):
        _fulfill(dl_session("cs_acc_dl", "flow@example.com"))
        r = self.client.post("/auth/email", data={"email": "flow@example.com", "mode": "signup"})
        self.assertIn("Check your email", r.text)
        link = self._link()
        # A mail scanner opening the link changes nothing (2026-12-30).
        for _ in range(3):
            self.assertIn("Not you? Close this page.", self.client.get(link).text)
        v = self._press(link)
        self.assertEqual(v.status_code, 303)
        self.assertEqual(v.headers["location"], "/account")
        acct = self.client.get("/account")
        self.assertIn("flow@example.com", acct.text)
        self.assertIn("Business, bought once", acct.text)
        self.assertIn("/download/", acct.text)
        # header flips to signed-in
        self.assertIn("Sign out", self.client.get("/").text)
        # link is single-use
        for again in (self.client.get(link), self._press(link)):
            self.assertIn("This link has run out", again.text)

    def test_uniform_response_any_address(self):
        a = self.client.post("/auth/email", data={"email": "nobody@example.com", "mode": "signin"})
        b = self.client.post("/auth/email", data={"email": "flow@example.com", "mode": "signin"})
        self.assertEqual(a.text.replace("nobody@example.com", "X"),
                         b.text.replace("flow@example.com", "X"))

    def test_logout_clears_session(self):
        self.client.post("/auth/email", data={"email": "out@example.com", "mode": "signin"})
        self._press(self._link())
        self.assertIn("out@example.com", self.client.get("/account").text)
        self.client.post("/auth/logout")
        self.assertNotIn("out@example.com", self.client.get("/account").text)

    def test_session_cookie_is_tamper_proof(self):
        self.assertIsNone(auth.read_session("evil@example.com|9999999999|forged"))
        good = auth.make_session("me@example.com")
        self.assertEqual(auth.read_session(good), "me@example.com")
        self.assertIsNone(auth.read_session(good.replace("me@", "you@")))


if __name__ == "__main__":
    unittest.main()


class AvatarTests(unittest.TestCase):
    def test_google_picture_wins(self):
        self.assertEqual(auth.avatar_url("a@b.c", "https://lh3.example/pic"),
                         "https://lh3.example/pic")

    def test_email_fallback_is_hashed_dicebear_in_palette(self):
        u = auth.avatar_url("someone@example.com")
        self.assertIn("api.dicebear.com", u)
        self.assertNotIn("someone", u, "the raw email must never reach a third party")
        self.assertIn("backgroundColor=1a1d21", u)
        self.assertEqual(u, auth.avatar_url("someone@example.com"),
                         "avatar must be deterministic per address")


class SuccessStatusTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_status_tracks_workspace_lifecycle(self):
        import types as _t
        cloud = _t.SimpleNamespace(
            id="cs_status_1", metadata=StripeLike(plan="cloud-personal"),
            mode="subscription", customer_details=StripeLike(email="s@example.com"),
            customer="cus", subscription="sub_status_1")
        _fulfill(cloud)
        r = self.client.get("/success/status?session_id=cs_status_1").json()
        self.assertEqual(r["workspace"], "PENDING")
        from app import db as _db
        from sqlalchemy import select as _sel
        with _db.session() as s:
            ws = s.scalar(_sel(_db.Workspace).join(_db.Purchase).where(
                _db.Purchase.stripe_session_id == "cs_status_1"))
            ws.status = "ACTIVE"
            s.commit()
        r = self.client.get("/success/status?session_id=cs_status_1").json()
        self.assertEqual(r["workspace"], "ACTIVE")
        self.assertNotIn("token", str(r).lower(), "status carries state only")
        r = self.client.get("/success/status?session_id=unknown").json()
        self.assertEqual(r["workspace"], "NONE")


class CustomDomainTests(unittest.TestCase):
    def tearDown(self):
        settings.TENANT_DOMAIN_BASE = ""
        settings.RAILWAY_PROJECT_TOKEN = ""

    def test_branded_address_serves_via_wildcard_router(self):
        import types as _t
        from app import db as _db, provisioner
        from sqlalchemy import select as _sel
        cloud = _t.SimpleNamespace(
            id="cs_dom_1", metadata=StripeLike(plan="cloud-personal"),
            mode="subscription", customer_details=StripeLike(email="d@example.com"),
            customer="cus", subscription="sub_dom_1")
        p = _fulfill(cloud)
        settings.RAILWAY_PROJECT_TOKEN = "ptok"

        class FakeRailway:
            """No create_custom_domain on purpose — the router design must
            never attach per-tenant domains; a call would AttributeError."""
            def __init__(self):
                self.domains = []
                self.deleted = []
            def create_service(self, name): return "svc-d"
            def create_volume(self, sid, mp): return "vol-d"
            def upsert_variables(self, sid, v): pass
            def set_start_command(self, sid, c): pass
            def create_domain(self, sid): return "tenant-d.up.railway.app"
            def redeploy(self, sid): pass
            def delete_service(self, sid): pass
            def list_custom_domains(self, sid):
                return [{"id": f"cd-{d}", "domain": d} for d in self.domains]
            def delete_custom_domain(self, did):
                self.deleted.append(did)
                self.domains.remove(did[3:])

        self._serves = provisioner._domain_serves
        provisioner._domain_serves = lambda d: True  # tests never probe live
        self.addCleanup(lambda: setattr(provisioner, "_domain_serves", self._serves))
        fake = FakeRailway()
        provisioner.reconcile(railway=fake)  # no base yet → railway URL
        with _db.session() as s:
            ws = s.scalar(_sel(_db.Workspace).join(_db.Purchase).where(
                _db.Purchase.stripe_session_id == "cs_dom_1"))
            self.assertEqual(ws.url, "https://tenant-d.up.railway.app")
        settings.TENANT_DOMAIN_BASE = "screenboardstudio.com"
        # A legacy per-tenant custom domain from the earlier design is
        # still attached — reconcile must clean it up, not keep it.
        fake.domains.append("old-name.screenboardstudio.com")
        provisioner.reconcile(railway=fake)  # standing upgrade for ACTIVE
        with _db.session() as s:
            ws = s.scalar(_sel(_db.Workspace).join(_db.Purchase).where(
                _db.Purchase.stripe_session_id == "cs_dom_1"))
            self.assertTrue(ws.subdomain, "an unclaimed studio gets a slug")
            self.assertNotIn("studio-", ws.subdomain,
                             "the slug must never leak the purchase number")
            self.assertEqual(ws.url, f"https://{ws.subdomain}.screenboardstudio.com")
            # The reliable door survives the branded upgrade, and the
            # branded door only unlocks once the probe says it serves.
            self.assertEqual(ws.railway_url, "https://tenant-d.up.railway.app")
            self.assertEqual(ws.domain_live, 1)
        self.assertEqual(fake.domains, [], "legacy custom domains are removed")
        self.assertEqual(len(fake.deleted), 1)
        provisioner.reconcile(railway=fake)  # idempotent — nothing new to do
        self.assertEqual(len(fake.deleted), 1)
        # Renaming needs NO Railway calls — the router serves the new name
        # the moment the row commits; the probe re-verifies before doors
        # switch to it.
        with _db.session() as s:
            ws = s.scalar(_sel(_db.Workspace).join(_db.Purchase).where(
                _db.Purchase.stripe_session_id == "cs_dom_1"))
            ws.subdomain = "renamed-studio"
            s.commit()
        provisioner.reconcile(railway=fake)
        with _db.session() as s:
            ws = s.scalar(_sel(_db.Workspace).join(_db.Purchase).where(
                _db.Purchase.stripe_session_id == "cs_dom_1"))
            self.assertEqual(ws.url, "https://renamed-studio.screenboardstudio.com")
            self.assertEqual(ws.domain_live, 1)
        # If the wildcard is not serving yet, the branded door stays locked
        # (doors only open on verified addresses) and the railway URL keeps
        # carrying the buttons.
        provisioner._domain_serves = lambda d: False
        with _db.session() as s:
            ws = s.scalar(_sel(_db.Workspace).join(_db.Purchase).where(
                _db.Purchase.stripe_session_id == "cs_dom_1"))
            ws.subdomain = "renamed-again"
            s.commit()
        provisioner.reconcile(railway=fake)
        with _db.session() as s:
            ws = s.scalar(_sel(_db.Workspace).join(_db.Purchase).where(
                _db.Purchase.stripe_session_id == "cs_dom_1"))
            self.assertEqual(ws.domain_live, 0,
                             "unverified branded door must stay locked")


class StudioNamingTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.sent = []
        self._send = mailer.send
        self._host, self._from = settings.SMTP_HOST, settings.SMTP_FROM
        settings.SMTP_HOST, settings.SMTP_FROM = "smtp.test", "care@test"
        mailer.send = lambda to, subject, body: self.sent.append((to, body))
        settings.SESSION_SECRET = "test-secret"
        settings.TENANT_DOMAIN_BASE = "screenboardstudio.com"

    def tearDown(self):
        mailer.send = self._send
        settings.SMTP_HOST, settings.SMTP_FROM = self._host, self._from
        settings.SESSION_SECRET = ""
        settings.TENANT_DOMAIN_BASE = ""

    def test_validation_rules(self):
        from app import provisioner
        self.assertTrue(provisioner.valid_subdomain("overlandbound"))
        self.assertTrue(provisioner.valid_subdomain("my-studio-2"))
        for bad in ("www", "admin", "-lead", "trail-", "UPPER", "a",
                    "has_underscore", "dot.name", ""):
            self.assertFalse(provisioner.valid_subdomain(bad), bad)

    def _signin(self, email):
        import re as _re
        self.client.post("/auth/email", data={"email": email, "mode": "signin"})
        link = _re.search(r"/auth/verify\?token=[\w-]+", self.sent[-1][1]).group(0)
        self.client.post("/auth/verify", data={"token": link.split("=", 1)[1]})

    def test_owner_claims_and_strangers_cannot(self):
        import types as _t
        from app import db as _db
        from sqlalchemy import select as _sel
        cloud = _t.SimpleNamespace(
            id="cs_name_1", metadata=StripeLike(plan="cloud-personal"),
            mode="subscription",
            customer_details=StripeLike(email="owner-n@example.com"),
            customer="cus", subscription="sub_name_1")
        p = _fulfill(cloud)
        with _db.session() as s:
            ws = s.scalar(_sel(_db.Workspace).where(
                _db.Workspace.purchase_id == p.id))
            wid = ws.id

        self._signin("owner-n@example.com")
        r = self.client.post("/studio/name",
                             data={"workspace_id": wid, "name": "Overland-Bound"},
                             follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertIn("named=1", r.headers["location"])
        with _db.session() as s:
            self.assertEqual(s.get(_db.Workspace, wid).subdomain, "overland-bound")

        with _db.session() as s:
            s.get(_db.Workspace, wid).status = "ACTIVE"
            s.commit()
        bad = self.client.post("/studio/name",
                               data={"workspace_id": wid, "name": "www"},
                               follow_redirects=False)
        self.assertIn("name_error", bad.headers["location"])
        self.assertIn("www is taken. Try another.",
                      self.client.get(bad.headers["location"]).text)

        def check(name):
            return self.client.get("/studio/name/check", params={
                "name": name, "workspace_id": wid}).json()
        self.assertEqual(check("The Dig!"), {"name": "the-dig", "problem": ""})
        self.assertEqual(check("overland bound")["problem"], "", "their own")
        self.assertEqual(check("x")["problem"], "short")
        self.assertEqual(check("admin")["problem"], "taken")
        self.assertIn(429, [self.client.get("/studio/name/check?name=abc").status_code
                            for _ in range(45)], "nobody reads out the list of studios")

        self.client.post("/auth/logout")
        self._signin("stranger-n@example.com")
        r = self.client.post("/studio/name",
                             data={"workspace_id": wid, "name": "steal"},
                             follow_redirects=False)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(TestClient(app).get("/studio/name/check?name=abc").status_code, 401)

    def test_a_studio_nobody_named_is_yours_and_a_named_one_says_its_name(self):
        import types as _t
        from app import db as _db, provisioner
        self.assertTrue(provisioner.is_random_slug("gilded-crane"))
        self.assertTrue(provisioner.is_random_slug("amber-anvil-42"))
        self.assertFalse(provisioner.is_random_slug("the-beltminers"))
        wid = _fulfill(_t.SimpleNamespace(
            id="cs_name_2", metadata=StripeLike(plan="cloud-personal"),
            mode="subscription",
            customer_details=StripeLike(email="owner-r@example.com"),
            customer="cus", subscription="sub_name_2")).workspace.id

        def page(**kw):
            with _db.session() as s:
                for k, v in kw.items():
                    setattr(s.get(_db.Workspace, wid), k, v)
                s.commit()
            return self.client.get("/account").text
        self._signin("owner-r@example.com")
        t = page(status="ACTIVE", subdomain="gilded-crane", domain_live=0,
                 railway_url="https://tenant-r.up.railway.app",
                 url="https://gilded-crane.screenboardstudio.com")
        self.assertIn("<h1>Your studio</h1>", t)
        self.assertIn("The old address leads here until someone else takes it.", t)
        # The button opens an address that answers, and never says which.
        self.assertIn("https://tenant-r.up.railway.app/login#", t)
        t = page(subdomain="my-own-studio", domain_live=1,
                 url="https://my-own-studio.screenboardstudio.com")
        self.assertIn("<h1>my-own-studio</h1>", t)
        self.assertIn("https://my-own-studio.screenboardstudio.com/login#", t)
        self.assertNotIn("railway", t)

class VersionTests(unittest.TestCase):
    def setUp(self):
        import tempfile as _tf
        from pathlib import Path as _P
        self.client = TestClient(app)
        self.tmp = _P(_tf.mkdtemp(prefix="sb-rel-"))
        self._df = settings.DOWNLOAD_FILE
        settings.DOWNLOAD_FILE = self.tmp / "screenboard-studio.zip"
        for name in ("screenboard-studio-2026.08.01.zip",
                     "screenboard-studio-2026.07.30.zip",
                     "screenboard-studio.zip"):
            (self.tmp / name).write_bytes(b"PK\x05\x06" + b"\0" * 18)

    def tearDown(self):
        settings.DOWNLOAD_FILE = self._df

    def test_versions_sort_newest_first(self):
        from app.main import available_versions
        self.assertEqual([v for v, _ in available_versions()],
                         ["2026.08.01", "2026.07.30"])

    def test_download_serves_latest_and_named_versions(self):
        p = _fulfill(dl_session("cs_ver_1", "ver@example.com"))
        tok = p.license.token
        latest = self.client.get(f"/download/{tok}")
        self.assertEqual(latest.status_code, 200)
        self.assertIn("2026.08.01", latest.headers["content-disposition"])
        old = self.client.get(f"/download/{tok}?version=2026.07.30")
        self.assertEqual(old.status_code, 200)
        self.assertIn("2026.07.30", old.headers["content-disposition"])
        self.assertEqual(self.client.get(
            f"/download/{tok}?version=../../etc/passwd").status_code, 404)
        self.assertEqual(self.client.get(
            f"/download/{tok}?version=9.9.9").status_code, 404)
