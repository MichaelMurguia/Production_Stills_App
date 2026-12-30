"""This is a tool (user, 2026-12-30). No screen says "AI", and a service is
named only where one is chosen or connected, or in the errors listed here."""
import _isolated  # noqa: F401

import ast
import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
AI = re.compile(r"\bAI\b")
NAMES = re.compile(r"\b(AI|ChatGPT|OpenAI|Gemini|Anthropic)\b")
# Choosing or connecting a model, the one place each is allowed.
ALLOWED = ("Connect OpenAI or Gemini in Settings first.",
           "Only OpenAI and Gemini models can edit a take. Connect one in Settings.")
# Where models are chosen and run, so their names are data there.
MODEL_FILES = {"generate.py", "narrative.py", "connectors.py", "main.py", "mockflow.py", "autofill.py",
               "the_read.py", "openai_models.py"}


def script(path: Path) -> str:
    """The file without its comments."""
    s = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    return "\n".join(re.sub(r"(^|\s)//\s.*$", "", x) for x in s.splitlines())


def said(path: Path):
    """Every string in a Python file that is not a docstring."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            yield n.lineno, n.value


class Words(unittest.TestCase):
    def check(self, bad):
        self.assertEqual(bad, [])

    def test_no_page_says_it(self):
        bad = []
        for f in sorted((APP / "static").glob("*.js")):
            # Settings and the model lists are in these two, so names are fine there.
            rule = AI if f.name in ("app.js", "models.js") else NAMES
            for i, line in enumerate(script(f).splitlines(), 1):
                for ok in ALLOWED:
                    line = line.replace(ok, "")
                if rule.search(line):
                    bad.append(f"{f.name}: {line.strip()[:120]}")
        self.check(bad)

    def test_the_shell_and_the_tutorials_do_not(self):
        files = [APP / "static/index.html", *(APP / "content").rglob("*.json"),
                 APP.parent / "docs/USER_GUIDE.md"]
        self.check([f"{f.name}: {x.strip()[:120]}" for f in files
                    for x in f.read_text(encoding="utf-8").splitlines() if AI.search(x)])

    def test_the_server_does_not(self):
        bad = []
        for f in sorted(APP.glob("*.py")):
            for line, text in said(f):
                # locations.py: initials that stay capitals in a place's name.
                if text != "AI" and AI.search(text):
                    bad.append(f"{f.name}:{line}: {text[:120]}")
        self.check(bad)

    def test_no_refusal_names_a_service(self):
        bad = []
        for f in sorted(APP.glob("*.py")):
            if f.name in MODEL_FILES:
                continue
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for r in (n for n in ast.walk(tree) if isinstance(n, ast.Raise)):
                bad += [f"{f.name}:{r.lineno}: {c.value[:120]}" for c in ast.walk(r)
                        if isinstance(c, ast.Constant) and isinstance(c.value, str) and NAMES.search(c.value)]
        self.check(bad)


if __name__ == "__main__":
    unittest.main()
