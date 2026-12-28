"""Product tests never touch a real install, and never see a real key.

`app.paths` decides where the productions live ONCE, at import. Tests that
redirect it afterwards have to restore it, and whatever a test forgets to
redirect lands wherever it pointed first — which was the developer's own
productions. Found 2026-12-27: running the suite had been appending to
projects/the-beltminers' activity log and bumping its Bible revision for
months, and its state file named a test's mock_test.txt as the screenplay.

So the FIRST place it points is already a throwaway. Every test file
imports this before anything from app/ (test_isolation_guard enforces it).
It is not tests/__init__.py because `discover -s tests` never imports the
package; that file only makes `python -m unittest tests.test_x` find this.

The shell's own settings go too. OPENAI_API_KEY exported on one machine made
two tests pass there and fail in CI for four months. A test that needs a key
or a flag sets it itself.
"""
import atexit
import os
import shutil
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

if "app.paths" in sys.modules:
    raise RuntimeError("app was imported before tests/_isolated.py — the suite "
                       "would write to a real install. Import _isolated first.")

HOME = tempfile.mkdtemp(prefix="sb-suite-")
atexit.register(shutil.rmtree, HOME, ignore_errors=True)

for _k in [k for k in os.environ if k.startswith("SCREENBOARD_")] + [
        "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY",
        "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "REPLICATE_API_TOKEN"]:
    os.environ.pop(_k, None)
os.environ["SCREENBOARD_HOME"] = HOME
# A test key must never be shown to OpenAI: Settings asks what a key can use.
os.environ["SCREENBOARD_OFFLINE"] = "1"
