"""Render the rendering-style calibration plates.

    python -m scripts.render_style_plates <out_folder> [--engine openai]

Ten rendering styles x three locked scenes (Object, Figure, Environment),
from the same prompts `render_style_prompts` writes — so a plate can only
show a style the app defines. Files land as `<Scene>_<Style>.png`, the
names `import_style_plates` maps without a rule per file:

    python -m scripts.import_style_plates rendering <out_folder>

The subject is held still across styles the only way a model allows: each
scene is rendered once in Production Painting first, and that frame rides
as the reference for the other nine, which are told to keep everything
but the medium. Without it, ten independent renders draw ten different
haulers and the set compares nothing.

Resumable: a file already in the folder is not rendered again. Spends one
image call per missing file, at the panel quality.
"""
from __future__ import annotations

import concurrent.futures as cf
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import generate, style_docs  # noqa: E402
from scripts import render_style_prompts as rsp  # noqa: E402

ANCHOR = "rend-production-painting"
SIZE, ASPECT = "1K", "16:9"     # 1360 wide: above the 1280 plate width
WORKERS = 3

HOLD = """LOCKED REFERENCE

The attached image is this calibration's locked frame for this scene,
painted in Production Painting. Reproduce the SAME vehicle, the same
driver, the same location, the same camera position and framing, the same
light and the same palette. Change ONLY the rendering medium, as the
RENDERING STYLE below describes. Do not copy the reference's brushwork."""


def filename(scene_label: str, style: dict) -> str:
    words = re.sub(r"[^A-Za-z0-9]+", " ", style["name"]).split()
    return f"{scene_label}_{'_'.join(words)}.png"


def prompt(style: dict, code: str, label: str, scene: str, held: bool) -> str:
    text = rsp.block(style, code, label, scene).strip().strip("`").strip()
    text = text[len("text"):].lstrip() if text.startswith("text") else text
    return (HOLD + "\n\n" + text) if held else text


def jobs(out: pathlib.Path):
    styles = style_docs.styles("rendering")
    anchor = next(s for s in styles if s["key"] == ANCHOR)
    first = [(anchor, sc, None) for sc in rsp.SCENES]
    rest = [(st, sc, out / filename(sc[1], anchor))
            for st in styles if st["key"] != ANCHOR for sc in rsp.SCENES]
    return first, rest


def render_one(engine: str, out: pathlib.Path, style: dict, sc, ref) -> str:
    code, label, scene = sc
    dest = out / filename(label, style)
    if dest.exists():
        return f"kept     {dest.name}"
    refs = [ref] if ref and ref.exists() else []
    generate.render_to(engine, prompt(style, code, label, scene, bool(refs)),
                       refs, SIZE, ASPECT, dest)
    return f"rendered {dest.name}" + (" (held to the anchor)" if refs else "")


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    out = pathlib.Path(args[0])
    engine = args[args.index("--engine") + 1] if "--engine" in args else generate.image_engine()
    if not engine:
        raise SystemExit("no image engine connected")
    out.mkdir(parents=True, exist_ok=True)
    first, rest = jobs(out)
    failed = []
    for batch in (first, rest):     # the anchors exist before anything leans on them
        with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futs = {pool.submit(render_one, engine, out, st, sc, ref): (st, sc)
                    for st, sc, ref in batch}
            for f in cf.as_completed(futs):
                st, sc = futs[f]
                try:
                    print(f.result(), flush=True)
                except Exception as e:
                    failed.append(f"{filename(sc[1], st)}: {e}")
                    print(f"FAILED   {filename(sc[1], st)}: {str(e)[:200]}", flush=True)
    print(f"done — {len(failed)} failed" if failed else "done — all 30 present")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
