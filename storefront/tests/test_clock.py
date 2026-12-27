"""The clock: a lapsed trial ends and a failed build is retried without
anyone visiting the store, and a healthy studio is never touched by it.

Run from storefront/:  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import _offline  # noqa: F401 — no real network in tests
import datetime as dt
import os
import sys
import tempfile
import threading
import unittest
import uuid
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmpdir = tempfile.mkdtemp(prefix="storefront-clock-")
os.environ.setdefault(
    "DATABASE_URL",
    "sqlite:///" + os.path.join(_tmpdir, "test.db").replace("\\", "/"))

from app import db, main, provisioner, settings  # noqa: E402


class FakeRailway:
    """Records (verb, service id) so a test can say who was touched."""

    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def __getattr__(self, verb):
        def call(target="", *a, **k):
            self.calls.append((verb, target))
            if self.fail:
                raise RuntimeError("railway said no")
            return f"{verb}-{uuid.uuid4().hex[:8]}"
        return call

    def touched(self, service_id):
        return [v for v, t in self.calls if t == service_id]


class ClockTests(unittest.TestCase):
    def setUp(self):
        for k in ("RAILWAY_API_TOKEN", "RAILWAY_PROJECT_ID",
                  "RAILWAY_ENVIRONMENT_ID"):
            p = mock.patch.object(settings, k, "x")
            p.start()
            self.addCleanup(p.stop)
        # The suite shares one database: settle other tests' leftovers.
        provisioner._retry.clear()
        provisioner._reconcile_again.clear()
        provisioner.sweep_due(FakeRailway())
        provisioner._retry.clear()

    def studio(self, *, ws_status="ACTIVE", ends_in=None, status="PAID"):
        with db.session() as s:
            p = db.Purchase(kind="cloud", tier="personal", status=status,
                            email="clock@example.com",
                            stripe_session_id=f"t_{uuid.uuid4().hex}")
            if ends_in is not None:
                p.trial_kind = "code"
                p.trial_ends_at = dt.datetime.utcnow() + dt.timedelta(
                    minutes=ends_in)
            s.add(p)
            s.flush()
            svc = f"svc-{p.id}" if ws_status == "ACTIVE" else ""
            s.add(db.Workspace(
                purchase_id=p.id, status=ws_status, railway_service_id=svc,
                subdomain=f"clock-{uuid.uuid4().hex[:8]}"))
            s.commit()
            return p.id, svc

    def state(self, pid):
        with db.session() as s:
            p = s.get(db.Purchase, pid)
            return p.status, p.workspace.status

    def test_a_lapsed_trial_ends_and_healthy_studios_are_left_alone(self):
        gone, gone_svc = self.studio(ends_in=-1)
        live, live_svc = self.studio()
        trial, trial_svc = self.studio(ends_in=60)
        rw = FakeRailway()
        out = provisioner.sweep_due(rw)
        self.assertEqual((out["expired"], out["revoked"]), (1, 1))
        self.assertEqual(self.state(gone), ("EXPIRED", "REVOKED"))
        self.assertIn("delete_service", rw.touched(gone_svc))
        self.assertEqual(self.state(live), ("PAID", "ACTIVE"))
        self.assertEqual(self.state(trial), ("PAID", "ACTIVE"))
        self.assertEqual(rw.touched(live_svc) + rw.touched(trial_svc), [])

    def test_nothing_due_calls_nothing(self):
        self.studio()
        rw = FakeRailway()
        self.assertFalse(any(provisioner.sweep_due(rw).values()))
        self.assertEqual(rw.calls, [])

    def test_a_failed_build_is_retried_and_backs_off_while_it_keeps_failing(self):
        pid, _ = self.studio(ws_status="FAILED")
        bad, now = FakeRailway(fail=True), [1000.0]
        with mock.patch.object(provisioner.time, "monotonic", lambda: now[0]):
            waits = []
            for _ in range(5):
                provisioner.sweep_due(bad)
                waits.append(provisioner._retry[pid][1])
                before = len(bad.calls)
                now[0] += waits[-1] - 1
                provisioner.sweep_due(bad)
                self.assertEqual(len(bad.calls), before, "tried too soon")
                now[0] += 1
            self.assertEqual(waits, [600, 1200, 2400, 3600, 3600])
            provisioner.sweep_due(FakeRailway())
        self.assertEqual(self.state(pid), ("PAID", "ACTIVE"))
        provisioner.sweep_due(FakeRailway())
        self.assertNotIn(pid, provisioner._retry)

    def test_a_cancellation_whose_delete_failed_is_retried(self):
        pid, svc = self.studio(status="CANCELED")
        provisioner.sweep_due(FakeRailway(fail=True))
        self.assertEqual(self.state(pid)[1], "ACTIVE")
        provisioner._retry.clear()
        provisioner.sweep_due(FakeRailway())
        self.assertEqual(self.state(pid)[1], "REVOKED")

    def test_an_event_that_lands_mid_sweep_gets_its_full_reconcile(self):
        self.studio(ends_in=-1)
        rw, real, seen = FakeRailway(), provisioner._reconcile, []

        def spy(railway, out, only=None):
            seen.append(only)
            if len(seen) == 1:
                self.assertIn("skipped", provisioner.reconcile(rw))
            return real(railway, out, only)
        with mock.patch.object(provisioner, "_reconcile", spy):
            provisioner.sweep_due(rw)
        self.assertEqual(len(seen), 2)
        self.assertIsNone(seen[1], "the second pass must be the full one")

    def test_the_clock_survives_an_error_and_keeps_ticking(self):
        stop, ticks = threading.Event(), []

        def tick(_railway):
            ticks.append(1)
            if len(ticks) == 3:
                stop.set()
            raise RuntimeError("database went away")
        with mock.patch.object(provisioner, "SWEEP_EVERY", 0.001), \
                mock.patch.object(provisioner, "sweep_due", tick), \
                mock.patch("builtins.print"):
            provisioner.run_clock(stop)
        self.assertEqual(len(ticks), 3)

    # -- the log says why, and a missed update is retried -------------------

    def fleet(self, sha="newsha"):
        """Pretend to be a freshly booted store on `sha`."""
        p = mock.patch.dict(os.environ, {"RAILWAY_GIT_COMMIT_SHA": sha})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(setattr, provisioner, "_missed", None)
        provisioner._missed = None
        with db.session() as s:
            provisioner._set_fleet_marker(s, "oldsha")

    def marker(self):
        with db.session() as s:
            return provisioner._fleet_marker(s)

    def test_every_railway_failure_says_why_in_the_log(self):
        self.fleet()
        self.studio(status="CANCELED")
        self.studio(ws_status="FAILED")
        self.studio()
        with mock.patch("builtins.print") as out:
            provisioner.sweep_due(FakeRailway(fail=True))
            provisioner.auto_update_tenants(FakeRailway(fail=True))
        said = [str(c.args[0]) for c in out.call_args_list]
        for what in ("shutdown", "build", "update"):
            self.assertTrue(any(f"{what} failed for" in l
                                and "railway said no" in l for l in said), what)

    def test_deleting_a_studio_names_its_environment(self):
        # A project token may not delete "in every environment".
        from app import railway
        with mock.patch.object(railway, "_gql") as gql, \
                mock.patch.object(railway, "environment_id", lambda: "env-1"):
            railway.delete_service("svc-1")
        query, variables = gql.call_args.args
        self.assertIn("environmentId: $environmentId", query)
        self.assertEqual(variables, {"id": "svc-1", "environmentId": "env-1"})

    def test_a_studio_with_no_address_says_so(self):
        pid, _ = self.studio()
        rw = FakeRailway()
        rw.service_domains = lambda _svc: []
        with mock.patch("builtins.print") as out, \
                mock.patch.object(provisioner, "_domain_serves",
                                  lambda _d: False):
            provisioner.reconcile(rw)
        self.assertTrue(any("address lookup failed" in str(c.args[0])
                            and f"purchase {pid})" in str(c.args[0])
                            for c in out.call_args_list))

    def test_only_the_studio_that_missed_the_update_is_retried(self):
        self.fleet()
        _, bad_svc = self.studio()
        _, good_svc = self.studio()
        now = [1000.0]

        class OneBad(FakeRailway):
            def deploy_latest(self, svc, sha=""):
                self.calls.append(("deploy_latest", svc))
                if svc == bad_svc:
                    raise RuntimeError("not authorized")
        with mock.patch.object(provisioner.time, "monotonic", lambda: now[0]), \
                mock.patch("builtins.print"):
            provisioner.auto_update_tenants(OneBad())
            self.assertEqual(self.marker(), "oldsha")
            rw = FakeRailway()
            self.assertEqual(provisioner.retry_missed_updates(rw), {})
            self.assertEqual(rw.calls, [], "tried too soon")
            now[0] += 600
            still_bad = OneBad()
            provisioner.retry_missed_updates(still_bad)
            self.assertEqual(provisioner._missed["wait"], 1200)
            self.assertEqual(still_bad.touched(good_svc), [])
            now[0] += 1200
            out = provisioner.retry_missed_updates(rw)
        self.assertEqual((len(out["updated"]), out["failed"]), (1, []))
        self.assertIn("deploy_latest", rw.touched(bad_svc))
        self.assertEqual(rw.touched(good_svc), [])
        self.assertEqual(self.marker(), "newsha")
        self.assertIsNone(provisioner._missed)

    def test_an_old_store_never_pushes_studios_backwards(self):
        self.fleet()
        self.studio()
        with mock.patch("builtins.print"):
            provisioner.auto_update_tenants(FakeRailway(fail=True))
        provisioner._missed["next"] = 0
        with db.session() as s:  # a newer store updated the fleet
            provisioner._set_fleet_marker(s, "newersha")
        rw = FakeRailway()
        self.assertEqual(provisioner.retry_missed_updates(rw), {})
        self.assertEqual(rw.calls, [])
        self.assertEqual(self.marker(), "newersha")

    def test_the_clock_retries_missed_updates(self):
        stop = threading.Event()
        with mock.patch.object(provisioner, "SWEEP_EVERY", 0.001), \
                mock.patch.object(provisioner, "sweep_due",
                                  side_effect=RuntimeError("db")), \
                mock.patch.object(provisioner, "retry_missed_updates",
                                  side_effect=lambda _r: stop.set() or {}), \
                mock.patch("builtins.print"):
            provisioner.run_clock(stop)
        self.assertTrue(stop.is_set())

    def test_the_store_starts_the_clock(self):
        started = threading.Event()
        with mock.patch.object(provisioner, "run_clock",
                               lambda stop: started.set()):
            main._clock_on_start()
            self.assertTrue(started.wait(5))
        self.assertIn(main._clock_on_start, main.store.router.on_startup)


if __name__ == "__main__":
    unittest.main()
