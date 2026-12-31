"""Canceling offers the work first, then deletes at once.

User ruling 2026-12-27: "add a prompt to the user to download their project
... then delete immediately once that is done. If they decide to not download
an archive, delete immediately."

What must never happen: deleting while still billing, deleting because a
studio merely failed to answer, deleting somebody else's, or calling a
half-sent archive downloaded.
"""
from __future__ import annotations

import _offline  # noqa: F401 — no real network in tests
import threading
import unittest
import uuid
from unittest import mock

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.main as main
from app import auth, db, provisioner, settings
from app.main import store

ZIP = b"PK" + b"x" * 5000


class FakeRailway:
    def __init__(self, volume_fails=0):
        self.calls, self.volume_fails = [], volume_fails

    def delete_service(self, sid):
        self.calls.append(("service", sid))

    def delete_volume(self, vid):
        self.calls.append(("volume", vid))
        if self.volume_fails:
            self.volume_fails -= 1
            raise RuntimeError("railway said no")


def purchase(email, trial_kind="", status="ACTIVE", sub="sub_1"):
    with db.session() as s:
        p = db.Purchase(kind="cloud", tier="personal", email=email, status="PAID",
                        stripe_session_id=f"cs_{uuid.uuid4().hex}",
                        stripe_subscription_id=sub, trial_kind=trial_kind)
        s.add(p)
        s.commit()
        w = db.Workspace(purchase_id=p.id, status=status, access_token="tok",
                         subdomain=f"s-{uuid.uuid4().hex[:8]}",
                         railway_url="https://t.up.railway.app",
                         railway_service_id=f"svc-{p.id}", railway_volume_id=f"vol-{p.id}")
        s.add(w)
        s.commit()
        return w.id


class Base(unittest.TestCase):
    def setUp(self):
        main._archives_sent.clear()
        with db.session() as s:   # reconcile sweeps every row in the shared db
            for p in s.scalars(select(db.Purchase)).all():
                if p.workspace:
                    s.delete(p.workspace)
                if p.license:
                    s.delete(p.license)
                s.delete(p)
            s.commit()
        self.email = f"c-{uuid.uuid4().hex[:8]}@example.com"
        self.ws = purchase(self.email)
        self.client = self.sign_in(self.email)
        self.projects = [{"slug": "", "name": "Main"}, {"slug": "two", "name": "Two"}]
        self.first_run, self.studio_up, self.promise = False, True, len(ZIP)
        self.railway = FakeRailway()
        self.cancel = mock.Mock()
        real = provisioner.reconcile
        for p in (mock.patch.object(httpx, "get", self.tenant_get),
                  mock.patch.object(httpx.Client, "send", self.tenant_send),
                  mock.patch.object(main.stripe.Subscription, "cancel", self.cancel),
                  mock.patch.object(main.provisioner, "reconcile",
                                    lambda: real(self.railway)),
                  mock.patch.object(settings, "railway_configured", lambda: True),
                  mock.patch.object(main.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)

    def sign_in(self, email):
        c = TestClient(store, base_url="https://testserver", follow_redirects=False)
        c.cookies.set(auth.SESSION_COOKIE, auth.make_session(email))
        return c

    def tenant_get(self, url, **kw):
        self.assertEqual(kw["cookies"]["sb_session"], "tok")
        if not self.studio_up:
            raise httpx.ConnectError("down")
        return httpx.Response(200, json={"projects": self.projects,
                                         "first_run": self.first_run})

    _send = httpx.Client.send

    @property
    def tenant_send(self):
        # TestClient is an httpx client too, so its own requests pass through
        case, real = self, Base._send

        def send(client, request, **kw):
            if request.url.host != "t.up.railway.app":
                return real(client, request, **kw)
            case.assertIn("sb_session=tok", request.headers["cookie"])
            if not case.studio_up:
                raise httpx.ConnectError("down")
            return httpx.Response(200, stream=httpx.ByteStream(ZIP), request=request,
                                  headers={"content-length": str(case.promise),
                                           "content-disposition": 'attachment; filename="a.zip"'})
        return send

    def row(self):
        with db.session() as s:
            w = s.get(db.Workspace, self.ws)
            return w.purchase.status, w.status, w.erase_volume

    def assertUntouched(self):
        self.assertEqual(self.row(), ("PAID", "ACTIVE", 0))
        self.assertEqual(self.railway.calls, [])

    def assertDeleted(self):
        self.assertEqual(self.row()[:2], ("CANCELED", "REVOKED"))
        self.assertEqual([k for k, _ in self.railway.calls], ["service", "volume"])

    def download(self, slug):
        return self.client.get(f"/studio/{self.ws}/archive", params={"slug": slug})

    def confirm(self, **form):
        return self.client.post(f"/studio/{self.ws}/cancel", data=form)


class TheOffer(Base):
    def test_the_account_page_leads_here(self):
        self.assertIn(f"/studio/{self.ws}/cancel", self.client.get("/account").text)

    def test_every_production_is_offered(self):
        t = self.client.get(f"/studio/{self.ws}/cancel").text
        self.assertEqual(t.count("/archive?slug="), 2)
        self.assertIn("Download all 2 first, or tick the box.", t)
        self.assertIn("Delete it without saving my productions.", t)

    def test_an_archive_arrives_whole_and_is_counted(self):
        r = self.download("two")
        self.assertEqual((r.status_code, r.content), (200, ZIP))
        self.assertIn("a.zip", r.headers["content-disposition"])
        self.assertEqual(self.client.get(f"/studio/{self.ws}/archive/status").json(),
                         {"sent": ["two"], "going": []})

    def test_a_silent_studio_is_never_called_empty(self):
        self.studio_up = False
        t = self.client.get(f"/studio/{self.ws}/cancel").text
        self.assertIn("Your studio isn’t answering", t)
        self.assertNotIn("no productions", t)
        self.assertEqual(self.download("two").status_code, 303)
        self.assertUntouched()

    def test_an_empty_studio_says_so(self):
        self.first_run = True
        t = self.client.get(f"/studio/{self.ws}/cancel").text
        self.assertIn("There are no productions in it.", t)
        self.assertNotIn("/archive?slug=", t)
        self.assertNotIn('name="skip"', t)


class Deleting(Base):
    def test_with_archives(self):
        self.download("")
        self.download("two")
        r = self.confirm()
        self.assertEqual(r.headers["location"], "/account?ended=1")
        self.cancel.assert_called_once_with("sub_1")
        self.assertDeleted()

    def test_the_ticked_box_goes_without_them(self):
        self.confirm(skip="1")
        self.cancel.assert_called_once_with("sub_1")
        self.assertDeleted()

    def test_i_have_my_files_is_checked(self):
        self.download("two")
        self.assertIn("error=", self.confirm().headers["location"])
        self.cancel.assert_not_called()
        self.assertUntouched()

    def test_a_production_made_since_the_page_loaded_counts(self):
        self.download("")
        self.download("two")
        self.projects.append({"slug": "new", "name": "New"})
        self.assertIn("error=left", self.confirm().headers["location"])
        self.assertUntouched()

    def test_a_studio_that_stopped_answering_is_not_deleted_unticked(self):
        self.download("")
        self.download("two")
        self.studio_up = False
        self.assertIn("error=left", self.confirm().headers["location"])
        self.assertUntouched()

    def test_a_cut_off_archive_does_not_count(self):
        self.promise = len(ZIP) + 1
        self.download("two")
        self.assertEqual(main._archives_sent, set())

    def test_no_delete_while_still_billing(self):
        self.cancel.side_effect = main.stripe.StripeError("nope")
        with mock.patch.object(main.stripe.Subscription, "retrieve",
                               return_value={"status": "active"}):
            self.assertIn("error=billing", self.confirm(skip="1").headers["location"])
        self.assertUntouched()

    def test_already_canceled_at_stripe_goes_ahead(self):
        self.cancel.side_effect = main.stripe.StripeError("No such subscription")
        with mock.patch.object(main.stripe.Subscription, "retrieve",
                               return_value={"status": "canceled"}):
            self.confirm(skip="1")
        self.assertDeleted()

    def test_a_code_trial_needs_no_stripe(self):
        self.ws = purchase(self.email, trial_kind="code", sub="")
        self.confirm(skip="1")
        self.cancel.assert_not_called()
        self.assertEqual(self.row()[:2], ("CANCELED", "REVOKED"))

    def test_nobody_else_can_see_or_do_any_of_it(self):
        other = self.sign_in("someone@example.com")
        base = f"/studio/{self.ws}"
        for path in ("/cancel", "/archive?slug=two", "/archive/status"):
            self.assertEqual(other.get(base + path).status_code, 404, path)
        other.post(base + "/cancel", data={"skip": "1"})
        anon = TestClient(store, base_url="https://testserver", follow_redirects=False)
        self.assertEqual(anon.post(base + "/cancel", data={"skip": "1"}).headers["location"], "/signin")
        self.assertUntouched()

    def test_a_volume_that_will_not_go_is_retried(self):
        self.railway.volume_fails = 1
        self.confirm(skip="1")
        self.assertEqual([k for k, _ in self.railway.calls],
                         ["service", "volume", "volume"])
        self.assertEqual(self.row()[1], "REVOKED")

    def test_ended_anywhere_else_the_volume_is_left(self):
        """Stripe's portal never offered them their archives."""
        with db.session() as s:
            s.get(db.Workspace, self.ws).purchase.status = "CANCELED"
            s.commit()
        provisioner.reconcile()
        self.assertEqual([k for k, _ in self.railway.calls], ["service"])


class AnOverlappingReconcileIsNotLost(unittest.TestCase):
    def test_the_running_one_goes_round_again(self):
        runs, entered, go = [], threading.Event(), threading.Event()

        def fake(_railway, _out):
            runs.append(1)
            entered.set()
            go.wait(5)
        with mock.patch.object(provisioner, "_reconcile", fake):
            t = threading.Thread(target=provisioner.reconcile)
            t.start()
            entered.wait(5)
            self.assertIn("skipped", provisioner.reconcile())
            go.set()
            t.join(5)
        self.assertEqual(len(runs), 2)


if __name__ == "__main__":
    unittest.main()
