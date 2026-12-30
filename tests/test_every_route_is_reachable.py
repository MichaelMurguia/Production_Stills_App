"""Every route a user needs must be reachable from the UI.

This codebase's characteristic defect. In one day three capabilities were
found built end to end with no caller — a prompt editor, its Save, and
`unapprove_candidate` — each complete in `store.py`/`main.py` and
unreachable from any screen. The adversarial review then swept properly and
found ten more (F9), including `safety-zip`, whose own docstring reads *"it
was insurance with no way to collect it"* because the endpoint was added to
fix exactly that and the UI half was never built.

The existing test covered `POST /api/specs/{id}/candidates/{id}/*` only —
one shape out of 143 routes.

Two kinds of exemption, both of which must be NAMED rather than inferred:

- `SERVER_TO_SERVER` — a real consumer that is not this app's JS.
- `RETIRED` — a route whose mechanism is being deleted. It carries the
  finding that retired it, so the entry is a to-do rather than a shrug, and
  removing the route removes the entry.

Anything else with no caller is a feature that does not exist."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")
# Every client script, not only app.js: the SPA gained a second and third
# file (tutorial.js, tutorial-admin.js) and a route called from one of
# them is just as reachable as one called from the first. Globbing keeps
# this true for the next file too.
JS = "\n".join(p.read_text(encoding="utf-8")
               for p in sorted((ROOT / "app/static").glob("*.js")))
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
CLIENT = JS + "\n" + HTML
# panels.js names a route in two halves: a helper holds the take or the
# panel, and the call names the act.
_TAKE = "/api/specs/${s}/candidates/${c}/"
_ACTS = (re.findall(r'(?:takePath|noteCall)\(.*?"([a-z-]+(?:/[a-z]+)?)"', JS, re.S))
CLIENT += "\n" + "\n".join(f"`{_TAKE}{a}`" for a in _ACTS)
CLIENT += "\n" + "\n".join(f"`/api/specs/${{s}}/panels/${{p}}/{a}`"
                           for a in re.findall(r"\$\{base\}/([a-z-]+)", JS))
# reference.js: rfPost("move") and rfPost(`${id}/move`).
CLIENT += "\n" + "\n".join(f"`/api/references/{p}`" for p in re.findall(r'rfPost\([`"]([^`"]+)[`"]', JS))
if "/derive/${id.toLowerCase()}" in JS:
    CLIENT += "\n" + "\n".join(f"/api/specs/${{s}}/derive/{d.lower()}" for d in
                               re.findall(r"([A-Z]+):", re.search(r"const DERIVED = \{(.*?)\}", JS)[1]))

ROUTE_RE = re.compile(r'@app\.(get|post|put|delete|patch)\("([^"]+)"[,)]')

# Consumed by something that is not this app's JS. Each names its caller.
SERVER_TO_SERVER = {
    "/api/activity": "the log, kept for support (Status showed it until 2026-12-30)",
    "/login": "server-rendered login page (_LOGIN_HTML in app/main.py)",
    "/api/login": "the login form posts to it directly",
    "/connectors/openrouter/callback": "OAuth redirect target",
    "/api/preview-render": "storefront/app/main.py calls it server-to-server",
    # The server hands the client this URL in a response body
    # (main.py:1398 returns {"preview": "/api/connectors/preview-image/…"}),
    # so the caller is real but the path never appears as a literal.
    "/api/connectors/preview-image/{name}":
        "URL returned by POST /api/connectors/preview and rendered as an <img>",
    # Same shape: language_previews.state() returns this URL as `url`, and
    # the design-language card paints it as its background image.
    "/api/anchor-plates/{lib}/{name}":
        "the URLs come back from GET /api/anchor-plates (anchor_plates.manifest)",
    "/api/design-languages/previews/{slug}.png":
        "URL returned by GET /api/design-languages/previews, painted on the card",
    "/api/look-tests/{tid}/pictures/{n}":
        "URL returned by GET /api/look-tests for each picture, painted in Try the look",
    "/api/specs/{spec_id}/scene-image/file":
        "URL returned by GET /api/specs/{id}/scene-image, painted on the scene card",
}

# Routes whose mechanism is being removed. The value is the finding that
# retired it; delete the route and delete the row.
RETIRED = {
    "/api/specs/{spec_id}/revisions": "F1 — revisions are retired",
    "/api/specs/{spec_id}/consolidation": "F1 — the migration runs at boot",
    "/api/specs/{spec_id}/consolidate": "F1 — the migration runs at boot",
    "/api/bible/sections": "F9 — duplicate; bible_catalog rides GET /api/specs/{id}",
}


def routes() -> list[tuple[str, str]]:
    return [(verb, path) for verb, path in ROUTE_RE.findall(MAIN)]


# A path parameter, and what a caller may put in its place. Written with
# character classes rather than backslash escapes so the pattern survives
# being edited through a shell.
PARAM = re.compile("[{][a-z_]+[}]")
SEGMENT = "(?:[$][{][^}]+[}]|[A-Za-z0-9_.-]+)"


def has_caller(path: str) -> bool:
    """A caller is the path with its parameters relaxed.

    A parameter matches either an interpolation —
    `/api/specs/{spec_id}/panels/{panel_id}/prompt` against
    `/api/specs/${specId}/panels/${p.id}/prompt` — or a LITERAL segment,
    because a route with a parameter can be called with a constant:
    `/api/styles/{library}` is reached by
    `api("/api/styles/cinematography")`. Only interpolation was matched
    until 2026-08-22, so a genuinely reachable route read as an orphan.

    A query string or a trailing segment does not break the match.
    """
    pattern = SEGMENT.join(re.escape(part) for part in PARAM.split(path))
    return re.search(pattern, CLIENT) is not None


class EveryRouteIsReachable(unittest.TestCase):
    def test_the_sweep_sees_the_whole_surface(self):
        """If this collapses, the test below is passing vacuously."""
        self.assertGreater(len(routes()), 100)

    def test_every_route_has_a_caller_or_a_named_exemption(self):
        orphans = []
        for verb, path in routes():
            if path in SERVER_TO_SERVER or path in RETIRED:
                continue
            if not has_caller(path):
                orphans.append(f"{verb.upper()} {path}")
        self.assertEqual(orphans, [], "routes with no caller and no named "
                                      "exemption — a feature that does not exist")

    def test_exemptions_are_not_a_dumping_ground(self):
        """Every exemption names a real route. A stale entry would hide a
        genuine orphan behind a path that no longer exists."""
        paths = {p for _, p in routes()}
        for p in {**SERVER_TO_SERVER, **RETIRED}:
            self.assertIn(p, paths, f"exemption for a route that is gone: {p}")

    def test_a_retired_route_names_the_finding_that_retired_it(self):
        for p, why in RETIRED.items():
            self.assertRegex(why, r"^F\d+", f"{p} must cite its finding")

    def test_the_retired_list_only_shrinks(self):
        """A guard on the guard: this list is a to-do, not a category. If it
        grows, something was retired without being removed."""
        self.assertLessEqual(len(RETIRED), 5,
                             "new entries belong in the code's deletion, not here")


class TheCandidateRoutesKeepTheirOwnCheck(unittest.TestCase):
    """The original narrow test, kept — it is the one that found the
    unapprove verb, and a regression there is worth naming specifically."""

    def test_every_candidate_route_has_a_caller(self):
        for verb, path in routes():
            if "/candidates/{cand_id}/" not in path:
                continue
            seg = path.rsplit("/", 1)[-1]
            self.assertRegex(CLIENT, rf"/{re.escape(seg)}[`?]",
                             f"{verb.upper()} {path} has no caller")


if __name__ == "__main__":
    unittest.main()
