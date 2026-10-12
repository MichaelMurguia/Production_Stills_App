"""Storefront tests never touch the network.

reconcile() probes an ACTIVE studio's branded address over real HTTPS
(provisioner._domain_serves). Fourteen test files reach reconcile and only
two stubbed the probe, so the suite's outcome depended on the network it ran
on: on 2026-10-11 the connect stalled and the suite hung for good.

Every test file imports this first (test_offline_guard enforces it). It is
not tests/__init__.py because `discover -s tests` never imports the package.
A test that checks the probe's effect swaps in its own answer, as
test_accounts and test_audit_fixes do.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# BEFORE anything from app/ is imported: app.settings reads DATABASE_URL
# once, at import. This module used to import provisioner first, so every
# test file's own temporary database was set too late and the whole suite
# ran against the developer's storefront.db (found 2026-10-11: 195 test
# purchases in it, and every run after the first failing on their ids).
os.environ.setdefault(
    "DATABASE_URL",
    "sqlite:///" + os.path.join(tempfile.mkdtemp(prefix="sf-tests-"), "test.db").replace("\\", "/"))

from app import provisioner  # noqa: E402

provisioner._domain_serves = lambda domain: False
