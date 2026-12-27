"""A purchase belongs to its buyer however they typed their address.

Found 2026-12-27: Jane@Example.com at checkout, jane@example.com at sign-in,
and an account page that said "Nothing here yet"."""
from __future__ import annotations

import _offline  # noqa: F401 — no real network in tests
import types
import unittest
import uuid
from unittest import mock

from fastapi.testclient import TestClient
from sqlalchemy import select, text

import app.main as main
from app import auth, db
from app.main import _fulfill, store


class OneBuyerOneSpelling(unittest.TestCase):
    def setUp(self):
        tag = uuid.uuid4().hex[:8]
        self.typed, self.email = f" Jane.{tag.upper()}@Example.COM ", f"jane.{tag}@example.com"
        self.client = TestClient(store, base_url="https://testserver")
        self.client.cookies.set(auth.SESSION_COOKIE, auth.make_session(self.email))

    def buy(self, plan):
        return _fulfill(types.SimpleNamespace(
            id=f"cs_{uuid.uuid4().hex}", metadata={"plan": plan},
            mode="subscription" if plan.startswith("cloud") else "payment",
            customer="cus", subscription="sub", payment_intent="pi",
            payment_status="paid", customer_details={"email": self.typed}))

    def test_a_download_reaches_the_account_page(self):
        p = self.buy("download-personal")
        self.assertEqual(p.email, self.email)
        self.assertIn(p.license.token, self.client.get("/account").text)

    def test_a_studio_can_be_canceled(self):
        ws = self.buy("cloud-personal").workspace.id
        self.assertIn(f"/studio/{ws}/cancel", self.client.get("/account").text)
        self.assertEqual(self.client.get(f"/studio/{ws}/cancel").status_code, 200)

    def test_recovery_mail_finds_it(self):
        self.buy("download-personal")
        with mock.patch.object(main.mailer, "configured", lambda: True), \
             mock.patch.object(main, "_send_recovery") as send:
            self.client.post("/recover", data={"email": self.typed})
        self.assertEqual(send.call_args[0][0], self.email)

    def test_boot_corrects_older_rows_and_only_those(self):
        pid = self.buy("download-personal").id
        with db.engine.begin() as c:   # as the old code stored it
            c.execute(text("UPDATE purchases SET email = :e WHERE id = :i"),
                      {"e": self.typed, "i": pid})
        self.assertIn("Nothing here yet", self.client.get("/account").text)
        with mock.patch("builtins.print") as said:
            db.init_db()
            db.init_db()
        self.assertEqual(said.call_count, 1, "a second boot has nothing to do")
        with db.session() as s:
            self.assertEqual(s.scalar(select(db.Purchase.email).where(
                db.Purchase.id == pid)), self.email)
        self.assertNotIn("Nothing here yet", self.client.get("/account").text)


if __name__ == "__main__":
    unittest.main()
