"""The account pages (Website: account pages, 2026-12-30), where money and
work meet: a trial that subscribes keeps its studio, a declined card is said
out loud, and nothing here belongs to anybody but its owner."""
from __future__ import annotations

import _offline  # noqa: F401 — no real network in tests
import datetime as dt
import pathlib
import re
import types
import unittest
import uuid
from unittest import mock

from fastapi.testclient import TestClient
from sqlalchemy import select

import app.main as main
from app import (account_view, auth, billing, db, letters, mailer, provisioner,
                 settings, trials)
from app.main import _fulfill, store

APP = pathlib.Path(main.__file__).parent
REAL_FACTS = billing.subscription   # setUp puts a stand-in there
NOW = dt.datetime.utcnow


class FakeRailway:
    def __init__(self):
        self.calls, self.n = [], 0

    def create_service(self, name):
        self.n += 1
        self.calls.append("service")
        return f"new-svc-{self.n}"

    def create_volume(self, sid, mount):
        self.calls.append("volume")
        return f"new-vol-{self.n}"

    def attach_volume(self, vid, sid, mount):
        self.calls.append(("attach", vid, sid, mount))

    def upsert_variables(self, sid, v):
        self.calls.append(("vars", v)) if "SCREENBOARD_ACCESS_TOKEN" in v else None

    def create_domain(self, sid):
        return f"{sid}.up.railway.app"

    def delete_service(self, sid):
        self.calls.append(("delete", sid))

    def delete_volume(self, vid):
        self.calls.append(("delete volume", vid))

    def list_custom_domains(self, sid):
        return []

    def service_domains(self, sid):
        return [f"{sid}.up.railway.app"]

    def __getattr__(self, name):
        return lambda *a, **k: None


def facts(**kw):
    return {"status": "active", "price": "$9.99", "next": dt.datetime(2027, 1, 14),
            "ends": None, "trial_end": None, "card": "Visa ending 4242",
            "invoice": "", "due": None, **kw}


class Base(unittest.TestCase):
    def setUp(self):
        with db.session() as s:   # reconcile sweeps every row in the shared db
            for p in s.scalars(select(db.Purchase)).all():
                for row in (p.workspace, p.license, p):
                    if row:
                        s.delete(row)
            s.commit()
        self.email = f"p-{uuid.uuid4().hex[:8]}@example.com"
        self.railway, self.mail, self.stripe = FakeRailway(), [], {}
        billing._seen.clear()
        real = provisioner.reconcile
        for p in (mock.patch.multiple(settings, TENANT_DOMAIN_BASE="screenboardstudio.com",
                                      STRIPE_SECRET_KEY="sk_test",
                                      STRIPE_PRICE_CLOUD_PERSONAL="price_p",
                                      STRIPE_PRICE_CLOUD_BUSINESS="price_b",
                                      railway_configured=lambda: True),
                  mock.patch.object(billing, "subscription", self.stripe.get),
                  mock.patch.object(billing, "list_price", lambda p: "$9.99"),
                  mock.patch.object(main.provisioner, "reconcile",
                                    lambda: real(self.railway)),
                  mock.patch.object(mailer, "configured", lambda: True),
                  mock.patch.object(mailer, "send",
                                    lambda to, subj, body: self.mail.append((to, subj, body)))):
            p.start()
            self.addCleanup(p.stop)
        self.reconcile = lambda: real(self.railway)

    def client(self, email=None):
        c = TestClient(store, base_url="https://testserver", follow_redirects=False)
        if email:
            c.cookies.set(auth.SESSION_COOKIE, auth.make_session(email))
        return c

    def studio(self, status="PAID", ws="ACTIVE", kind="", ends=None, sub="", **kw):
        with db.session() as s:
            p = db.Purchase(kind="cloud", tier="personal", email=self.email,
                            status=status, stripe_session_id=f"cs_{uuid.uuid4().hex}",
                            trial_kind=kind, trial_ends_at=ends,
                            stripe_subscription_id=sub,
                            stripe_customer_id="cus_1" if sub else "")
            s.add(p)
            s.commit()
            w = db.Workspace(**{
                "purchase_id": p.id, "status": ws, "subdomain": "north-ridge",
                "access_token": "tok", "secret_key": "key", "domain_live": 1,
                "railway_service_id": "svc", "railway_volume_id": "vol",
                "railway_url": "https://old.up.railway.app",
                "url": "https://north-ridge.screenboardstudio.com", **kw})
            s.add(w)
            s.commit()
            return w.id

    def trial(self, days=2, **kw):
        return self.studio(kind="code", ends=NOW() + dt.timedelta(days=days), **kw)

    def lapsed(self, days_ago=3, **kw):
        return self.studio(**{"status": "EXPIRED", "ws": "REVOKED", "kind": "code",
                              "ends": NOW() - dt.timedelta(days=days_ago),
                              "subdomain": "", "prev_subdomain": "north-ridge",
                              "railway_service_id": "", **kw})

    def pay(self, ws_id, account=None, sid=None):
        """What Stripe hands back once a subscription begun on the account
        page is paid. The address typed at Stripe is somebody else's."""
        return _fulfill(types.SimpleNamespace(
            id=sid or f"cs_{uuid.uuid4().hex}", mode="subscription",
            metadata={"plan": "cloud-personal", "workspace": str(ws_id),
                      "account": account or self.email},
            customer="cus", subscription="sub_new", payment_intent="",
            customer_details={"email": "typed-at-stripe@example.com"}))

    def row(self, ws_id):
        with db.session() as s:
            w = s.get(db.Workspace, ws_id)
            return types.SimpleNamespace(
                **{c.name: getattr(w, c.name) for c in w.__table__.columns},
                purchase=w.purchase.status, email=w.purchase.email,
                sub=w.purchase.stripe_subscription_id)


class ATrialThatSubscribesKeepsItsStudio(Base):
    def test_the_same_studio_carries_on_past_the_trials_date(self):
        ws = self.trial()
        before = self.row(ws)
        self.pay(ws)
        with db.session() as s:   # the old trial's date comes and goes
            for p in s.scalars(select(db.Purchase).where(db.Purchase.trial_kind == "code")):
                p.trial_ends_at = NOW() - dt.timedelta(days=1)
            s.commit()
        self.reconcile()
        provisioner.sweep_due(self.railway)
        after = self.row(ws)
        for same in ("id", "subdomain", "url", "access_token", "secret_key",
                     "railway_service_id", "railway_volume_id", "status"):
            self.assertEqual(getattr(after, same), getattr(before, same), same)
        self.assertEqual((after.purchase, after.email, after.sub),
                         ("PAID", self.email, "sub_new"))
        self.assertEqual([c for c in self.railway.calls if "delete" in c[0]], [])

    def test_stripe_telling_us_twice_changes_nothing(self):
        ws = self.trial()
        a, b = self.pay(ws, sid="cs_twice"), self.pay(ws, sid="cs_twice")
        self.assertEqual(a.id, b.id)
        with db.session() as s:
            self.assertEqual(len(s.scalars(select(db.Workspace)).all()), 1)

    def test_a_lapsed_one_opens_again_on_its_own_files(self):
        ws = self.lapsed()
        self.assertIn("get it back", self.client(self.email).get("/account").text)
        self.pay(ws)
        self.reconcile()
        w = self.row(ws)
        self.assertEqual((w.status, w.subdomain, w.railway_volume_id, w.access_token,
                          w.secret_key), ("ACTIVE", "north-ridge", "vol", "tok", "key"))
        self.assertIn(("attach", "vol", "new-svc-1", "/workspace"), self.railway.calls)
        self.assertNotIn("volume", self.railway.calls, "an empty one was made")
        self.assertEqual(w.railway_url, "https://new-svc-1.up.railway.app")

    def test_it_is_not_open_until_the_files_are_attached(self):
        """Attaching to a running service with an empty disk would look like
        lost work."""
        ws = self.lapsed()
        self.pay(ws)
        with mock.patch.object(FakeRailway, "attach_volume",
                               side_effect=RuntimeError("railway said no")):
            self.reconcile()
        self.assertEqual((self.row(ws).status, self.row(ws).reattach), ("FAILED", 1))
        self.reconcile()
        self.assertEqual((self.row(ws).status, self.row(ws).reattach), ("ACTIVE", 0))

    def test_paid_in_the_moment_it_was_being_closed(self):
        ws = self.trial()
        self.pay(ws)
        with db.session() as s:   # the close that was already under way finishes
            w = s.get(db.Workspace, ws)
            w.status, w.prev_subdomain, w.subdomain, w.railway_service_id = (
                "REVOKED", "north-ridge", "", "")
            s.commit()
        provisioner.sweep_due(self.railway)
        self.assertEqual((self.row(ws).status, self.row(ws).subdomain,
                          self.row(ws).railway_volume_id), ("ACTIVE", "north-ridge", "vol"))

    def test_its_name_taken_meanwhile_is_not_taken_back(self):
        ws = self.lapsed()
        other = self.email
        self.email = "someone-else@example.com"
        self.studio(subdomain="north-ridge")
        self.email = other
        self.pay(ws)
        self.reconcile()
        self.assertTrue(provisioner.is_random_slug(self.row(ws).subdomain))

    def test_nobody_can_carry_on_someone_elses(self):
        ws = self.trial()
        thief = "thief@example.com"
        self.assertEqual(self.client(thief).get(
            f"/checkout/cloud-personal?workspace={ws}").status_code, 404)
        self.pay(ws, account=thief)
        self.assertEqual((self.row(ws).email, self.row(ws).purchase), (self.email, "PAID"))

    def test_the_way_in_from_the_pricing_page_asks_first(self):
        ws = self.trial()
        with mock.patch.object(main.stripe.checkout.Session, "create",
                               return_value=types.SimpleNamespace(url="https://stripe")) as made:
            r = self.client(self.email).get("/checkout/cloud-personal")
            self.assertIn("Keep the studio you have, or start an empty one?", r.text)
            made.assert_not_called()
            self.client(self.email).get(f"/checkout/cloud-personal?workspace={ws}")
            self.assertEqual(made.call_args.kwargs["metadata"]["workspace"], str(ws))
            self.client(self.email).get("/checkout/cloud-personal?new=1")
            self.assertNotIn("workspace", made.call_args.kwargs["metadata"])

    def test_the_promise_ends_after_thirty_days_or_a_deletion(self):
        for kw in ({"days_ago": 31}, {"erase_volume": 1}, {"railway_volume_id": ""}):
            with self.subTest(kw):
                Base.setUp(self)
                ws = self.lapsed(**kw)
                page = self.client(self.email).get("/account").text
                self.assertIn("Your trial has ended", page)
                self.assertNotIn("get it back", page)
                with db.session() as s:
                    self.assertIsNone(trials.keepable(s, ws, self.email))


class NamingDuringTheBuild(Base):
    def test_a_name_chosen_early_does_not_stop_the_build(self):
        """It once filled in the address, and the real one was never made."""
        ws = self.studio(ws="PENDING", subdomain="amber-anvil", url="", railway_url="",
                         railway_service_id="", railway_volume_id="", sub="sub_1")
        with mock.patch.object(main.provisioner, "reconcile", lambda: None):
            self.client(self.email).post("/studio/name", data={
                "workspace_id": ws, "name": "my film"})
        self.reconcile()
        w = self.row(ws)
        self.assertEqual((w.status, w.subdomain, w.railway_url, w.url), (
            "ACTIVE", "my-film", "https://new-svc-1.up.railway.app",
            "https://my-film.screenboardstudio.com"))

    def test_twenty_minutes_is_a_problem_and_says_so(self):
        ws = self.studio(ws="PENDING", sub="sub_1")
        self.assertIn("Building your studio", self.client(self.email).get("/account").text)
        with db.session() as s:
            s.get(db.Workspace, ws).created_at = NOW() - dt.timedelta(minutes=21)
            s.commit()
        page = self.client(self.email).get("/account").text
        self.assertIn("Your studio isn’t ready yet", page)
        self.assertIn("Your subscription is safe.", page)


class ADeclinedCard(Base):
    def setUp(self):
        super().setUp()
        self.ws = self.studio(sub="sub_1")
        self.stripe["sub_1"] = facts(status="past_due", invoice="in_1",
                                     due=dt.datetime(2027, 1, 6))

    def tell(self, status="past_due"):
        told = main._handle_subscription_updated({"id": "sub_1", "status": status})
        if told:
            letters.payment_failed(**told)

    def test_the_page_says_so_with_the_way_to_fix_it(self):
        page = self.client(self.email).get("/account").text
        self.assertIn("Visa ending 4242 was declined. Update it by 6 January 2027 "
                      "to keep your studio.", page)
        self.assertIn(f'href="/studio/{self.ws}/card">Update card', page)
        self.assertIn("Open studio", page, "a declined card locks nobody out")

    def test_it_still_says_so_while_stripe_is_silent(self):
        self.tell()
        self.stripe.clear()
        page = self.client(self.email).get("/account").text
        self.assertIn("Your card was declined.", page)
        self.assertIn("Can’t check this right now", page)

    def test_one_mail_for_each_failed_payment(self):
        for _ in range(3):
            self.tell()
        self.assertEqual(len(self.mail), 1)
        self.assertEqual(self.mail[0][0], self.email)
        self.assertIn("by 6 January 2027", self.mail[0][2])
        self.stripe["sub_1"] = facts(status="past_due", invoice="in_2")
        self.tell()
        self.assertEqual(len(self.mail), 2)

    def test_paid_again_it_goes_quiet(self):
        self.tell()
        self.stripe["sub_1"] = facts()
        self.tell("active")
        self.assertNotIn("declined", self.client(self.email).get("/account").text)
        self.assertEqual(len(self.mail), 1)

    def test_the_new_card_replaces_the_old_and_pays(self):
        S = main.stripe
        sub = {"id": "sub_1", "status": "past_due",
               "customer": {"invoice_settings": {"default_payment_method": {"id": "pm_new"}}},
               "default_payment_method": {"id": "pm_old"}, "latest_invoice": {"id": "in_1"}}
        with mock.patch.object(S.Subscription, "retrieve", return_value=sub), \
             mock.patch.object(S.Subscription, "modify") as modify, \
             mock.patch.object(S.Invoice, "pay") as pay:
            r = self.client(self.email).get(f"/studio/{self.ws}/card/done")
            self.assertEqual(r.headers["location"], "/account")
            modify.assert_called_once_with("sub_1", default_payment_method="pm_new")
            self.assertEqual(pay.call_args.args, ("in_1",))
            modify.reset_mock(), pay.reset_mock()
            sub["default_payment_method"] = {"id": "pm_new"}   # came back unchanged
            self.client(self.email).get(f"/studio/{self.ws}/card/done")
            modify.assert_not_called(), pay.assert_not_called()


class ACardChangedAtStripe(Base):
    def test_the_card_shown_is_the_one_charged(self):
        card = lambda n: {"card": {"brand": "visa", "last4": n}}
        sub = {"status": "active", "default_payment_method": card("1111"),
               "customer": {"invoice_settings": {"default_payment_method": card("2222")}}}
        billing.forget("sub_c")
        with mock.patch.object(settings, "STRIPE_SECRET_KEY", "x"), \
             mock.patch.object(billing, "_fetch", return_value=sub):
            self.assertEqual(REAL_FACTS("sub_c")["card"], "Visa ending 1111")
        billing.forget("sub_c")

    def test_it_is_used_even_when_nobody_comes_back(self):
        self.studio(sub="sub_9")
        with db.session() as s:
            s.scalar(select(db.Purchase).where(
                db.Purchase.stripe_subscription_id == "sub_9")).stripe_customer_id = "cus_9"
            s.commit()

        def tell(before):
            event = {"type": "customer.updated", "data": {
                "object": {"id": "cus_9"}, "previous_attributes": before}}
            with mock.patch.object(main.stripe.Webhook, "construct_event", return_value=event), \
                 mock.patch.object(billing, "use_new_card") as used:
                r = TestClient(store).post("/stripe/webhook", content=b"{}",
                                           headers={"stripe-signature": "x"})
                self.assertEqual(r.status_code, 200, r.text)
            return [c.args for c in used.call_args_list]
        self.assertEqual(tell({"invoice_settings": {"default_payment_method": None}}), [("sub_9",)])
        self.assertEqual(tell({"email": "old@example.com"}), [])


class WhatTheReviewFound(Base):
    def test_two_fulfillments_of_a_kept_studio_make_one(self):
        """The insert that loses the race happened outside the `try`."""
        ws = self.trial()
        real, raced, sid = trials.keepable, [], f"cs_{uuid.uuid4().hex}"

        def keepable(*a):
            kept = real(*a)
            if not raced:   # the other door gets there first
                raced.append(1)
                self.pay(ws, sid=sid)
            return kept
        with mock.patch.object(trials, "keepable", keepable):
            self.pay(ws, sid=sid)
        self.assertEqual(self.row(ws).purchase, "PAID")

    def test_a_download_is_nothing_to_wait_for(self):
        with db.session() as s:
            s.add(db.Purchase(kind="download", tier="", email=self.email, status="PAID",
                              stripe_session_id=f"cs_{uuid.uuid4().hex}"))
            s.commit()
        self.assertEqual(self.client(self.email).get("/account/status").json()["pending"], 0)

    def test_a_taken_name_is_still_there_on_the_order_page(self):
        self.studio(sub="sub_n", ws="PENDING", subdomain="amber-anvil", url="", railway_url="")
        with db.session() as s:
            p = s.scalar(select(db.Purchase).where(db.Purchase.stripe_subscription_id == "sub_n"))
            main._detach_loaded(s, p)
        with mock.patch.object(main.stripe.checkout.Session, "retrieve",
                               return_value=types.SimpleNamespace(payment_status="paid")), \
             mock.patch.object(main, "_fulfill", return_value=p), \
             mock.patch.object(main, "_after_buying"):
            page = TestClient(store).get("/success?session_id=cs_x&name_error=taken&claim=North+Ridge").text
        self.assertIn("north-ridge is taken", page)


class StripesOwnPages(Base):
    def test_the_portal_cannot_cancel(self):
        """It cannot offer the work first; /studio/…/cancel does."""
        P = main.stripe.billing_portal
        ws = self.studio(sub="sub_1")
        billing._config.clear()
        self.addCleanup(billing._config.clear)
        with mock.patch.object(P.Configuration, "list",
                               return_value=types.SimpleNamespace(data=[])), \
             mock.patch.object(P.Configuration, "create",
                               return_value=types.SimpleNamespace(id="bpc")) as made, \
             mock.patch.object(P.Session, "create",
                               return_value=types.SimpleNamespace(url="https://stripe/x")) as opened:
            for path in ("card", "receipts"):
                r = self.client(self.email).get(f"/studio/{ws}/{path}")
                self.assertEqual(r.headers["location"], "https://stripe/x")
        f = made.call_args.kwargs["features"]
        self.assertFalse(f["subscription_cancel"]["enabled"])
        self.assertFalse(f["subscription_update"]["enabled"])
        self.assertEqual(made.call_count, 1)
        self.assertEqual({c.kwargs["customer"] for c in opened.call_args_list}, {"cus_1"})

    def test_only_the_owner_gets_there(self):
        ws = self.studio(sub="sub_1")
        for path in ("card", "receipts"):
            self.assertEqual(self.client("other@example.com").get(
                f"/studio/{ws}/{path}").status_code, 404)
            self.assertEqual(self.client().get(
                f"/studio/{ws}/{path}").headers["location"], "/signin")

    def test_a_silent_stripe_is_said_not_a_500(self):
        ws = self.studio(sub="sub_1")
        with mock.patch.object(billing, "portal", side_effect=main.stripe.StripeError("down")):
            r = self.client(self.email).get(f"/studio/{ws}/receipts")
        self.assertIn("Stripe isn’t answering",
                      self.client(self.email).get(r.headers["location"]).text)


class Letters(Base):
    def test_two_days_before_and_once(self):
        self.trial(days=1.9)
        with db.session() as s:
            s.scalar(select(db.Purchase)).created_at = NOW() - dt.timedelta(days=5)
            s.commit()
        self.assertEqual([letters.remind_trials() for _ in range(3)], [1, 0, 0])
        self.assertIn("carries on as it is", self.mail[0][2])

    def test_not_before_and_not_for_a_two_day_trial(self):
        self.trial(days=3)
        self.trial(days=1.9, subdomain="short")
        self.assertEqual(letters.remind_trials(), 0)

    def test_a_card_trial_is_told_the_price_or_nothing(self):
        self.studio(kind="card", ends=NOW() + dt.timedelta(days=1), sub="sub_1")
        with db.session() as s:
            s.scalar(select(db.Purchase)).created_at = NOW() - dt.timedelta(days=4)
            s.commit()
        self.assertEqual(letters.remind_trials(), 0, "Stripe did not say")
        self.stripe["sub_1"] = facts(status="trialing")
        self.assertEqual(letters.remind_trials(), 1)
        self.assertIn("$9.99 a month, on Visa ending 4242", self.mail[0][2])

    def test_a_license_is_mailed_once_whoever_gets_there_first(self):
        paid = types.SimpleNamespace(
            id=f"cs_{uuid.uuid4().hex}", mode="payment", payment_status="paid",
            metadata={"plan": "download-personal"}, customer="cus", subscription="",
            payment_intent="pi", customer_details={"email": self.email})
        with mock.patch.object(main.stripe.checkout.Session, "retrieve", return_value=paid):
            for _ in range(3):
                r = self.client().get("/success", params={"session_id": paid.id})
        self.assertIn("Thank you. It’s yours", r.text)
        self.assertEqual(len(self.mail), 1)
        self.assertIn("/download/", self.mail[0][2])


class TheOrderLinkIsNotASignIn(Base):
    def test_it_opens_the_studio_but_not_the_card_or_the_ending(self):
        ws = self.studio(sub="sub_1")
        self.stripe["sub_1"] = facts()
        with db.session() as s:
            p = s.get(db.Workspace, ws).purchase
            main._detach_loaded(s, p)
        v = account_view.page([p], {}, mine=False)["studios"][0]
        self.assertIn("/login#tok", v["door"])
        self.assertEqual((v["card"], v["receipts"], v["price"]), ("", False, ""))


class Words(unittest.TestCase):
    PAGES = ("signin", "key", "account", "cancel", "trial", "keep", "pending",
             "account_base", "router_unclaimed", "router_coming_soon",
             "router_unreachable")

    def test_no_page_speaks_in_our_words(self):
        for name in self.PAGES:
            t = (APP / "templates" / f"{name}.html").read_text(encoding="utf-8")
            t = re.sub(r"\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\}|<script.*?</script>|<[^>]*>", " ", t, flags=re.S)
            for word in ("provision", "workspace", "token", "redeem", "deploy",
                         "router", "railway", "tenant", " AI "):
                self.assertNotIn(word.lower(), t.lower(), f"{name}: {word}")

    def test_no_letter_is_smaller_than_ten_pixels(self):
        css = (APP / "static" / "account.css").read_text(encoding="utf-8")
        sizes = [int(n) for n in re.findall(r"(?:font-size:|font:[^;}]*?\s)(\d+)px", css)]
        self.assertGreater(len(sizes), 10)
        self.assertGreaterEqual(min(sizes), 15)

    def test_every_class_a_page_uses_has_a_style(self):
        css = (APP / "static" / "account.css").read_text(encoding="utf-8")
        for name in self.PAGES:
            t = (APP / "templates" / f"{name}.html").read_text(encoding="utf-8")
            # What a condition adds is read out of its quotes.
            t = re.sub(r'\{\{ "([^"]*)" if [^}]*\}\}', r"\1", t)
            for cls in re.findall(r'class="([^"]*)"', t):
                for c in cls.split():
                    self.assertIn(f".{c}", css, f"{name}: .{c}")


if __name__ == "__main__":
    unittest.main()
