"""Draft 7 credits: draft7/collage_sources.md (every picture on the stage, the face walls and the title).

    python tools/v7_docs.py
"""
import importlib.util
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
D6 = ROOT / "draft6"
D7 = ROOT / "draft7"
SRC_RE = re.compile(r"^(file|pool|still|hero|book):")


def walk(node, out):
    """Collect every source string (file:/pool:/still:/hero:/book:) anywhere in the scene list."""
    if isinstance(node, dict):
        for v in node.values():
            walk(v, out)
    elif isinstance(node, list):
        for v in node:
            walk(v, out)
    elif isinstance(node, str) and SRC_RE.match(node):
        out.add(node)


def main():
    scenes = yaml.safe_load((D7 / "scenes.yaml").read_text())
    srcs = set()
    walk(scenes, srcs)
    spec = importlib.util.spec_from_file_location("r7", ROOT / "tools" / "render_v7.py")
    r6 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(r6)
    srcs |= set(r6.Renderer.FACES) | {"file:assets/public_domain/flood_tablet.jpg"}
    # the face walls in chapter VII also draw portraits from the collage pool
    srcs |= {f"pool:{k}" for th in ("faces", "portrait") for k in r6.BY_THEME.get(th, [])}
    v6 = json.loads((D6 / "asset_credits.json").read_text())
    v4 = json.loads((ROOT / "draft5" / "asset_credits.json").read_text())
    img1 = json.loads((ROOT / "build" / "image_credits.json").read_text())
    md = ["# Image credits (draft 7)", "",
          "Every picture in the finished film, with its licence as recorded at download time. Books named in the narration "
          "appear as their covers (fair use, commentary) or as plain typographic plates drawn by the renderer. "
          "The drifting background collage comes from the draft 2–3 pools, filtered to exclude religious, heavenly and occult "
          "subjects; those pieces are credited in `draft2/collage_sources.md` and `draft3/collage_sources.md`.", "",
          "| Picture | Title | Licence | Source |", "|---|---|---|---|"]
    rows, plates = [], []
    for s in sorted(srcs):
        kind, val = s.split(":", 1)
        if kind == "book":
            plates.append(val.replace("|", ", "))
            continue
        if kind == "file" and val.startswith("assets/v6/"):
            role = Path(val).stem
            v = v6.get(role, {})
            rows.append((role, v.get("title", ""), v.get("licence", ""), v.get("page", "")))
        elif kind == "file" and val.startswith("assets/v4/"):
            role = Path(val).stem
            v = v4.get(role, {})
            rows.append((role, v.get("title", ""), v.get("licence", ""), v.get("page", "")))
        elif kind in ("file", "still", "hero"):
            hid = Path(val).stem
            v = img1.get(hid, {})
            rows.append((hid, v.get("subject", ""), v.get("licence", ""), v.get("page") or v.get("url", "")))
        elif kind == "pool":
            v = r6.ALLPOOL.get(val, {})
            rows.append((val, v.get("title", ""), v.get("licence", ""), v.get("page", "")))
    seen = set()
    for k, title, lic, page in rows:
        if k in seen:
            continue
        seen.add(k)
        link = f"[link]({page})" if page else ""
        md.append(f"| `{k}` | {re.sub(r'[|]', '/', title)[:110]} | {lic} | {link} |")
    if plates:
        md += ["", "Typographic plates (drawn by the renderer, no cover art): " + "; ".join(f"*{p}*" for p in sorted(plates)) + "."]
    md += ["", "Copyrighted characters and covers (Link, Aragorn, Frodo, Sam, Nausicaä, Master Chief, Goku, *Ocarina of Time*, "
           "*The Hero with a Thousand Faces*, *The Beginning of Infinity*) appear mid-size, only while the narration discusses them, "
           "as commentary. The *Star Wars* and *Blade Runner 2049* posters are not used."]
    (D7 / "collage_sources.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("wrote draft7/collage_sources.md", len(seen), "pictures,", len(plates), "plates")


if __name__ == "__main__":
    main()
