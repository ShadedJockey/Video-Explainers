"""Draft 6 renderer: "The Hero With Infinite Faces", the finished film (1080×1920), narrated in the author's cloned voice.

    python tools/render_v6.py preview              → draft6/build/preview_540x960.mp4
    python tools/render_v6.py final                → final/hero_infinite_faces_v6_vertical.mp4 (two-pass, under 100 MB)
    python tools/render_v6.py still [--safe] s1.12~tentative s3.4@0.8 …   → draft6/build/still_<ref>.png

Design: draft6/DESIGN.md · stage: draft6/scenes.yaml · settings: draft6/config.yaml · script: draft6/narration.md
Times can point at a spoken word: s1.3~fantasy (from draft6/build/words.json, made by tools/v6_align.py).
Layout (1080×1920): header tags y 230 · narration strips y 300–740 · stage y 780–1430 · x 60–940 (TikTok-safe).
"""
import json
import math
import os
import random
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
D4 = ROOT / "draft6"
CFG = yaml.safe_load((D4 / "config.yaml").read_text())
TIMING = json.loads((D4 / "build" / "timing.json").read_text())
SCENES = yaml.safe_load((D4 / "scenes.yaml").read_text())
CUTSPEC = yaml.safe_load((ROOT / "assets" / "cutouts.yaml").read_text(encoding="utf-8"))
Image.MAX_IMAGE_PIXELS = None
SECS = TIMING["sections"]
WORDS = json.loads((D4 / "build" / "words.json").read_text()) if (D4 / "build" / "words.json").exists() else []
ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
DUR = TIMING["duration"]
MISSING = set()
RELIGIOUS = re.compile(
    r"\b(angel\w*|saint|st\.|christ\w*|jesus|madonna|virgin|gods?|goddess|heaven\w*|paradise|paradiso|church|cathedral|bible|biblical|"
    r"apostle|crucif\w*|resurrect\w*|holy|divine|prophet|moses|lucifer|devil|demon\w*|hell|inferno|purgatory|psalm|gospel|monk|nun|"
    r"bishop|pope|temple|buddha\w*|bodhisattva|shiva|vishnu|krishna|deity|deities|altar|sacred|relig\w*|prayer|annunciation|nativity|"
    r"trinity|baptism|cross|crucifix|cherub\w*|seraph\w*|soul|spirit\w*|zodiac|astrolog\w*|alchem\w*|kabbal\w*|tarot|rosicruc\w*|"
    r"mystic\w*|occult|hermetic|shaman\w*|rosary|funerary|mummy|tomb|death|skull\w*|skeleton|races|slave|mask\w*|masquerade|egungun|ritual\w*|ceremon\w*|idol\w*|reliquar\w*|goddess\w*|eve|adam|noah|ark|abraham|isaac|jacob|solomon|judith|samson|jonah|magi|lord|rama|sita|lakshmana|ravana|ramayana|mahabharata|hanuman|ganesh\w*|durga|garuda|hindu|buddhist|jain|jina|tirthankara|avalokiteshvara|kannon|amida|arhat|lohan|tara|jerusalem|teotihuacan|olmec|aztec|faun|satyr|nymph\w*|venus|jupiter|zeus|apollo|minerva|mars|bacchus|cupid|psyche|mercury|neptune|pluto|diana|juno|vulcan|hercules|herakles|mythological|allegor\w*)\b", re.I)


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x, p=3):
    x = clamp(x)
    return 1 - (1 - x) ** p


def ease_in(x):
    x = clamp(x)
    return x * x * x


# ── time references ─────────────────────────────────────────
def sec(i):
    return next(s for s in SECS if s["id"] == i)


def _norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower().replace("ä", "a"))


def word_time(si, li, phrase):
    """When `phrase` is spoken in section si, line li (word-level alignment), else a character-proportion estimate."""
    toks = [_norm(x) for x in phrase.split() if _norm(x)]
    rec = next((r for r in WORDS if r["sec"] == si and r["line"] == li), None)
    if rec and toks:
        ws = rec["words"]
        for i, w in enumerate(ws):
            nw = _norm(w["w"])
            if nw.startswith(toks[0]) or (len(nw) > 3 and toks[0].startswith(nw)):
                if len(toks) > 1 and i + 1 < len(ws) and not _norm(ws[i + 1]["w"]).startswith(toks[1][:3]):
                    continue
                return w["s"]
    ln = sec(si)["lines"][li - 1]
    txt = re.sub(r"\*+", "", ln["text"]).lower()
    idx = max(0, txt.find(phrase.lower()))
    return ln["start"] + (ln["end"] - ln["start"]) * idx / max(1, len(txt))


def T(ref):
    if isinstance(ref, (int, float)):
        return float(ref)
    ref = str(ref).strip()
    m = re.fullmatch(r"s(\d+)\.(\d+)~([^|]+?)(?:\|([+-][\d.]+))?", ref)
    if m:
        return word_time(int(m.group(1)), int(m.group(2)), m.group(3).strip()) + float(m.group(4) or 0)
    m = re.fullmatch(r"end([+-][\d.]+)?", ref)
    if m:
        return DUR + float(m.group(1) or 0)
    m = re.fullmatch(r"s(\d+)(?:\.(\d+))?(e)?(?:@([\d.]+))?([+-][\d.]+)?", ref)
    if not m:
        return float(ref)
    s = sec(int(m.group(1)))
    if m.group(2):
        ln = s["lines"][int(m.group(2)) - 1]
        a, b = ln["start"], ln["end"]
    else:
        a, b = s["start"], s["end"]
    t = b if m.group(3) else a
    if m.group(4):
        t = a + (b - a) * float(m.group(4))
    if m.group(5):
        t += float(m.group(5))
    return t


def section_at(t):
    """The chapter on screen: it changes while the chapter card is fully up (0.75 s after the last line of the previous one)."""
    cur = SECS[0]["id"]
    for i in range(1, len(SECS)):
        if t >= SECS[i - 1]["end"] + 0.75:
            cur = SECS[i]["id"]
    return cur


# ── pools ───────────────────────────────────────────────────
def load_pools():
    allp = {}
    for p in CFG["collage"]["pools"]:
        f = ROOT / p
        if f.exists():
            for k, v in json.loads(f.read_text()).items():
                if (ROOT / v["local"]).exists():
                    allp[k] = v
    pool = dict(allp)
    for p in CFG["collage"]["exclude"]:
        f = ROOT / p
        if f.exists():
            for line in f.read_text().splitlines():
                pool.pop(line.split("#")[0].strip(), None)
    drop = set(CFG["collage"]["drop_themes"])
    pool = {k: v for k, v in pool.items() if not (set(v.get("themes", [])) & drop) and not RELIGIOUS.search(v.get("title", "") + " " + v.get("query", ""))}
    return allp, pool


ALLPOOL, POOL = load_pools()
BY_THEME = {}
for _k, _v in POOL.items():
    for _th in _v.get("themes", []):
        BY_THEME.setdefault(_th, []).append(_k)


# ── fonts & text tokens (same conventions as drafts 2–3) ────
@lru_cache(maxsize=64)
def font(kind, px):
    F = CFG["fonts"]
    path = {"r": F["body"], "b": F["body"], "i": F["body_italic"], "bi": F["body_italic"], "t": F["title"], "ti": F["title_italic"]}[kind]
    f = ImageFont.truetype(str(ROOT / path), int(px))
    try:
        f.set_variation_by_name("Bold" if kind in ("b", "bi") else ("Medium" if kind == "m" else "Regular"))
    except Exception:
        pass
    return f


def tokens(line):
    s = line.strip()
    out = []
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", s):
        if not part:
            continue
        st = "b" if part.startswith("**") else ("i" if part.startswith("*") else "r")
        for w in part.strip("*").split():
            out.append((w, st))
    glued = []
    for w, st in out:
        if glued and re.fullmatch(r"[.,;:!?…’”)\]]+", w):
            pw, pst = glued[-1]
            glued[-1] = (pw + "\x00" + w, pst + "|" + st)
        else:
            glued.append((w, st))
    return glued


def segs(w, st):
    if "\x00" in w:
        a, b = w.split("\x00")
        s1, s2 = st.split("|")
        return [(a, s1), (b, s2)]
    return [(w, st)]


def text_width(row, px):
    sp = font("r", px).getlength(" ")
    return sum(sum(font(s, px).getlength(x) for x, s in segs(w, st)) for w, st in row) + sp * (len(row) - 1)


def wrap(toks, px, maxw):
    rows, cur = [], []
    for tok in toks:
        if cur and text_width(cur + [tok], px) > maxw:
            rows.append(cur)
            cur = []
        cur.append(tok)
    if cur:
        rows.append(cur)
    return rows


def draw_row(d, x, y, row, px, fill):
    sp = font("r", px).getlength(" ")
    for w, st in row:
        for txt, s in segs(w, st):
            d.text((x, y), txt, font=font(s, px), fill=fill, anchor="lm")
            x += font(s, px).getlength(txt)
        x += sp


class BlendDraw:
    """Lines, shapes and text drawn onto the RGBA frame with real alpha blending.

    PIL's ImageDraw writes RGBA values straight into an RGBA image, and the frame is flattened to RGB at the end, so the
    alpha of a fill would be lost: faint lines came out bright and fades popped. Here each shape is drawn as a coverage
    mask in its own small box, scaled by the fill's alpha and composited, so anti-aliasing and fades are both right."""

    def __init__(self, im):
        self.im = im
        self._probe = ImageDraw.Draw(im)

    def _paint(self, box, fn, rgba, pad=3):
        if rgba is None:
            return
        rgba = tuple(int(c) for c in rgba)
        a = rgba[3] if len(rgba) > 3 else 255
        if a <= 0:
            return
        x0, y0 = max(0, int(math.floor(box[0])) - pad), max(0, int(math.floor(box[1])) - pad)
        x1, y1 = min(self.im.width, int(math.ceil(box[2])) + pad), min(self.im.height, int(math.ceil(box[3])) + pad)
        if x1 <= x0 or y1 <= y0:
            return
        m = Image.new("L", (x1 - x0, y1 - y0), 0)
        fn(ImageDraw.Draw(m), x0, y0)
        if a < 255:
            m = m.point(lambda v: v * a // 255)
        layer = Image.new("RGBA", m.size, rgba[:3] + (0,))
        layer.putalpha(m)
        self.im.alpha_composite(layer, (x0, y0))

    @staticmethod
    def _pts(xy):
        return [tuple(p) for p in xy]

    def line(self, xy, fill=None, width=1):
        pts = self._pts(xy)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self._paint((min(xs) - width, min(ys) - width, max(xs) + width, max(ys) + width),
                    lambda d, x0, y0: d.line([(x - x0, y - y0) for x, y in pts], fill=255, width=width), fill)

    def polygon(self, xy, fill=None, outline=None, width=1):
        pts = self._pts(xy)
        box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        self._paint(box, lambda d, x0, y0: d.polygon([(x - x0, y - y0) for x, y in pts], fill=255), fill)
        if outline is not None:
            self._paint(box, lambda d, x0, y0: d.polygon([(x - x0, y - y0) for x, y in pts], outline=255, width=width), outline)

    def ellipse(self, xy, fill=None, outline=None, width=1):
        bx = tuple(xy)
        self._paint(bx, lambda d, x0, y0: d.ellipse([bx[0] - x0, bx[1] - y0, bx[2] - x0, bx[3] - y0], fill=255), fill)
        if outline is not None:
            self._paint(bx, lambda d, x0, y0: d.ellipse([bx[0] - x0, bx[1] - y0, bx[2] - x0, bx[3] - y0], outline=255, width=width), outline)

    def text(self, xy, text, font=None, fill=None, anchor=None):
        box = self._probe.textbbox(xy, text, font=font, anchor=anchor)
        self._paint(box, lambda d, x0, y0: d.text((xy[0] - x0, xy[1] - y0), text, font=font, fill=255, anchor=anchor), fill)


# ── renderer ────────────────────────────────────────────────
class Renderer:
    def __init__(self, mode):
        o = CFG["output"][mode]
        self.W, self.H, self.fps = o["width"], o["height"], o["fps"]
        self.S = self.W / 1080
        S = self.S
        L = CFG["layout"]
        self.sx0, self.sx1 = L["text_x"][0] * S, L["text_x"][1] * S
        self.sy0, self.sy1 = L["stage"][0] * S, L["stage"][1] * S
        self.scx = (self.sx0 + self.sx1) / 2
        self.C = {k: hexrgb(v) for k, v in CFG["colors"].items()}
        self._img = {}
        self._canvas = None
        self._snap = {}
        self._vig = {}
        self.title_end = T("s1.1") - 0.25
        self.endcard = DUR - CFG["voice"]["tail"] + 0.35
        self.reading_at = self.endcard + 3.4
        self.sfx = []                 # times of picture landings, for foley
        # chapter cards: between the last line of one chapter and the first line of the next
        self.chapters = []
        for i in range(1, len(SECS)):
            a, b = SECS[i - 1]["end"] + 0.25, SECS[i]["start"] - 0.05
            self.chapters.append({"sid": SECS[i]["id"], "in": a, "full": a + 0.5, "out": b - 0.5, "end": b,
                                  "num": ROMAN[SECS[i]["id"]], "title": SECS[i]["title"]})
        self.build_collage()
        self.build_text()
        self.build_tags()
        self.build_stage()
        self.build_cards()

    # ── image sources ───────────────────────────────────────
    def src_image(self, src):
        """→ (RGBA image, is_rectangle)."""
        if src in self._img:
            return self._img[src]
        kind, val = src.split(":", 1)
        rect = True
        if kind == "book":
            im = self.book_plate(*val.split("|"))
            self._img[src] = (im, True)
            return self._img[src]
        if kind == "file":
            im = Image.open(ROOT / val)
        elif kind == "pool":
            im = Image.open(ROOT / ALLPOOL[val]["local"])
        elif kind == "still":
            hits = [p for p in sorted((ROOT / "assets" / "stills").glob(f"{val}.*")) if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
            if not hits:
                MISSING.add(val)
                self._img[src] = (None, True)
                return self._img[src]
            im = Image.open(hits[0])
        elif kind == "hero":
            im = self.hero_source(val)
            rect = False
            if im is None:
                self._img[src] = (None, False)
                return self._img[src]
        else:
            raise ValueError(src)
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGBA") if not rect else im.convert("RGB").convert("RGBA")
        if max(im.size) > 1500:
            im.thumbnail((1500, 1500), Image.LANCZOS)
        self._img[src] = (im, rect)
        return self._img[src]

    def book_plate(self, title, author, year):
        """A plain typographic cover for books shown by name (no cover art is used)."""
        S = 2.0                                          # drawn large, scaled down by picture()
        w, h = int(300 * S), int(450 * S)
        im = Image.new("RGBA", (w, h), (236, 229, 214, 255))
        d = ImageDraw.Draw(im)
        ink, red = (20, 18, 16, 255), self.C["accent"] + (255,)
        m = int(16 * S)
        d.rectangle([m, m, w - m, h - m], outline=ink, width=int(2 * S))
        d.rectangle([0, int(300 * S), w, int(318 * S)], fill=red)
        fa = font("b", 17 * S)
        d.text((w / 2, int(52 * S)), author.upper(), font=fa, fill=ink, anchor="mm")
        ft = font("t", 44 * S)
        rows, cur = [], ""
        for word in title.split():
            if cur and ft.getlength(cur + " " + word) > w - 4 * m:
                rows.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        rows.append(cur)
        y = int(170 * S) - len(rows) * ft.size * 0.55
        for r in rows:
            d.text((w / 2, y), r, font=ft, fill=ink, anchor="mm")
            y += ft.size * 1.08
        d.text((w / 2, int(380 * S)), year, font=font("r", 24 * S), fill=ink, anchor="mm")
        return im

    def hero_source(self, hid):
        """Flat cut-out from assets/stills using the rembg masks in build/masks (as in drafts 2–3)."""
        spec = CUTSPEC.get(hid) or {}
        src = None
        for d in ("stills", "public_domain"):
            hits = [p for p in sorted((ROOT / "assets" / d).glob(f"{hid}.*")) if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
            if hits:
                src = hits[0]
                break
        if src is None:
            MISSING.add(hid)
            return None
        im = ImageOps.exif_transpose(Image.open(src))
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        im = im.convert("RGBA")
        if "crop" in spec:
            x0, y0, x1, y1 = spec["crop"]
            w, h = im.size
            im = im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))
        alpha = None
        mp = ROOT / "build" / "masks" / f"{hid}.png"
        if spec.get("mode") == "alpha" and has_alpha:
            alpha = im.getchannel("A")
        elif mp.exists():
            m = Image.open(mp).convert("L")
            if m.size == im.size:
                alpha = m
        if alpha is None and has_alpha:
            alpha = im.getchannel("A")
        if alpha is not None:
            alpha = alpha.point(lambda v: 255 if v > 110 else 0).filter(ImageFilter.MedianFilter(5))
            bbox = alpha.getbbox()
            im.putalpha(alpha)
            if bbox:
                im = im.crop(bbox)
        return im

    def cut_mask(self, w, h, style, rng):
        m = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(m)
        if style == "rect":
            d.rectangle([0, 0, w - 1, h - 1], fill=255)
        elif style == "poly":
            n = rng.randint(5, 9)
            pts = []
            for i in range(n):
                a = 2 * math.pi * i / n + rng.uniform(-0.25, 0.25)
                cx, cy = math.cos(a), math.sin(a)
                k = 1 / max(abs(cx), abs(cy))
                pts.append(((0.5 + 0.5 * cx * k * rng.uniform(0.82, 1.0)) * (w - 1), (0.5 + 0.5 * cy * k * rng.uniform(0.82, 1.0)) * (h - 1)))
            d.polygon(pts, fill=255)
        else:
            j = max(2, int(0.012 * max(w, h)))
            pts = [(i / 28 * w, rng.uniform(0, j)) for i in range(28)] + [(w - rng.uniform(0, j), i / 28 * h) for i in range(28)]
            pts += [(w - i / 28 * w, h - rng.uniform(0, j)) for i in range(28)] + [(rng.uniform(0, j), h - i / 28 * h) for i in range(28)]
            d.polygon(pts, fill=255)
        return m

    def paste(self, frame, im, x, y, alpha=1.0):
        x, y = int(round(x)), int(round(y))
        if im is None or alpha <= 0.003 or x >= frame.width or y >= frame.height or x + im.width <= 0 or y + im.height <= 0:
            return
        if alpha < 0.997:
            im = im.copy()
            im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
        frame.alpha_composite(im, (max(0, x), max(0, y)), (max(0, -x), max(0, -y), min(im.width, frame.width - x), min(im.height, frame.height - y)))

    # ── labels, chips, cards ────────────────────────────────
    def label_img(self, title, sub=None, maxw=None):
        """Obsidian stamp with a crimson edge: the name in bold capitals, and who / what / when underneath."""
        S = self.S
        key = ("label", title, sub, maxw)
        if key in self._img:
            return self._img[key]
        ft, fs = font("b", 25 * S), font("r", 22 * S)
        pad_x, pad_y = int(16 * S), int(9 * S)
        limit = (maxw or 10 ** 6) - 2 * pad_x

        def wrap_words(text, f):
            out, cur = [], ""
            for w in text.split():
                if cur and f.getlength(cur + " " + w) > limit:
                    out.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            return out + ([cur] if cur else [])
        rows = [(x, ft, self.C["label_ink"]) for x in wrap_words((title or "").upper(), ft)]
        rows += [(x, fs, tuple(int(c * 0.72) for c in self.C["label_ink"])) for x in wrap_words(sub or "", fs)]
        w = int(max(f.getlength(tx) for tx, f, _ in rows) + 2 * pad_x)
        h = int(pad_y * 2 + sum(f.size * 1.2 for _, f, _ in rows))
        im = Image.new("RGBA", (w, h), self.C["label_bg"] + (248,))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, max(2, int(4 * S)), h], fill=self.C["accent"] + (255,))
        y = pad_y
        for tx, f, col in rows:
            d.text((pad_x, y), tx, font=f, fill=col + (255,))
            y += f.size * 1.2
        self._img[key] = im
        return im

    def chip_img(self, text, style="paper", px=34):
        S = self.S
        key = ("chip", text, style, px)
        if key in self._img:
            return self._img[key]
        f = font("b" if style == "accent" else "r", px * S)
        pad = int(20 * S)
        h = int(px * S * 1.55)
        bg = self.C["accent"] if style == "accent" else self.C["strip"]
        ink = self.C["strip"] if style == "accent" else self.C["ink"]
        im = Image.new("RGBA", (int(f.getlength(text) + 2 * pad), h), bg + (255,))
        ImageDraw.Draw(im).text((pad, h * 0.52), text, font=f, fill=ink + (255,), anchor="lm")
        self._img[key] = im
        return im

    def picture(self, src, max_w, max_h, fill=False, rot=0.0):
        """Sharp, unrotated brutalist inset with a crisp 2px hairline border (no blur shadow)."""
        key = ("pic", src, int(max_w), int(max_h), fill)
        if key in self._img:
            return self._img[key]
        im, rect = self.src_image(src)
        if im is None:
            self._img[key] = None
            return None
        S = self.S
        b = max(1, int(2 * S)) if rect else 0
        if fill:
            im = ImageOps.fit(im, (int(max_w - 2 * b), int(max_h - 2 * b)), Image.LANCZOS, centering=(0.5, 0.3))
        else:
            im = ImageOps.contain(im, (int(max_w - 2 * b), int(max_h - 2 * b)), Image.LANCZOS)
        if rect:
            framed = Image.new("RGBA", (im.width + 2 * b, im.height + 2 * b), (245, 245, 245, 190))
            framed.alpha_composite(im, (b, b))
            im = framed
        self._img[key] = (im, 0, im.width, im.height)
        return self._img[key]

    def card(self, item, max_w, max_h, fill=False, rot=0.0):
        """Picture with an optional museum label underneath → (image, image box (x, y, w, h) inside it)."""
        key = ("card", item.get("src"), item.get("label"), item.get("sub"), int(max_w), int(max_h), fill, round(rot, 1))
        if key in self._img:
            return self._img[key]
        pic = self.picture(item["src"], max_w, max_h, fill=fill, rot=rot)
        if pic is None:
            self._img[key] = (None, None)
            return self._img[key]
        im, off, iw, ih = pic
        lab = self.label_img(item.get("label"), item.get("sub"), maxw=max(iw + 30 * self.S, 300 * self.S)) if (item.get("label") or item.get("sub")) else None
        gap = int(8 * self.S)
        w = max(im.width, (lab.width + off) if lab else 0)
        h = im.height + ((lab.height + gap - off * 2) if lab else 0)
        out = Image.new("RGBA", (w, max(h, im.height)), (0, 0, 0, 0))
        px = (w - im.width) // 2
        out.alpha_composite(im, (px, 0))
        if lab:
            lx = px + off
            out.alpha_composite(lab, (min(lx, w - lab.width), off + ih + gap))
        self._img[key] = (out, (px + off, off, iw, ih))
        return self._img[key]

    # ── background collage ──────────────────────────────────
    def build_collage(self):
        c = CFG["collage"]
        rng = random.Random(c["seed"])
        S = self.S
        events = []
        t = 0.2
        while t < self.endcard:
            sid = section_at(t)
            themes = c["section_themes"].get(sid, [])
            cands = [k for th in themes for k in BY_THEME.get(th, [])] or list(POOL)
            pid = rng.choice(cands) if rng.random() < 0.8 else rng.choice(list(POOL))
            ev = {"t": t, "id": pid, "seed": rng.randint(0, 10 ** 9), "w": rng.uniform(*c["size_px"]) * S,
                  "rot": 0.0, "cut": "rect", "x": rng.uniform(0.0, 1.0), "y": rng.uniform(0.0, 1.0),
                  "dur": rng.uniform(*CFG["motion"]["piece_slide_s"])}
            d = {"l": ev["x"], "r": 1 - ev["x"], "t": ev["y"], "b": 1 - ev["y"]}
            ev["edge"] = min(d, key=d.get)
            events.append(ev)
            t += rng.expovariate(1 / c["interval_s"]) + 0.2
        starts = [(0.05, SECS[0]["id"])] + [(ch["full"] + 0.05, ch["sid"]) for ch in self.chapters]
        for st, sid in starts:
            themes = c["section_themes"].get(sid, [])
            cands = [k for th in themes for k in BY_THEME.get(th, [])] or list(POOL)
            for j in range(6):
                ev = {"t": st + 0.06 * j, "id": rng.choice(cands), "seed": rng.randint(0, 10 ** 9), "w": rng.uniform(420, 760) * S,
                      "rot": 0.0, "cut": "rect",
                      "x": (j % 3) / 2 * 0.9 + 0.05, "y": (j / 6) * 0.95, "dur": 0.16}
                d = {"l": ev["x"], "r": 1 - ev["x"], "t": ev["y"], "b": 1 - ev["y"]}
                ev["edge"] = min(d, key=d.get)
                events.append(ev)
        events.sort(key=lambda e: e["t"])
        self.events = events
        self.segs = [(0.0, SECS[0]["id"])] + [(ch["full"], ch["sid"]) for ch in self.chapters]

    def make_piece(self, ev):
        if "img" in ev:
            return ev["img"]
        rng = random.Random(ev["seed"])
        src = Image.open(ROOT / POOL[ev["id"]]["local"]).convert("RGB")
        src.thumbnail((1200, 1200))
        sw, sh = src.size
        area, asp = rng.uniform(0.4, 1.0), rng.uniform(0.6, 1.6)
        cw = min(sw, int(math.sqrt(area * sw * sh * asp)))
        ch = min(sh, int(cw / asp))
        x0, y0 = rng.randint(0, max(0, sw - cw)), rng.randint(0, max(0, sh - ch))
        crop = src.crop((x0, y0, x0 + cw, y0 + ch))
        w = int(ev["w"])
        h = int(ch * w / max(1, cw))
        out = crop.resize((max(2, w), max(2, h)), Image.LANCZOS).convert("RGBA")
        out.putalpha(self.cut_mask(out.width, out.height, ev["cut"], rng))
        if abs(ev["rot"]) > 0.1:
            out = out.rotate(ev["rot"], resample=Image.BICUBIC, expand=True)
        ev["img"] = out
        return out

    def piece_xy(self, ev, t):
        im = ev["img"]
        x = ev["x"] * self.W - im.width / 2
        y = ev["y"] * self.H - im.height / 2
        k = 1 - ease_out((t - ev["t"]) / ev["dur"], 5)
        if ev["edge"] == "l":
            x -= k * (x + im.width + 20)
        elif ev["edge"] == "r":
            x += k * (self.W - x + 20)
        elif ev["edge"] == "t":
            y -= k * (y + im.height + 20)
        else:
            y += k * (self.H - y + 20)
        return x, y

    def segment_at(self, t):
        return max(i for i, (st, _) in enumerate(self.segs) if st <= t)

    def canvas_at(self, t):
        si = self.segment_at(t)
        st, _ = self.segs[si]
        c = self._canvas
        if c is None or c["seg"] != si or t < c["t"]:
            c = {"seg": si, "t": st, "img": Image.new("RGBA", (self.W, self.H), self.C["background"] + (255,)), "i": 0}
            while c["i"] < len(self.events) and self.events[c["i"]]["t"] < st:
                c["i"] += 1
        while c["i"] < len(self.events):
            ev = self.events[c["i"]]
            if ev["t"] + ev["dur"] > t:
                break
            im = self.make_piece(ev)
            x, y = self.piece_xy(ev, ev["t"] + ev["dur"] + 1)
            self.paste(c["img"], im, x, y)
            c["i"] += 1
        c["t"] = t
        self._canvas = c
        return c

    def collage_frame(self, t):
        c = self.canvas_at(t)
        frame = c["img"].copy()
        for ev in self.events[c["i"]:]:
            if ev["t"] > t:
                break
            if ev["t"] < self.segs[c["seg"]][0]:
                continue
            im = self.make_piece(ev)
            x, y = self.piece_xy(ev, t)
            self.paste(frame, im, x, y)
        return frame

    def shards(self, seg):
        if seg in self._snap:
            return self._snap[seg]
        st, _ = self.segs[seg]
        saved = self._canvas
        self._canvas = None
        snap = self.collage_frame(st - 1e-3)
        self._canvas = saved
        rng = random.Random(seg * 7 + 3)
        gw, gh = 27, 48
        seeds = [(rng.uniform(0, gw), rng.uniform(0, gh)) for _ in range(12)]
        yy, xx = np.mgrid[0:gh, 0:gw]
        lab = np.argmin(np.stack([(xx - sx) ** 2 + (yy - sy) ** 2 for sx, sy in seeds]), axis=0)
        out = []
        for i in range(len(seeds)):
            m = Image.fromarray(((lab == i) * 255).astype(np.uint8)).resize((self.W, self.H), Image.NEAREST)
            bbox = m.getbbox()
            if not bbox:
                continue
            piece = snap.crop(bbox)
            piece.putalpha(m.crop(bbox))
            cx, cy = (bbox[0] + bbox[2]) / 2 / self.W, (bbox[1] + bbox[3]) / 2 / self.H
            d = {(-1, 0): cx, (1, 0): 1 - cx, (0, -1): cy, (0, 1): 1 - cy}
            out.append((piece, min(d, key=d.get), rng.uniform(0, 0.2), (bbox[0], bbox[1])))
        self._snap[seg] = out
        return out

    def vignette(self, s):
        if s not in self._vig:
            yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
            r = np.sqrt(((xx - self.W / 2) / (self.W / 2)) ** 2 + ((yy - self.H * 0.45) / (self.H / 2)) ** 2)
            self._vig[s] = (1 - s * np.clip(r - 0.35, 0, 1) ** 1.4)[..., None]
        return self._vig[s]

    def background(self, t):
        """Crushed-black monochrome collage, drifting slowly within each chapter, with fine grain and a stage scrim."""
        img = self.collage_frame(t)
        si = self.segment_at(t)
        st = self.segs[si][0]
        en = self.segs[si + 1][0] if si + 1 < len(self.segs) else DUR
        z = 1.0 + 0.045 * ease(clamp((t - st) / max(1.0, en - st)))      # a few per cent of zoom per chapter
        if z > 1.001:
            cw, chh = self.W / z, self.H / z
            x0, y0 = (self.W - cw) / 2, (self.H - chh) * 0.45
            img = img.resize((self.W, self.H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + chh))
        a = np.asarray(img.convert("RGB"), np.float32)
        lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
        lum = np.clip((lum - 115.0) * 1.45 + 100.0, 0.0, 255.0)
        sid = section_at(t)
        tint = np.array([1.02 + 0.012 * sid, 0.99, 1.04 - 0.012 * sid], np.float32)
        a = lum[..., None] * tint
        dim = CFG["collage"]["dim"] * (0.95 + 0.02 * sid)
        a = (a * dim) * self.vignette(0.72)
        if not hasattr(self, "_grain"):                  # four grain frames, each held for two video frames
            g = np.random.default_rng(7)
            self._grain = [g.normal(0.0, 3.0, (self.H, self.W, 1)).astype(np.float32) for _ in range(4)]
        a += self._grain[(int(t * self.fps) // 2) % 4]
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")
        if not hasattr(self, "_scrim"):
            scrim = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
            d = ImageDraw.Draw(scrim)
            d.rectangle([0, int(self.sy0 - 20 * self.S), self.W, int(self.sy1 + 20 * self.S)], fill=(6, 6, 6, 120))
            self._scrim = scrim.filter(ImageFilter.GaussianBlur(24 * self.S))
        img.alpha_composite(self._scrim)
        return img

    # ── narration strips ────────────────────────────────────
    def build_text(self):
        tc, L = CFG["text"], CFG["layout"]
        S = self.S
        px = tc["size_px"] * S
        self.px = px
        pad = tc["pad_x_px"] * S
        strip_h = int(tc["strip_h_em"] * px)
        gap = tc["gap_px"] * S
        self.lines = []
        for si, s in enumerate(SECS):
            y = 0.0
            for pi, ln in enumerate(s["lines"]):
                rows = wrap(tokens(ln["text"]), px, (self.sx1 - self.sx0) - 2 * pad)
                total = sum(len(" ".join(w for w, _ in r)) for r in rows)
                acc = 0
                if pi:
                    y += tc["para_gap_px"] * S
                for r in rows:
                    t0 = ln["start"] + (ln["end"] - ln["start"]) * acc / max(1, total) - 0.05
                    acc += len(" ".join(w for w, _ in r)) + 1
                    self.lines.append({"sec": si, "y_rel": y, "x": self.sx0, "t0": t0, "img": self.render_strip(r, strip_h)})
                    y += strip_h + gap
        top, bottom = L["text_y"][0] * S, L["text_y"][1] * S
        self.col_top = top
        self.scrolls = {si: [] for si in range(len(SECS))}
        for si in range(len(SECS)):
            off = 0.0
            mine = [l for l in self.lines if l["sec"] == si]
            for j, Lr in enumerate(mine):
                need = top + Lr["y_rel"] + Lr["img"].height - bottom
                if j >= L["max_strips"]:
                    need = max(need, mine[j - L["max_strips"] + 1]["y_rel"])
                if need > off:
                    self.scrolls[si].append((Lr["t0"] - 0.05, need - off))
                    off = need

    def render_strip(self, row, strip_h):
        pad = int(CFG["text"]["pad_x_px"] * self.S)
        tw = text_width(row, self.px)
        im = Image.new("RGBA", (int(tw + 2 * pad), strip_h), self.C["strip"] + (255,))
        draw_row(ImageDraw.Draw(im), pad, strip_h * 0.52, row, self.px, self.C["ink"] + (255,))
        return im

    def text_offset(self, si, t):
        off = sum(d * ease((t - ts) / CFG["motion"]["scroll_s"]) for ts, d in self.scrolls[si] if t > ts)
        return off

    def draw_text(self, frame, t):
        fade = CFG["layout"]["header_fade_px"] * self.S
        for Lr in self.lines:
            if t < Lr["t0"] or t >= self.endcard:
                continue
            if Lr["sec"] < len(self.chapters) and t >= self.chapters[Lr["sec"]]["full"]:
                continue                                 # hidden once the next chapter card is fully up
            y = self.col_top + Lr["y_rel"] - self.text_offset(Lr["sec"], t)
            a = clamp((y - (self.col_top - fade)) / fade)
            if a <= 0 or y > self.H:
                continue
            r = ease_out((t - Lr["t0"]) / 0.16, 5)
            im = Lr["img"]
            if r < 1:
                im = im.crop((0, 0, max(1, int(im.width * r)), im.height))
            self.paste(frame, im, Lr["x"], y, a)

    # ── header tags ─────────────────────────────────────────
    def tag_img(self, text, bold=False, px_override=None):
        px = (px_override or 30) * self.S
        f = font("b" if bold else "r", px)
        h = int(60 * self.S)
        pad = int(28 * self.S)
        im = Image.new("RGBA", (int(f.getlength(text) + 2 * pad), h), self.C["strip"] + (255,))
        ImageDraw.Draw(im).text((pad, h * 0.53), text, font=f, fill=self.C["ink"] + (255,), anchor="lm")
        return im

    def build_tags(self):
        name = (CFG.get("series_name") or "").strip()
        self.tag_series = self.tag_img(name, bold=True) if name else None
        max_total = self.sx1 - 60 * self.S
        base_x = (self.tag_series.width + 16 * self.S) if self.tag_series else 0
        avail = max(120 * self.S, max_total - base_x)
        self.tag_secs = {}
        for s in SECS:
            px = 30
            label = f"{ROMAN[s['id']]} · {s['tag']}"
            im = self.tag_img(label, px_override=px)
            while im.width > avail and px > 18:
                px -= 2
                im = self.tag_img(label, px_override=px)
            self.tag_secs[s["id"]] = im

    def draw_tags(self, frame, t):
        if t < self.title_end or t >= self.endcard:
            return
        y = 230 * self.S
        k0 = ease((t - self.title_end) / 0.5)
        x_sec = 60 * self.S
        if self.tag_series is not None:
            self.paste(frame, self.tag_series, 60 * self.S, y, k0)
            x_sec += self.tag_series.width + 16 * self.S
        sid = section_at(t)
        im = self.tag_secs[sid]
        ch = next((c for c in self.chapters if c["sid"] == sid), None)
        st = ch["out"] if ch else self.title_end
        k = ease_out((t - st) / 0.35, 4)
        # fade + slight slide instead of horizontal crop so long tags never appear clipped
        self.paste(frame, im, x_sec + (1 - k) * 18 * self.S, y, k0 * k)

    # ── title & end card ────────────────────────────────────
    def title_text(self, px, color):
        lines = ["The Hero With", "Infinite *Faces*"]
        rows = []
        for line in lines:
            parts = [p for p in re.split(r"(\*[^*]+\*)", line) if p]
            w = sum(font("ti" if p.startswith("*") else "t", px).getlength(p.strip("*")) for p in parts)
            rows.append((parts, w))
        W = int(max(w for _, w in rows) + 20)
        im = Image.new("RGBA", (W, int(px * 2.2)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        y = 0
        for parts, w in rows:
            x = (W - w) / 2
            for p in parts:
                f = font("ti" if p.startswith("*") else "t", px)
                d.text((x, y), p.strip("*"), font=f, fill=color + (255,))
                x += f.getlength(p.strip("*"))
            y += px * 1.02
        return im

    def build_cards(self):
        S = self.S
        self.title_img = self.title_text(128 * S, self.C["label_ink"])
        bg = Image.open(ROOT / "assets/public_domain/flood_tablet.jpg").convert("RGB")
        bg = ImageOps.fit(bg, (self.W, self.H), Image.LANCZOS)
        bg = ImageEnhance.Brightness(ImageOps.grayscale(bg).convert("RGB")).enhance(0.22)
        self.title_bg = bg.convert("RGBA")
        self.title_faces = [{"src": "file:assets/public_domain/gilgamesh.jpg"}, {"src": "file:assets/v4/achilles.jpg"},
                            {"src": "file:assets/v6/knight_manesse.jpg"}, {"src": "hero:link_botw"}, {"src": "still:nausicaa"}]
        card = Image.new("RGBA", (self.W, self.H), (9, 9, 9, 255))
        ti = self.title_text(112 * S, self.C["label_ink"])
        cx = self.scx
        card.alpha_composite(ti, (int(cx - ti.width / 2), int(700 * S)))
        d = ImageDraw.Draw(card)
        d.line([(cx - 70 * S, 700 * S + ti.height + 40 * S), (cx + 70 * S, 700 * S + ti.height + 40 * S)], fill=self.C["accent"] + (255,), width=max(1, int(3 * S)))
        name = (CFG.get("series_name") or "").strip()
        if name:
            f = font("r", 40 * S)
            d.text((cx, 700 * S + ti.height + 90 * S), name, font=f, fill=self.C["accent"] + (255,), anchor="mm")
        self.end_card = card
        # further reading: the books behind the ideas
        rd = Image.new("RGBA", (self.W, self.H), (9, 9, 9, 255))
        d = ImageDraw.Draw(rd)
        d.text((cx, 360 * S), "FURTHER READING", font=font("b", 30 * S), fill=self.C["accent"] + (255,), anchor="mm")
        books = [("The Hero with a Thousand Faces", "Joseph Campbell, 1949"), ("The Dynamics of Folklore", "Barre Toelken, 1979"),
                 ("Conjectures and Refutations", "Karl Popper, 1963"), ("Objective Knowledge", "Karl Popper, 1972"),
                 ("The Beginning of Infinity", "David Deutsch, 2011"), ("The Iliad  ·  The Epic of Gilgamesh", "Homer  ·  Mesopotamia"),
                 ("Nausicaä of the Valley of the Wind", "Hayao Miyazaki, 1984")]
        y = 440 * S
        for title, by in books:
            d.text((cx, y), title, font=font("ti", 46 * S), fill=self.C["label_ink"] + (255,), anchor="mm")
            d.text((cx, y + 44 * S), by, font=font("r", 25 * S), fill=tuple(int(c * 0.7) for c in self.C["label_ink"]) + (255,), anchor="mm")
            y += 122 * S
        self.reading_card = rd
        # chapter cards (text layer; the black ground is drawn separately so the text can drift)
        self.chapter_imgs = {}
        for chp in self.chapters:
            lay = Image.new("RGBA", (self.W, int(560 * S)), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            d.text((cx, 70 * S), chp["num"], font=font("t", 76 * S), fill=self.C["accent"] + (255,), anchor="mm")
            d.line([(cx - 60 * S, 140 * S), (cx + 60 * S, 140 * S)], fill=self.C["accent"] + (255,), width=max(1, int(3 * S)))
            ft = font("t", 104 * S)
            rows, cur = [], ""
            for w in chp["title"].split():
                if cur and ft.getlength(cur + " " + w) > 820 * S:
                    rows.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            rows.append(cur)
            yy = 240 * S
            for r in rows:
                d.text((cx, yy), r, font=ft, fill=self.C["label_ink"] + (255,), anchor="mm")
                yy += ft.size * 1.05
            self.chapter_imgs[chp["sid"]] = lay

    def draw_title(self, frame, t, alpha):
        S = self.S
        self.paste(frame, self.title_bg, 0, 0, alpha)
        k = ease_out(t / 0.9, 3)
        self.paste(frame, self.title_img, self.scx - self.title_img.width / 2, 470 * S + (1 - k) * 30 * S, alpha * k)
        # five faces, one after another: the same figure in different people
        n = len(self.title_faces)
        cw = (self.sx1 - self.sx0 - 16 * S * (n - 1)) / n
        for i, it in enumerate(self.title_faces):
            pic = self.picture(it["src"], cw, 300 * S, fill=True)
            if pic is None:
                continue
            im = pic[0]
            u = ease_out((t - 0.25 - 0.22 * i) / 0.4, 4)
            x = self.sx0 + i * (cw + 16 * S) - pic[1]
            self.paste(frame, im, x, 1000 * S + (1 - u) * 50 * S, alpha * u)

    # ── stage ───────────────────────────────────────────────
    def build_stage(self):
        self.items = []
        for sc in SCENES:
            it = dict(sc)
            it["t0"], it["t1"] = T(sc["at"]), T(sc["until"])
            for x in it.get("items", []):
                x["t"] = T(x["at"]) if "at" in x else it["t0"]
                self.sfx.append(x["t"] + 0.3)
            m = re.match(r"s(\d+)\.", str(sc["at"]))
            it["sec"] = int(m.group(1)) if m else None
            self.items.append(it)
        # No empty stage inside a chapter: the scene that ends last holds until the next scene's first picture (or text)
        # actually appears, and the two cross over. The last scene of a chapter holds until its chapter card is opaque.
        self.gaps = []
        order = sorted(self.items, key=lambda x: x["t0"])
        for k in range(1, len(order)):
            nxt = order[k]
            last = max(order[:k], key=lambda x: x["t1"])
            fv = self.first_visible(nxt)
            gap = fv - last["t1"]
            if gap > -0.3 and last["sec"] is not None and last["sec"] == nxt["sec"] and gap < 9.0:
                self.gaps.append((round(last["t1"], 2), round(gap, 2), last["kind"], nxt["kind"]))
                last["t1"] = fv + 0.3
        for sec_no in range(1, len(SECS)):
            in_sec = [x for x in self.items if x["sec"] == sec_no]
            if in_sec:
                last = max(in_sec, key=lambda x: x["t1"])
                last["t1"] = max(last["t1"], SECS[sec_no - 1]["end"] + 0.25 + 0.55)

    @staticmethod
    def first_visible(it):
        """When a scene first shows something: its first picture or stamp, else its start."""
        ts = [x["t"] for x in it.get("items", []) if "t" in x]
        if it["kind"] in ("cards", "list") and ts:
            return min(ts) - (0.35 if it["kind"] == "list" else 0.0)
        if it["kind"] == "cards" and it.get("correction"):
            return it["t0"] + 0.3
        return it["t0"]

    def life(self, t, t0, t1, din=0.32, dout=0.24):
        """Unhurried entry (rise and fade in) and exit."""
        ui = ease_out((t - t0) / din, 3)
        uo = ease((t - (t1 - dout)) / dout)
        return clamp((t - t0) / max(0.05, din * 0.7)) * (1 - uo), ui, uo

    def draw_stage(self, frame, t):
        for it in self.items:
            if it["t0"] - 0.05 <= t < it["t1"]:
                getattr(self, "st_" + it["kind"])(frame, t, it)

    def layout_row(self, it, reserve=0.0):
        """Cards in one row (or `rows: 2`), centred in the stage → [(item, image, box, x, y)]."""
        S = self.S
        items = it["items"]
        if not items:
            return []
        nrows = it.get("rows", 1)
        per = -(-len(items) // nrows)
        gap = 22 * S
        aw = self.sx1 - self.sx0
        mw = (aw - gap * (per - 1)) / per
        mh = it.get("max_h", 380) * S
        if it.get("equal"):
            mw = min(mw, mh * 0.82)
        avail = (self.sy1 - self.sy0) - reserve
        top = any(x.get("tags") for x in items)        # trait chips go underneath, so start at the top of the stage
        groups = [items[r * per:(r + 1) * per] for r in range(nrows)]
        built = [[(x, *self.card(x, mw, mh, fill=bool(it.get("equal")))) for x in g] for g in groups]
        row_h = [max((c[1].height for c in g if c[1] is not None), default=0) for g in built]
        total_h = sum(row_h) + 18 * S * (nrows - 1)
        y = self.sy0 + (0 if top else max(0, (avail - total_h) / 2))
        out = []
        for g, rh in zip(built, row_h):
            tot = sum(c[1].width for c in g if c[1] is not None) + gap * (len(g) - 1)
            x = self.scx - tot / 2
            for x_it, im, box in g:
                if im is None:
                    continue
                yy = y if (top or nrows > 1) else y + (rh - im.height) / 2
                out.append((x_it, im, box, x, yy))
                x += im.width + gap
            y += rh + 18 * S
        return out

    def st_cards(self, frame, t, it):
        S = self.S
        if it.get("layout") == "fan":
            return self.st_fan(frame, t, it)
        if it.get("layout") == "grid2x2":
            return self.st_grid2x2(frame, t, it)
        chips = it.get("chips") or []
        many = len(it["items"]) > 1
        reserve = 0
        if it.get("caption") or it.get("bracket"):
            reserve = 90 * S
        if chips and many:
            reserve = max(reserve, 80 * S * (1 + (len(chips) > 2)))
        if it.get("correction"):
            reserve = 150 * S if it["items"] else 0
        placed = self.layout_row(it, reserve)
        if chips and len(placed) == 1:                   # one picture: chips in a column beside it
            x_it, im, box, x, y = placed[0]
            placed = [(x_it, im, box, self.sx0 + 10 * S, y)]
        boxes = []
        bottom = max((pl[4] + pl[1].height for pl in placed), default=self.sy0)   # lowest point of pictures + labels + chips
        for x_it, im, box, x, y in placed:
            if x_it.get("tag"):
                bottom = max(bottom, y + im.height + 12 * S + self.chip_img(x_it["tag"], "accent", px=30).height)
            if x_it.get("tags"):
                bottom = max(bottom, y + im.height + 10 * S + sum(self.chip_img(tx, st_, px=29).height + 9 * S for tx, st_, _ in x_it["tags"]))
        for i, (x_it, im, box, x, y) in enumerate(placed):
            a, ui, uo = self.life(t, x_it["t"], it["t1"])
            if a <= 0:
                continue
            self.paste(frame, im, x, y + (1 - ui) * 26 * S - uo * 14 * S, a)
            boxes.append((x + box[0], y + box[1], box[2], box[3]))
            if x_it.get("tag"):                          # one quality: a crimson chip under the picture
                ka, kui, _ = self.life(t, x_it["t"] + 0.2, it["t1"], din=0.3)
                ch = self.chip_img(x_it["tag"], "accent", px=30)
                cx = clamp(x + box[0] + box[2] / 2 - ch.width / 2, self.sx0 - 20 * S, self.sx1 - ch.width)
                self.paste(frame, ch, cx, y + im.height + 12 * S + (1 - kui) * 12 * S, ka)
            ty = y + im.height + 10 * S                  # several traits: chips stacked under the label
            for txt, style, ref in x_it.get("tags", []):
                tt = T(ref) if ref else x_it["t"] + 0.25
                ka, kui, _ = self.life(t, tt, it["t1"], din=0.3)
                ch = self.chip_img(txt, style, px=29)
                if ka > 0:
                    cx = clamp(x + box[0] + box[2] / 2 - ch.width / 2, self.sx0 - 20 * S, self.sx1 - ch.width)
                    self.paste(frame, ch, cx, ty + (1 - kui) * 14 * S, ka)
                ty += ch.height + 9 * S
        if chips:
            if len(placed) == 1:                         # column to the right of the single picture
                x0 = placed[0][3] + placed[0][1].width + 30 * S
                yy = placed[0][4] + 10 * S
                for c in chips:
                    ka, kui, _ = self.life(t, T(c["at"]), it["t1"], din=0.3)
                    ch = self.chip_img(c["text"], c.get("style", "paper"), px=31)
                    self.paste(frame, ch, min(x0, self.sx1 - ch.width) + (1 - kui) * 30 * S, yy, ka)
                    yy += ch.height + 16 * S
            else:                                        # flowing rows under the pictures (or centred if none)
                ybot = bottom if placed else self.sy0 + 120 * S
                rows, cur, cw = [], [], 0
                for c in chips:
                    ch = self.chip_img(c["text"], c.get("style", "paper"), px=30)
                    if cur and cw + ch.width + 14 * S > (self.sx1 - self.sx0):
                        rows.append((cur, cw))
                        cur, cw = [], 0
                    cur.append((c, ch))
                    cw += ch.width + 14 * S
                rows.append((cur, cw))
                yy = ybot + 22 * S
                for row, rw in rows:
                    xx = self.scx - (rw - 14 * S) / 2
                    for c, ch in row:
                        ka, kui, _ = self.life(t, T(c["at"]), it["t1"], din=0.3)
                        self.paste(frame, ch, xx, yy + (1 - kui) * 12 * S, ka)
                        xx += ch.width + 14 * S
                    yy += 62 * S
        if it.get("caption"):
            c = it["caption"]
            ka, kui, _ = self.life(t, T(c["at"]), it["t1"], din=0.35)
            ch = self.chip_img(c["text"], "accent")
            self.paste(frame, ch, self.scx - ch.width / 2, self.sy1 - ch.height + (1 - kui) * 14 * S, ka)
        if it.get("bracket") and boxes:
            b = it["bracket"]
            ka, kui, _ = self.life(t, T(b["at"]), it["t1"], din=0.5)
            if ka > 0:
                xa = min(bx for bx, _, _, _ in boxes)
                xb = max(bx + bw for bx, _, bw, _ in boxes)
                yb = max(by + bh for _, by, _, bh in boxes) + 70 * S
                d = BlendDraw(frame)
                col = self.C["accent"] + (int(255 * ka),)
                xm = xa + (xb - xa) * kui
                d.line([(xa, yb), (xm, yb)], fill=col, width=int(5 * S))
                d.line([(xa, yb - 18 * S), (xa, yb)], fill=col, width=int(5 * S))
                if kui > 0.98:
                    d.line([(xb, yb - 18 * S), (xb, yb)], fill=col, width=int(5 * S))
                ch = self.chip_img(b["text"], "accent", px=30)
                self.paste(frame, ch, self.scx - ch.width / 2, yb + 10 * S, ka * kui)
        if it.get("stamp") and boxes:                    # a large word over the pictures (e.g. REACH)
            st = it["stamp"]
            ka, kui, _ = self.life(t, T(st["at"]), it["t1"], din=0.4)
            if ka > 0:
                im = self.big_stamp(st["text"])
                ya = min(by for _, by, _, _ in boxes)
                self.paste(frame, im, self.scx - im.width / 2, ya - im.height * 0.25 + (1 - kui) * 18 * S, ka)
        if it.get("correction"):
            c = it["correction"]
            yw = max(self.sy1 - 140 * S, bottom + 16 * S) if it["items"] else self.sy0 + (self.sy1 - self.sy0) / 2 - 80 * S
            px_w = 32 if it["items"] else 40
            ka, kui, _ = self.life(t, it["t0"] + 0.3, it["t1"], din=0.35)
            wrong = self.chip_img(c["wrong"], "paper", px=px_w)
            xw = self.scx - wrong.width / 2
            self.paste(frame, wrong, xw, yw + (1 - kui) * 12 * S, ka)
            ks = ease_out((t - T(c["strike_at"])) / 0.45)
            if ks > 0 and ka > 0:
                d = BlendDraw(frame)
                ym = yw + wrong.height * 0.52
                d.line([(xw + 10 * S, ym), (xw + 10 * S + (wrong.width - 20 * S) * ks, ym)], fill=self.C["accent"] + (int(255 * ka),), width=int(6 * S))
            kr, krui, _ = self.life(t, T(c["right_at"]), it["t1"], din=0.35)
            right = self.chip_img(c["right"], "accent", px=px_w - 2)
            self.paste(frame, right, self.scx - right.width / 2, yw + wrong.height + 16 * S + (1 - krui) * 12 * S, kr)

    def big_stamp(self, text):
        key = ("bigstamp", text)
        if key not in self._img:
            S = self.S
            f = font("t", 150 * S)
            pad = int(30 * S)
            w = int(f.getlength(text) + 2 * pad)
            h = int(f.size * 1.25)
            im = Image.new("RGBA", (w, h), self.C["accent"] + (235,))
            ImageDraw.Draw(im).text((w / 2, h * 0.54), text, font=f, fill=self.C["strip"] + (255,), anchor="mm")
            self._img[key] = im
        return self._img[key]

    def st_fan(self, frame, t, it):
        S = self.S
        n = len(it["items"])
        for i, x_it in enumerate(it["items"]):
            rot = (i - (n - 1) / 2) * 7
            pic = self.picture(x_it["src"], 560 * S, 400 * S, rot=rot)
            if pic is None:
                continue
            im = pic[0]
            a, ui, uo = self.life(t, x_it["t"], it["t1"])
            x = self.scx - im.width / 2 + (i - (n - 1) / 2) * 150 * S
            y = self.sy0 + (self.sy1 - self.sy0 - im.height) / 2 + (1 - ui) * 120 * S
            self.paste(frame, im, x, y, a)

    def st_grid2x2(self, frame, t, it):
        S = self.S
        items = it["items"][:4]
        aw = self.sx1 - self.sx0
        ah = self.sy1 - self.sy0
        gap_x, gap_y = 28 * S, 24 * S
        cell_w = (aw - gap_x) / 2
        cell_h = (ah - gap_y) / 2
        mh = min(it.get("max_h", 230) * S, cell_h - 68 * S)
        for i, x_it in enumerate(items):
            col, row = i % 2, i // 2
            im, box = self.card(x_it, cell_w, mh)
            if im is None:
                continue
            a, ui, uo = self.life(t, x_it["t"], it["t1"])
            if a <= 0:
                continue
            cx = self.sx0 + col * (cell_w + gap_x) + cell_w / 2
            cy = self.sy0 + row * (cell_h + gap_y)
            x = cx - im.width / 2
            y = cy + (1 - ui) * 28 * S - uo * 20 * S
            self.paste(frame, im, x, y, a)
            if x_it.get("tag"):
                ka, kui, _ = self.life(t, x_it["t"] + 0.15, it["t1"], din=0.25)
                ch = self.chip_img(x_it["tag"], "accent", px=28)
                tx = clamp(cx - ch.width / 2, self.sx0, self.sx1 - ch.width)
                self.paste(frame, ch, tx, y + box[1] + box[3] + 10 * S + (1 - kui) * 10 * S, ka)

    def st_conveyor(self, frame, t, it):
        """A museum shelf sliding past: each card stops in the centre when its word is spoken."""
        S = self.S
        gap = 80 * S
        ph = 400 * S                                     # picture height band above the shelf
        cards = []
        for x_it in it["items"]:
            im, box = self.card(x_it, 430 * S, ph)
            if im is not None:
                cards.append((x_it, im, box))
        xs, x = [], 0.0
        for _, im, _ in cards:
            xs.append(x + im.width / 2)
            x += im.width + gap
        focus = [T(c[0]["focus"]) for c in cards]
        off = xs[0]
        for i in range(len(cards) - 1):
            if t >= focus[i]:
                k = ease((t - (focus[i + 1] - 0.7)) / 0.7)
                off = xs[i] + (xs[i + 1] - xs[i]) * k
        off -= (1 - ease_out((t - it["t0"]) / 1.0, 3)) * self.W * 0.9
        a_all, _, _ = self.life(t, it["t0"], it["t1"], din=0.25)
        ytop = self.sy0 + 30 * S
        shelf_y = ytop + ph + 4 * S
        d = BlendDraw(frame)
        d.line([(0, shelf_y), (self.W, shelf_y)], fill=self.C["label_ink"] + (int(80 * a_all),), width=max(1, int(2 * S)))
        for (x_it, im, box), cx, ft in zip(cards, xs, focus):
            x = self.scx + (cx - off) - im.width / 2
            if x > self.W or x + im.width < 0:
                continue
            dist = abs(cx - off) / (420 * S)
            a = a_all * (1.0 if dist < 0.5 else max(0.3, 1 - 0.5 * dist))
            if x + im.width > self.sx1 + 10 * S or x < self.sx0 - 30 * S:   # dim where TikTok's buttons sit
                a *= 0.3
            y = shelf_y - box[1] - box[3]                # the picture stands on the shelf
            self.paste(frame, im, x, y, a)

    def st_route(self, frame, t, it):
        S = self.S
        bw, bh = self.sx1 - self.sx0, self.sy1 - self.sy0 - 10 * S
        key = ("routemap", int(bw), int(bh))
        if key not in self._img:
            m, _ = self.src_image(it["map"])
            m = ImageOps.fit(m.convert("RGB"), (int(bw), int(bh)), Image.LANCZOS)
            m = ImageEnhance.Color(m).enhance(0.35)
            m = ImageEnhance.Brightness(m).enhance(0.92)
            self._img[key] = m.convert("RGBA")
        m = self._img[key]
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        x0, y0 = self.sx0, self.sy0
        self.paste(frame, m, x0, y0 + (1 - ui) * 40 * S, a)
        ch = self.chip_img(it["title"], "paper", px=28)
        self.paste(frame, ch, x0 + 16 * S, y0 + 16 * S, a)
        # the route: out from home, through the test, and back to a new place near home (an open line, not a circle)
        P = [(0.12, 0.8), (0.28, 0.6), (0.5, 0.52), (0.8, 0.34), (0.74, 0.6), (0.5, 0.7), (0.3, 0.52), (0.2, 0.42)]
        pts = []
        for i in range(len(P) - 1):
            p0, p1 = P[max(0, i - 1)], P[i]
            p2, p3 = P[i + 1], P[min(len(P) - 1, i + 2)]
            for k in range(14):
                u = k / 14
                u2, u3 = u * u, u * u * u
                pts.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * u + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * u2
                                        + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * u3) for j in (0, 1)))
        pts.append(P[-1])
        stops = it["stops"]
        tA, tB = T(stops[0]["at"]) - 0.3, T(stops[-1]["at"])
        prog = clamp((t - tA) / max(0.1, tB - tA))
        n = int(len(pts) * prog)
        d = BlendDraw(frame)
        col = self.C["accent"] + (int(255 * a),)
        yo = y0 + (1 - ui) * 40 * S
        for i in range(0, max(0, n - 1), 2):          # dashed
            (ax, ay), (bx, by) = pts[i], pts[i + 1]
            d.line([(x0 + ax * bw, yo + ay * bh), (x0 + bx * bw, yo + by * bh)], fill=col, width=int(7 * S))
        stop_pos = [P[0], P[3], P[-1]]
        for (sx, sy), s in zip(stop_pos, stops):
            ka, kui, _ = self.life(t, T(s["at"]), it["t1"], din=0.3)
            if ka <= 0:
                continue
            r = 13 * S * (0.6 + 0.4 * kui)
            X, Y = x0 + sx * bw, yo + sy * bh
            d.ellipse([X - r, Y - r, X + r, Y + r], fill=self.C["accent"] + (int(255 * ka * a),), outline=self.C["strip"] + (int(255 * ka * a),), width=int(3 * S))
            lab = self.chip_img(s["text"], "paper", px=28)
            lx = clamp(X - lab.width / 2, x0 + 6 * S, x0 + bw - lab.width - 6 * S)
            ly = Y - lab.height - 22 * S if sy > 0.5 else Y + 22 * S
            self.paste(frame, lab, lx, ly, ka * a)

    def st_branches(self, frame, t, it):
        S = self.S
        bw, bh = self.sx1 - self.sx0, self.sy1 - self.sy0 - 10 * S
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        panel = Image.new("RGBA", (int(bw), int(bh)), self.C["strip"] + (255,))
        d = ImageDraw.Draw(panel)
        ink = self.C["ink"] + (255,)
        root = (0.5, 0.86)
        split = (0.5, 0.74)
        tips = [(0.17, 0.4), (0.5, 0.36), (0.83, 0.4)]
        kinks = [(0.3, 0.6), (0.46, 0.55), (0.7, 0.61)]
        prog = clamp((t - it["t0"] - 0.3) / 2.6)
        def seg(p, q, k):
            d.line([(p[0] * bw, p[1] * bh), ((p[0] + (q[0] - p[0]) * k) * bw, (p[1] + (q[1] - p[1]) * k) * bh)], fill=ink, width=int(6 * S))
        seg(root, split, clamp(prog / 0.25))
        for tip, kink in zip(tips, kinks):
            k = clamp((prog - 0.25) / 0.75)
            seg(split, kink, clamp(k / 0.5))
            seg(kink, tip, clamp((k - 0.5) / 0.5))
        f = font("i", 28 * S)
        d.text((root[0] * bw, root[1] * bh + 12 * S), it["root"], font=f, fill=ink, anchor="mt")
        ft = font("r", 32 * S)
        for tip, name in zip(tips, it["tips"]):
            if prog > 0.95:
                d.text((tip[0] * bw, tip[1] * bh - 14 * S), name, font=ft, fill=ink, anchor="md")
        self.paste(frame, panel, self.sx0, self.sy0 + (1 - ui) * 40 * S, a)
        ts = T(it["solution_at"])
        for i, tip in enumerate(tips):
            ka, kui, _ = self.life(t, ts + 0.18 * i, it["t1"], din=0.3)
            ch = self.chip_img(it["solution"], "accent", px=32)
            self.paste(frame, ch, self.sx0 + tip[0] * bw - ch.width / 2, self.sy0 + tip[1] * bh - ch.height - 62 * S + (1 - kui) * 14 * S, ka * a)

    FACES = ["file:assets/public_domain/gilgamesh.jpg", "pool:aic_862", "hero:link_botw", "file:assets/v4/achilles.jpg", "pool:wellcome_shcnbaq7",
             "still:nausicaa", "pool:cma_170811", "hero:aragorn", "file:assets/public_domain/heracles.jpg", "pool:aic_29230", "hero:frodo",
             "file:assets/v6/knight_manesse.jpg", "pool:aic_11", "hero:master_chief", "pool:wellcome_jbmrvh53", "hero:sam", "pool:cma_153683",
             "still:nausicaa_study", "pool:wellcome_mvexkxsk", "hero:link", "pool:cma_98348", "hero:goku",
             "pool:wellcome_rp6na57s", "still:link_oot", "pool:cma_140084", "file:assets/public_domain/odysseus.jpg",
             "file:assets/v6/knight_manesse.jpg"]

    def grid_img(self, cols, rows, seed, extra_pool=False):
        S = self.S
        key = ("grid", cols, rows, seed, extra_pool)
        if key in self._img:
            return self._img[key]
        bw, bh = int(self.sx1 - self.sx0), int(self.sy1 - self.sy0 - 10 * S)
        g = max(1, int(6 * S * min(1.0, 8 / cols)))
        cw, ch = (bw - g * (cols - 1)) / cols, (bh - g * (rows - 1)) / rows
        im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        rng = random.Random(seed)
        pool_srcs = list(self.FACES)
        if extra_pool:
            extras = [f"pool:{k}" for th in ("faces", "portrait") for k in BY_THEME.get(th, [])]
            pool_srcs = list(dict.fromkeys(pool_srcs + extras))
        order = list(pool_srcs)
        tiles = []
        for r in range(rows):
            for c in range(cols):
                if not order:
                    order = list(pool_srcs)
                    rng.shuffle(order)
                src = order.pop(rng.randrange(len(order)))
                base, rect = self.src_image(src)
                if base is None:
                    continue
                tk = ("tile", src, int(cw), int(ch))
                if tk not in self._img:
                    if rect:
                        tile = ImageOps.fit(base.convert("RGB"), (max(2, int(cw)), max(2, int(ch))), Image.LANCZOS).convert("RGBA")
                    else:
                        tile = Image.new("RGBA", (max(2, int(cw)), max(2, int(ch))), (38, 34, 32, 255))
                        cut = ImageOps.contain(base, (max(2, int(cw)), max(2, int(ch))), Image.LANCZOS)
                        tile.alpha_composite(cut, ((tile.width - cut.width) // 2, tile.height - cut.height))
                    self._img[tk] = tile
                x, y = int(c * (cw + g)), int(r * (ch + g))
                tiles.append((self._img[tk], x, y))
                im.alpha_composite(self._img[tk], (x, y))
        self._img[key] = (im, tiles)
        return self._img[key]

    def st_grid(self, frame, t, it):
        S = self.S
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        cols, rows = it["cols"], it["rows"]
        if it.get("grow"):
            im, tiles = self.grid_img(cols, rows, 3)
            span = max(0.5, it["t1"] - it["t0"] - 1.0)
            for i, (tile, x, y) in enumerate(tiles):
                tt = it["t0"] + span * i / len(tiles)
                ka = ease((t - tt) / 0.3)
                self.paste(frame, tile, self.sx0 + x, self.sy0 + y + (1 - ka) * 14 * S, ka * a)
        else:
            levels = [it["t0"]] + [T(r) for r in it.get("subdivide", [])]
            lvl = max(i for i, lt in enumerate(levels) if t >= lt - 1e-6) if t >= levels[0] else 0
            im, _ = self.grid_img(cols * 2 ** lvl, rows * 2 ** lvl, 5 + lvl, extra_pool=(lvl >= 1))
            if lvl == 0:
                k = ease((t - it["t0"]) / 0.6)
                self.paste(frame, im, self.sx0, self.sy0 + (1 - k) * 30 * S, a * k)
            else:
                prev, _ = self.grid_img(cols * 2 ** (lvl - 1), rows * 2 ** (lvl - 1), 4 + lvl, extra_pool=(lvl - 1 >= 1))
                k = ease((t - levels[lvl]) / 0.5)
                self.paste(frame, prev, self.sx0, self.sy0, a * (1 - k))
                self.paste(frame, im, self.sx0, self.sy0, a * k)
        if it.get("caption"):
            c = it["caption"]
            ka, kui, _ = self.life(t, T(c["at"]), it["t1"], din=0.35)
            ch = self.chip_img(c["text"], "accent")
            self.paste(frame, ch, self.scx - ch.width / 2, self.sy1 - ch.height - 8 * S + (1 - kui) * 16 * S, ka)

    def st_chain(self, frame, t, it):
        S = self.S
        n = len(it["items"])
        gap = 46 * S
        cw = (self.sx1 - self.sx0 - gap * (n - 1)) / n
        cards = [self.picture(x["src"], cw, 300 * S, fill=True) for x in it["items"]]
        d = BlendDraw(frame)
        y = self.sy0 + 80 * S
        for i, (x_it, pic) in enumerate(zip(it["items"], cards)):
            if pic is None:
                continue
            im, off, iw, ih = pic
            a, ui, uo = self.life(t, x_it["t"], it["t1"])
            if it.get("improve"):
                a *= 0.45 + 0.55 * (i / max(1, n - 1)) if t > it["items"][-1]["t"] + 0.4 else 1.0
            x = self.sx0 + i * (cw + gap)
            self.paste(frame, im, x - off, y - off + (1 - ui) * 40 * S, a)
            if i < n - 1:
                ka = ease((t - it["items"][i + 1]["t"]) / 0.3) * (1 - uo)
                if ka > 0:
                    ax0, ax1 = x + iw + 8 * S, x + cw + gap - 8 * S
                    ay = y + ih / 2
                    col = (self.C["accent"] if it.get("improve") else self.C["label_ink"]) + (int(255 * ka),)
                    d.line([(ax0, ay), (ax1, ay)], fill=col, width=int(5 * S))
                    d.polygon([(ax1 + 4 * S, ay), (ax1 - 10 * S, ay - 9 * S), (ax1 - 10 * S, ay + 9 * S)], fill=col)
        if it.get("improve"):
            cat = T(it["chip"]["at"]) if (it.get("chip") or {}).get("at") else it["items"][-1]["t"] + 0.5
            ka, kui, _ = self.life(t, cat, it["t1"], din=0.35)
            ch = self.chip_img((it.get("chip") or {}).get("text", "keep what worked, correct what did not"), "accent", px=28)
            self.paste(frame, ch, self.scx - ch.width / 2, y + 330 * S + (1 - kui) * 14 * S, ka)


    # ── draft 6 scenes ──────────────────────────────────────
    STAGES17 = [("DEPARTURE", ["The Call to Adventure", "Refusal of the Call", "Supernatural Aid", "Crossing the First Threshold", "Belly of the Whale"]),
                ("INITIATION", ["The Road of Trials", "Meeting with the Goddess", "Woman as Temptress", "Atonement with the Father", "Apotheosis", "The Ultimate Boon"]),
                ("RETURN", ["Refusal of the Return", "The Magic Flight", "Rescue from Without", "Crossing the Return Threshold", "Master of the Two Worlds", "Freedom to Live"])]
    SYMBOLIC = {"Supernatural Aid", "Belly of the Whale", "Meeting with the Goddess", "Woman as Temptress", "Atonement with the Father",
                "Apotheosis", "The Magic Flight", "Rescue from Without"}

    def st_stages17(self, frame, t, it):
        """Campbell's map of the maps: all 17 stages appear; the symbolic ones turn crimson; two are struck through."""
        S = self.S
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        bw, bh = int(self.sx1 - self.sx0), int(self.sy1 - self.sy0 - 6 * S)
        panel = Image.new("RGBA", (bw, bh), self.C["strip"] + (255,))
        d = ImageDraw.Draw(panel)
        ink = self.C["ink"]
        red = self.C["accent"]
        pad = 26 * S
        d.text((pad, pad), it.get("title", ""), font=font("t", 46 * S), fill=ink + (255,))
        r0, r1 = (T(x) for x in it["reveal"])
        dim_k = ease((t - T(it["dim_at"])) / 0.6) if it.get("dim_at") else 0
        strikes = {name: T(at) for name, at in zip(it.get("strike", []), it.get("strike_at", []))}
        colw = (bw - 2 * pad - 2 * 18 * S) / 3
        fn = font("r", 30 * S)
        fi = font("i", 30 * S)
        n_all, idx = 17, 0
        for c, (head, names) in enumerate(self.STAGES17):
            x = pad + c * (colw + 18 * S)
            y = pad + 84 * S
            d.text((x, y), head, font=font("b", 24 * S), fill=red + (255,))
            y += 46 * S
            for name in names:
                k = clamp((t - (r0 + (r1 - r0) * idx / n_all)) / 0.25)
                idx += 1
                sym = name in self.SYMBOLIC
                f = fi if (sym and dim_k > 0.5) else fn
                rows, cur = [], ""
                for w in name.split():
                    if cur and fn.getlength(cur + " " + w) > colw:
                        rows.append(cur)
                        cur = w
                    else:
                        cur = (cur + " " + w).strip()
                rows.append(cur)
                if k > 0:
                    col = tuple(int(ink[j] + (red[j] - ink[j]) * (dim_k if sym else 0)) for j in range(3))
                    yy = y
                    for r in rows:
                        d.text((x, yy), r, font=f, fill=col + (int(255 * k),))
                        if name in strikes:
                            ks = ease_out((t - strikes[name]) / 0.4)
                            if ks > 0:
                                ym = yy + f.size * 0.62
                                d.line([(x - 2 * S, ym), (x - 2 * S + (f.getlength(r) + 4 * S) * ks, ym)], fill=red + (255,), width=int(4 * S))
                        yy += f.size * 1.1
                y += len(rows) * fn.size * 1.1 + 13 * S
        self.paste(frame, panel, self.sx0, self.sy0 + (1 - ui) * 24 * S, a)
        if it.get("caption"):
            c = it["caption"]
            ka, kui, _ = self.life(t, T(c["at"]), it["t1"], din=0.35)
            ch = self.chip_img(c["text"], "accent", px=28)
            self.paste(frame, ch, self.scx - ch.width / 2, self.sy1 - ch.height - 26 * S + (1 - kui) * 12 * S, ka * a)

    def sym_img(self, sym, px, color):
        """Render P₁ / TT / EE as a base letter with a lowered small digit (subscript glyphs are not in the fonts)."""
        key = ("sym", sym, int(px), color)
        if key in self._img:
            return self._img[key]
        base, sub = (sym[:-1], sym[-1]) if sym[-1] in "₀₁₂₃₄₅₆₇₈₉" else (sym, "")
        sub = str("₀₁₂₃₄₅₆₇₈₉".index(sub)) if sub else ""
        fb, fs = font("t", px), font("t", px * 0.5)
        w = int(fb.getlength(base) + (fs.getlength(sub) + px * 0.04 if sub else 0) + 8)
        im = Image.new("RGBA", (w, int(px * 1.3)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.text((0, 0), base, font=fb, fill=color + (255,))
        if sub:
            d.text((fb.getlength(base) + px * 0.04, px * 0.62), sub, font=fs, fill=color + (255,))
        self._img[key] = im
        return im

    def st_schema(self, frame, t, it):
        """Popper's schema P1 → TT → EE → P2, built word by word, then extended: it never ends where it began."""
        S = self.S
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        # the source: book plate and portrait, top left
        bp = self.picture(it["book"], 170 * S, 250 * S)
        pp = self.picture(it["portrait"], 170 * S, 250 * S) if it.get("portrait") else None
        x = self.sx0
        for pic, lab in ((bp, None), (pp, ("Karl Popper", "Objective Knowledge, 1972"))):
            if pic is None:
                continue
            self.paste(frame, pic[0], x, self.sy0 + (1 - ui) * 20 * S, a)
            if lab:
                lb = self.label_img(*lab, maxw=330 * S)
                self.paste(frame, lb, x + pic[2] + 18 * S, self.sy0 + pic[3] - lb.height, a)
            x += pic[2] + 18 * S
        # the chain of symbols
        white, red = self.C["label_ink"], self.C["accent"]
        seq = [(st["sym"], st.get("label", ""), T(st["at"])) for st in it["steps"]]
        if it.get("extend_at"):
            te = T(it["extend_at"])
            seq += [("TT", "", te + 0.0), ("EE", "", te + 0.3), ("P₃", "", te + 0.6), ("TT", "", te + 0.9), ("EE", "", te + 1.2), ("P₄", "", te + 1.5)]
        px = 120 * S
        arrow = 70 * S
        syms = [self.sym_img(sy, px, white) for sy, _, _ in seq]
        xs, xx = [], 0.0
        for im in syms:
            xs.append(xx)
            xx += im.width + arrow
        ybase = self.sy0 + 345 * S
        visible = [i for i, (_, _, ts) in enumerate(seq) if t >= ts - 0.05]
        shift = 0.0
        if visible:
            last = visible[-1]
            right_edge = xs[last] + syms[last].width
            room = (self.sx1 - self.sx0) - 20 * S
            want = max(0.0, right_edge - room)
            shift = want
            if it.get("extend_at") and t > T(it["extend_at"]):     # glide rather than jump
                k = ease((t - T(it["extend_at"])) / 1.8)
                shift = want * (0.6 + 0.4 * k) if want > 0 else 0
        d = BlendDraw(frame)
        for i, ((sy, lab, ts), im) in enumerate(zip(seq, syms)):
            k = ease_out((t - ts) / 0.35)
            if k <= 0:
                continue
            X = self.sx0 + xs[i] - shift
            fade = clamp((X - (self.sx0 - 120 * S)) / (140 * S))       # earlier steps fade as the chain moves on
            al = a * k * fade
            if al <= 0.01:
                continue
            self.paste(frame, im, X, ybase - im.height / 2 + (1 - k) * 16 * S, al)
            if lab:
                lb = font("r", 27 * S)
                rows = lab.split(" ", 1) if lb.getlength(lab) > im.width + 40 * S else [lab]
                yy = ybase + px * 0.62
                for r in rows:
                    d.text((X + im.width / 2, yy), r, font=lb, fill=white + (int(230 * al),), anchor="mt")
                    yy += lb.size * 1.15
            if i > 0:                                   # arrow into this step
                ax1 = X - 10 * S
                ax0 = ax1 - arrow + 20 * S
                ay = ybase
                col = red + (int(255 * al),)
                d.line([(ax0, ay), (ax1, ay)], fill=col, width=int(5 * S))
                d.polygon([(ax1 + 4 * S, ay), (ax1 - 12 * S, ay - 10 * S), (ax1 - 12 * S, ay + 10 * S)], fill=col)
        # trailing ellipsis while the chain keeps going
        if it.get("extend_at") and t > T(it["extend_at"]) + 1.7:
            k = ease((t - T(it["extend_at"]) - 1.7) / 0.4)
            last = len(seq) - 1
            X = self.sx0 + xs[last] - shift + syms[last].width + 14 * S
            d.text((min(X, self.sx1 - 60 * S), ybase), "…", font=font("t", px * 0.8), fill=red + (int(255 * a * k),), anchor="lm")
        # chips: where the pattern holds
        yy = self.sy1 - 70 * S
        xx = self.sx0
        for c in it.get("chips", []):
            ka, kui, _ = self.life(t, T(c["at"]), it["t1"], din=0.3)
            ch = self.chip_img(c["text"], c.get("style", "paper"), px=32)
            self.paste(frame, ch, xx, yy + (1 - kui) * 12 * S, ka * a)
            xx += ch.width + 18 * S

    def st_list(self, frame, t, it):
        """A short column of stamps, one per spoken idea, with an optional conclusion underneath."""
        S = self.S
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        chips = [(c, self.chip_img(c["text"], c.get("style", "paper"), px=36)) for c in it["items"]]
        fin = self.chip_img(it["final"]["text"], "accent", px=40) if it.get("final") else None
        total = sum(ch.height + 16 * S for _, ch in chips) + (fin.height + 50 * S if fin else 0) + (64 * S if it.get("title") else 0)
        y = self.sy0 + max(0, ((self.sy1 - self.sy0) - total) / 2)
        if it.get("title"):                              # the heading arrives with the first stamp
            th = min(T(c["at"]) for c in it["items"]) - 0.35
            ka = a * ease((t - th) / 0.4)
            BlendDraw(frame).text((self.scx, y + 20 * S), it["title"].upper(), font=font("b", 30 * S), fill=self.C["accent"] + (int(255 * ka),), anchor="mm")
            y += 64 * S
        for c, ch in chips:
            ka, kui, _ = self.life(t, T(c["at"]), it["t1"], din=0.3)
            self.paste(frame, ch, self.scx - ch.width / 2, y + (1 - kui) * 14 * S, ka * a)
            y += ch.height + 16 * S
        if fin:
            ka, kui, _ = self.life(t, T(it["final"]["at"]), it["t1"], din=0.4)
            y += 22 * S
            d = BlendDraw(frame)
            d.line([(self.scx - 60 * S, y), (self.scx + 60 * S, y)], fill=self.C["accent"] + (int(255 * ka * a),), width=max(1, int(3 * S)))
            self.paste(frame, fin, self.scx - fin.width / 2, y + 26 * S + (1 - kui) * 14 * S, ka * a)

    def st_quote(self, frame, t, it):
        """A sentence set large, revealed word by word as it is spoken, with its source underneath."""
        S = self.S
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        key = ("quote", it["text"])
        if key not in self._img:
            f = font("ti", 76 * S)
            rows, cur = [], []
            for w in it["text"].split():
                if cur and f.getlength(" ".join(cur + [w])) > 800 * S:
                    rows.append(cur)
                    cur = []
                cur.append(w)
            rows.append(cur)
            self._img[key] = (f, rows)
        f, rows = self._img[key]
        words = [w for r in rows for w in r]
        t0 = T(it["at_text"])
        line = next(ln for s_ in SECS for ln in s_["lines"] if ln["start"] <= t0 <= ln["end"] + 0.01)
        n_show = len(words) if t >= line["end"] else int(len(words) * clamp((t - t0) / max(0.3, line["end"] - t0 - 0.2))) + 1
        d = BlendDraw(frame)
        lh = f.size * 1.18
        y = self.sy0 + ((self.sy1 - self.sy0) - lh * len(rows) - 90 * S) / 2
        d.text((self.sx0 - 6 * S, y - 40 * S), "“", font=font("t", 150 * S), fill=self.C["accent"] + (int(255 * a),))
        k = 0
        for r in rows:
            x = self.scx - f.getlength(" ".join(r)) / 2
            for w in r:
                al = a if k < n_show else 0
                if al:
                    d.text((x, y), w, font=f, fill=self.C["label_ink"] + (int(255 * al),))
                x += f.getlength(w + " ")
                k += 1
            y += lh
        if it.get("by"):
            fb = font("r", 24 * S)
            ka = a * ease((t - line["end"] + 0.4) / 0.5)
            yy = y + 30 * S
            words_by, cur, out = it["by"].split(), "", []
            for w in words_by:
                if cur and fb.getlength(cur + " " + w) > 800 * S:
                    out.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            out.append(cur)
            for r in out:
                d.text((self.scx, yy), r, font=fb, fill=tuple(int(c * 0.75) for c in self.C["label_ink"]) + (int(255 * ka),), anchor="mt")
                yy += fb.size * 1.25

    # ── chapter cards ───────────────────────────────────────
    def chapter_alpha(self, t):
        for chp in self.chapters:
            if chp["in"] <= t < chp["end"]:
                if t < chp["full"]:
                    return chp, ease((t - chp["in"]) / (chp["full"] - chp["in"]))
                if t < chp["out"]:
                    return chp, 1.0
                return chp, 1 - ease((t - chp["out"]) / (chp["end"] - chp["out"]))
        return None, 0.0

    def draw_chapter(self, frame, t, chp, k):
        S = self.S
        ground = Image.new("RGBA", (self.W, self.H), (9, 9, 9, 255))
        if k >= 0.999:
            frame.paste(ground)
        else:
            self.paste(frame, ground, 0, 0, k)
        lay = self.chapter_imgs[chp["sid"]]
        drift = (t - chp["in"]) / max(0.5, chp["end"] - chp["in"])
        self.paste(frame, lay, 0, 640 * S + (1 - drift) * 14 * S, k)

    # ── frame ───────────────────────────────────────────────
    def frame(self, t):
        if t >= self.reading_at + 0.6:                   # further reading, then fade to black
            out = self.reading_card.copy()
            k = clamp((DUR - 0.8 - t) / 0.8) if t > DUR - 0.8 else 1.0
            if k < 1:
                out = Image.blend(Image.new("RGBA", out.size, (0, 0, 0, 255)), out, k)
            return np.asarray(out.convert("RGB"))
        if t >= self.endcard + 0.6:
            out = self.end_card.copy()
            if t >= self.reading_at:
                out.alpha_composite(self.reading_card.copy() if t >= self.reading_at + 0.6 else Image.blend(Image.new("RGBA", out.size, (0, 0, 0, 0)), self.reading_card, ease((t - self.reading_at) / 0.6)))
            return np.asarray(out.convert("RGB"))
        chp, ck = self.chapter_alpha(t)
        if chp and ck >= 0.999:                          # card fully up: nothing else is visible
            frame = Image.new("RGBA", (self.W, self.H), (9, 9, 9, 255))
            self.draw_chapter(frame, t, chp, 1.0)
            return np.asarray(frame.convert("RGB"))
        frame = self.background(t)
        if t < self.title_end + 0.7:
            k_in = ease(t / 0.8)
            self.draw_title(frame, t, (1 - ease((t - self.title_end) / 0.7)) * k_in)
            if k_in < 1:
                frame = Image.blend(Image.new("RGBA", frame.size, (0, 0, 0, 255)), frame, k_in)
        self.draw_stage(frame, t)
        self.draw_text(frame, t)
        self.draw_tags(frame, t)
        if chp:
            self.draw_chapter(frame, t, chp, ck)
        if t >= self.endcard:
            self.paste(frame, self.end_card, 0, 0, ease((t - self.endcard) / 0.6))
        return np.asarray(frame.convert("RGB"))


def overlay_safe(img):
    S = img.width / 1080
    o = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(o)
    d.rectangle([0, 0, img.width, 220 * S], fill=(255, 0, 0, 70))
    d.rectangle([0, img.height - 480 * S, img.width, img.height], fill=(255, 0, 0, 70))
    d.rectangle([img.width - 140 * S, 0, img.width, img.height], fill=(255, 0, 0, 70))
    return Image.alpha_composite(img.convert("RGBA"), o).convert("RGB")


def mix_audio(out_wav):
    vo_user = ROOT / "assets" / "voiceover_draft6.wav"
    vo = vo_user if vo_user.exists() else D4 / "build" / "vo.wav"
    music_user = ROOT / CFG["music"]["file"]
    sound = D4 / "build" / "sound_bed.wav"
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_sound_v6.py")] + ([str(music_user)] if music_user.exists() else []), check=True)
    m = CFG["music"]
    parts = [f"between(t,{ln['start'] - 0.3:.2f},{ln['end'] + 0.6:.2f})" for s in SECS for ln in s["lines"]]
    duck = 10 ** (-m["duck_db"] / 20)
    L = CFG["loudness"]
    trans = D4 / "build" / "transitions.wav"           # chapter-card sound, mixed after the ducking so it is never pulled down
    fc = (f"[1:a]aresample=48000,volume='if({'+'.join(parts)},{duck:.4f},1)':eval=frame[bed];"
          f"[2:a]aresample=48000[tr];"
          f"[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0,apad[v];[v][bed][tr]amix=inputs=3:duration=longest:normalize=0,"
          f"atrim=0:{DUR},loudnorm=I={L['integrated_lufs']}:TP={L['true_peak_db']}:LRA=11,aresample=48000[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vo), "-i", str(sound), "-i", str(trans), "-filter_complex", fc,
                    "-map", "[a]", "-ar", "48000", str(out_wav)], check=True)


def render_chunk(mode, a, b, out):
    """Frames a..b-1 (t = i / fps) → a near-lossless H.264 file; chunks are joined with the concat demuxer."""
    R = Renderer(mode)
    crf = "14" if mode == "final" else str(CFG["output"][mode]["crf"])
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{R.W}x{R.H}",
                            "-r", str(R.fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast" if mode == "preview" else "fast",
                            "-crf", crf, "-pix_fmt", "yuv420p", "-threads", "2", str(out)], stdin=subprocess.PIPE)
    for i in range(a, b):
        enc.stdin.write(np.ascontiguousarray(R.frame(i / R.fps), dtype=np.uint8).tobytes())
        if (i - a) % 600 == 0:
            print(f"  chunk {out.stem}: {i - a}/{b - a}", flush=True)
    enc.stdin.close()
    if enc.wait():
        sys.exit(f"encoder failed for {out}")


def main():
    args = sys.argv[1:]
    mode = args[0] if args else "preview"
    if mode == "still":
        safe = "--safe" in args
        R = Renderer("final")
        for ref in sorted([a for a in args[1:] if a != "--safe"], key=T):
            img = Image.fromarray(R.frame(T(ref)))
            if safe:
                img = overlay_safe(img)
            name = re.sub(r"[^A-Za-z0-9.@+~-]", "_", ref)
            out = D4 / "build" / f"still_{name}{'_safe' if safe else ''}.png"
            img.save(out)
            print(out.relative_to(ROOT), f"t={T(ref):.2f}")
        if MISSING:
            print("missing images:", sorted(MISSING))
        return
    if mode == "chunk":                                   # internal: chunk <mode> <first frame> <end frame> <out.mp4>
        render_chunk(args[1], int(args[2]), int(args[3]), Path(args[4]))
        return
    R = Renderer(mode)
    wav = D4 / "build" / "mix.wav"
    mix_audio(wav)
    o = CFG["output"][mode]
    out = ROOT / o["file"]
    out.parent.mkdir(parents=True, exist_ok=True)
    master = D4 / "build" / f"master_{mode}.mp4"
    # 1) frames → a near-lossless master (video only), rendered in parallel chunks (frames are a pure function of t)
    jobs = int(os.environ.get("JOBS", "4"))
    n = int(math.ceil(DUR * R.fps - 1e-6))
    bounds = [round(n * k / jobs) for k in range(jobs + 1)]
    parts = [D4 / "build" / f"chunk_{mode}_{k}.mp4" for k in range(jobs)]
    procs = [subprocess.Popen([sys.executable, __file__, "chunk", mode, str(a), str(b), str(p)])
             for a, b, p in zip(bounds, bounds[1:], parts)]
    if any(p.wait() for p in procs):
        sys.exit("a chunk failed")
    lst = D4 / "build" / f"chunks_{mode}.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(master)], check=True)
    for p in parts:
        p.unlink()
    # 2) final: two-pass encode at the bitrate that keeps the file under GitHub's 100 MB limit; preview: just mux
    if mode == "final":
        kbps = int((o.get("target_mb", 92) * 8e6 / DUR - 192e3) / 1000)
        log = str(D4 / "build" / "x264pass")
        common = ["-c:v", "libx264", "-preset", o["preset"], "-b:v", f"{kbps}k", "-pix_fmt", "yuv420p", "-passlogfile", log]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(master)] + common + ["-pass", "1", "-an", "-f", "null", "/dev/null"], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(master), "-i", str(wav)] + common +
                       ["-pass", "2", "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(master), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(out)], check=True)
    print("wrote", out.relative_to(ROOT))
    if MISSING:
        print("missing images:", sorted(MISSING))


if __name__ == "__main__":
    main()
