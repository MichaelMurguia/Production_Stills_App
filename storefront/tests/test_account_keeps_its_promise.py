"""Regression, user-hit 2026-08-22 on the live site.

A customer redeemed a trial code and sat on /account for ten minutes
under the line "your studio is being set up — it appears right here the
moment it's ready". It does not. The page was static: no poll, no
refresh, no timeout, nothing.

Checkout had polled since it existed: its own page then hit
`/success/status` every eight seconds and reloads when the workspace goes
ACTIVE. A TRIAL redeem lands on /account instead (`/trial/redeem`
redirects to `/account?trial=1`), and this page never learned to. The
copy made a promise only a poller can keep.
"""
from __future__ import annotations

import _offline  # noqa: F401 — no real network in tests
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ACCOUNT = (ROOT / "app" / "templates" / "account.html").read_text(encoding="utf-8")
JS = (ROOT / "app" / "static" / "account.js").read_text(encoding="utf-8")
MAIN = (ROOT / "app" / "main.py").read_text(encoding="utf-8")


class TheAccountPageChecksBack(unittest.TestCase):
    def seg(self):
        i = JS.index('const page = $("main[data-counts]")')
        return JS[i:JS.index('main[data-reload]')]

    def test_it_polls_both_ways_in(self):
        """/account for someone signed in, the order link for someone not."""
        self.assertIn('"/account/status"', self.seg())
        self.assertIn("/success/status?session_id=", self.seg())
        self.assertIn("setTimeout(ask, 8000)", self.seg())
        self.assertIn("return again();", self.seg())

    def test_it_does_nothing_when_there_is_nothing_to_wait_for(self):
        self.assertIn("if (was.pending)", self.seg())

    def test_a_long_wait_is_stated_with_a_way_out(self):
        """Twenty minutes, then it says so (tests/test_account_page.py)."""
        self.assertIn("s >= +clock.dataset.slow", JS)
        self.assertIn("It keeps trying by itself, and it will open here.", ACCOUNT)
        self.assertIn("mailto:help@screenboardstudio.com", ACCOUNT)


class TheStatusEndpointCarriesStateOnly(unittest.TestCase):
    def endpoint(self):
        i = MAIN.index('@app.get("/account/status")')
        return MAIN[i:MAIN.index('@app.get("/success/status")')]

    def test_it_answers_for_the_signed_in_account_only(self):
        seg = self.endpoint()
        self.assertIn("request.state.account_email", seg)
        self.assertIn("db.Purchase.email == email", seg)

    def test_an_anonymous_caller_learns_nothing(self):
        seg = self.endpoint()
        i = seg.index("if not email:")
        self.assertIn('{"pending": 0, "failed": 0, "active": 0}', seg[i:i + 120])

    def test_it_returns_counts_not_records(self):
        """Same contract as /success/status: state only, never a
        credential, never an address."""
        seg = self.endpoint()
        for leak in ("subdomain", "license", "token", "stripe"):
            self.assertNotIn(leak, seg.lower(), leak)


class TheTrialRedeemLandsWhereThePollerIs(unittest.TestCase):
    def test_redeem_redirects_to_the_account_page(self):
        i = MAIN.index('def trial_redeem(')
        seg = MAIN[i:i + 1400]
        self.assertIn('RedirectResponse("/account?trial=1"', seg)

    def test_and_provisioning_is_actually_triggered(self):
        """The poller can only report what reconcile does. If redeeming
        stopped scheduling it, the page would poll politely for ever."""
        i = MAIN.index('def trial_redeem(')
        seg = MAIN[i:i + 1400]
        self.assertIn("provisioner.ensure_workspace_row(s, purchase)", seg)
        self.assertIn("background.add_task(provisioner.reconcile)", seg)


if __name__ == "__main__":
    unittest.main()
