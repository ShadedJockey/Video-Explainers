"""Draft 9 renderer: "The Hero With Infinite Faces", a three-minute cut (1080×1920), narrated in the author's cloned voice.

    python tools/render_v9.py preview              → draft9/build/preview_540x960.mp4
    python tools/render_v9.py final                → final/hero_infinite_faces_v9_vertical.mp4 (two-pass, under 100 MB)
    python tools/render_v9.py still [--safe] s1.3~galaxies s3.4@0.8 …   → draft9/build/still_<ref>.png

Design: draft9/DESIGN.md · plan: draft9/PLAN.md · stage: draft9/scenes.yaml · settings: draft9/config.yaml · script: draft9/narration.md
Times can point at a spoken word: s1.3~galaxies (from draft9/build/words.json, made by tools/v9_align.py).
Layout (1080×1920): header tags y 230 · narration strips y 300–740 · stage y 780–1430 · x 60–940 (TikTok-safe).

Draft 9 revises draft 8's script (Popper and Deutsch kept apart, the link to heroes stated as the author's own, the
problem-solving ability as learned rather than inborn, Campbell's recurring pattern, Zelda's new Link in each age) and keeps
its pictures and layouts (tools/v8_layouts.py). Chapter changes are a little slower than draft 8's (config.yaml → cards).
"""
import difflib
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

from v8_layouts import Layouts

ROOT = Path(__file__).resolve().parents[1]
D4 = ROOT / "draft9"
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


CARDS = CFG.get("cards", {})
CARD_HOLD = CARDS.get("hold", 0.6)            # the ending chapter holds this long after its last word …
CARD_DISSOLVE = CARDS.get("dissolve", 0.8)    # … then dissolves while the card comes up
CARD_FULL = CARD_HOLD + CARD_DISSOLVE         # a chapter card is fully up this long after the last word of the chapter before it
CARD_OUT = CARDS.get("out_before", 0.85)      # the card starts to dissolve this long before the next chapter's first word
CARD_OUT_LEN = CARDS.get("out_len", 0.6)


def last_word(i):
    """End of the last spoken line of SECS[i] (a section's "end" also counts the air after its last line)."""
    return SECS[i]["lines"][-1]["end"]


def section_at(t):
    """The chapter on screen: it changes when the chapter card is fully up."""
    cur = SECS[0]["id"]
    for i in range(1, len(SECS)):
        if t >= last_word(i - 1) + CARD_FULL:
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
    for k in CFG["collage"].get("exclude_ids", []):      # pictures the grade turns almost entirely black (they read as holes)
        pool.pop(k, None)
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


def smart(s):
    """Typographic quotation marks for everything drawn: ' → ’ (‘ at the start of a word), " → “ … ”."""
    if not s or ("'" not in s and '"' not in s):
        return s
    out = []
    for i, ch in enumerate(s):
        j = i - 1
        while j >= 0 and s[j] == "*":                     # look through *italic* markers
            j -= 1
        prev = s[j] if j >= 0 else " "
        opening = prev.isspace() or prev in "([{“‘—–/"
        if ch == "'":
            out.append("‘" if opening else "’")
        elif ch == '"':
            out.append("“" if opening else "”")
        else:
            out.append(ch)
    return "".join(out)


def tokens(line):
    """Words with their style (r regular, i italic, b bold) from **bold** / *italic* markup.
    Punctuation that touches a word is glued to it (several pieces joined by \\x00, their styles by |)."""
    s = smart(line.strip())
    out = []
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", s):
        if not part:
            continue
        st = "b" if part.startswith("**") else ("i" if part.startswith("*") else "r")
        for w in part.strip("*").split():
            out.append((w, st))
    glued = []
    for w, st in out:                                     # closing punctuation joins the word before it
        if glued and re.fullmatch(r"[.,;:!?…’”)\]]+", w):
            pw, pst = glued[-1]
            glued[-1] = (pw + "\x00" + w, pst + "|" + st)
        else:
            glued.append((w, st))
    final = []
    for w, st in glued:                                   # opening marks join the word after them
        if final and re.fullmatch(r"[“‘(\[]+", final[-1][0]):
            pw, pst = final.pop()
            w, st = pw + "\x00" + w, pst + "|" + st
        final.append((w, st))
    return final


def segs(w, st):
    if "\x00" in w:
        return list(zip(w.split("\x00"), st.split("|")))
    return [(w, st)]


def bare(w):
    """A token as a plain word, for matching against the speech alignment."""
    return re.sub(r"[^a-z0-9]", "", w.replace("\x00", "").lower().replace("ä", "a"))


def body_fonts(px):
    return lambda s: font(s, px)


def row_width(row, fmap):
    sp = fmap("r").getlength(" ")
    return sum(sum(fmap(s).getlength(x) for x, s in segs(w, st)) for w, st in row) + sp * (len(row) - 1)


def text_width(row, px):
    return row_width(row, body_fonts(px))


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


def split_two(text, fnt):
    """A short label in two rows: the most balanced break that does not end the first row on a weak word ("a | tentative
    theory" becomes "a tentative | theory")."""
    ws = text.split()
    if len(ws) < 2:
        return [text]
    best = None
    for i in range(1, len(ws)):
        a, b = " ".join(ws[:i]), " ".join(ws[i:])
        cost = max(fnt.getlength(a), fnt.getlength(b)) + (1e4 if ws[i - 1].lower() in WEAK_ENDS else 0)
        if best is None or cost < best[0]:
            best = (cost, [a, b])
    return best[1]


WEAK_ENDS = {   # never end a row on these: articles, determiners, auxiliaries, subject pronouns, prepositions, conjunctions
    "a", "an", "the", "of", "to", "and", "or", "nor", "in", "on", "at", "by", "for", "with", "its", "their", "his", "her", "our",
    "my", "your", "as", "that", "who", "which", "from", "into", "than", "but", "yet", "so", "is", "are", "was", "were", "be",
    "been", "has", "have", "had", "can", "could", "will", "would", "should", "may", "might", "must", "do", "does", "did", "not",
    "never", "only", "most", "more", "very", "all", "any", "each", "every", "some", "no", "same", "this", "these", "those",
    "such", "both", "many", "much", "few", "far", "i", "we", "you", "he", "she", "it", "they", "about", "after", "before",
    "between", "through", "throughout", "under", "over", "despite", "without", "within", "across", "against", "around",
    "toward", "towards", "upon", "inside", "if", "when", "where", "while", "because", "even", "one", "two", "like", "instead"}
WEAK_ENDS |= {   # adjectives and adverbs stay with the word they qualify
    "american", "swiss", "british", "greek", "roman", "persian", "chinese", "japanese", "italian", "assyrian", "medieval",
    "toxic", "great", "greatest", "single", "entire", "particular", "tentative", "open-ended", "new", "real",
    "static", "past", "better", "second", "revolutionary", "related", "common", "simple", "spreading", "poisoned", "unknown",
    "chivalric", "epic", "idealised", "cultural", "convergent", "similar", "moral", "own", "blind", "camera-like",
    "error-correcting", "simulated", "infinite", "whole", "other", "often", "rarely", "reliably", "always", "also", "still",
    "just", "almost", "far"}
WEAK_ENDS = {re.sub(r"[^a-z0-9]", "", w) for w in WEAK_ENDS}
NO_BREAK = {("video", "games"), ("science", "fiction"), ("epic", "fantasy"), ("blind", "spots"), ("hero", "stories"),
            ("real", "people"), ("real", "lives"), ("heroic", "spirit"), ("new", "era"), ("half", "a"), ("a", "billion"),
            ("billion", "years"), ("years", "ago"), ("held", "back"), ("drink", "from"), ("live", "with")}
CLAUSE_START = {  # a row starts well on these (a new clause begins)
    "and", "or", "but", "yet", "so", "which", "that", "who", "where", "when", "while", "because", "if", "even", "what", "how",
    "why", "instead", "not", "though", "although", "until", "since", "unless"}
NEUTRAL_START = {  # a row may start on these (prepositions, articles, auxiliaries)
    "to", "a", "an", "the", "in", "on", "at", "by", "for", "with", "from", "into", "as", "than", "like", "across", "despite",
    "inside", "through", "throughout", "about", "after", "before", "without", "within", "of", "is", "are", "was", "were",
    "can", "could", "will", "would", "have", "has", "had", "do", "does", "did"}


def wrap_balanced(toks, fmap, maxw, min_rows=1, max_rows=5):
    """Line breaks for a block of text, chosen the way subtitle editors choose them: break after punctuation or before a
    conjunction or preposition; never inside a title (*italic* run) or a name, never after an article, auxiliary or subject
    pronoun; no one-word last row; rows of similar length. Uses the greedy row count, or one more row if that reads better."""
    n = len(toks)
    if n == 0:
        return []
    widths = {}

    def w(i, j):
        if (i, j) not in widths:
            widths[(i, j)] = row_width(toks[i:j], fmap)
        return widths[(i, j)]

    greedy = []
    cur = []
    for tok in toks:
        if cur and row_width(cur + [tok], fmap) > maxw:
            greedy.append(cur)
            cur = []
        cur.append(tok)
    greedy.append(cur)
    INF = float("inf")

    def break_cost(j):
        """Cost of a break between toks[j-1] and toks[j]."""
        pw, pst = toks[j - 1]
        nw, nst = toks[j]
        ptxt = pw.replace("\x00", "")
        ntxt = nw.replace("\x00", "")
        c = 0.0
        if re.search(r"[;:.?!]\W*$", ptxt):
            c -= 0.24
        elif re.search(r"[,…—–]\W*$", ptxt):
            c -= 0.15
        elif bare(nw) in CLAUSE_START:
            c -= 0.05
        elif bare(nw) in NEUTRAL_START:
            c += 0.08                                     # before a preposition, article or auxiliary
        elif (ptxt[:1].isupper() and j - 1 > 0) or ntxt[:1].isupper():
            pass                                          # after a name, before a name
        else:
            c += 0.3                                      # inside a phrase
        if (bare(pw), bare(nw)) in NO_BREAK:
            c += 0.6
        if (bare(pw) in WEAK_ENDS or re.search(r"’s$", ptxt)) and not re.search(r"[,;:.?!]\W*$", ptxt):
            c += 0.8                                      # a word that belongs with the next one
        last_style = pst.split("|")[-1]
        first_style = nst.split("|")[0]
        if last_style in ("i", "b") and first_style == last_style and not re.search(r"[,;:.?!]\W*$", ptxt):
            c += 0.8                                      # inside a title or a bold phrase
        if ptxt[:1].isupper() and not re.search(r"\W$", ptxt) and j - 1 > 0:
            if ntxt[:1].isupper():
                c += 0.5                                  # inside a name ("Carl Jung")
            elif bare(nw) in ("of", "the", "and") and any(x[0].replace("\x00", "")[:1].isupper() for x in toks[j + 1:j + 3]):
                c += 0.5                                  # inside a name ("Hero / of Time")
        return c

    def row_cost(i, j):
        ww = w(i, j)
        if ww > maxw and j - i > 1:
            return INF
        slack = (maxw - ww) / maxw
        c = 0.6 * slack ** 2 if j < n else 0.45 * slack ** 2
        if j < n:
            c += break_cost(j)
            if bare(toks[j][0]) in ("and", "or") and any(re.search(r",\W*$", x[0].replace("\x00", "")) for x in toks[i:j - 1]):
                c += 0.35                                 # would split a list ("a monster, a famine / and a disease")
        elif j - i == 1 and n > 1:
            c += 4.0                                      # a lone word on the last row
        elif j - i == 2 and n > 7 and ww < 0.3 * maxw:
            c += 0.3                                      # a stub of a last row
        return c

    best_out, best_score = greedy, INF
    for rows_n in range(max(min_rows, len(greedy)), min(max_rows, len(greedy) + 1) + 1):
        best = [[INF] * (n + 1) for _ in range(rows_n + 1)]
        back = [[0] * (n + 1) for _ in range(rows_n + 1)]
        best[0][0] = 0.0
        for r in range(1, rows_n + 1):
            for j in range(1, n + 1):
                for i in range(r - 1, j):
                    if best[r - 1][i] == INF:
                        continue
                    c = row_cost(i, j)
                    if c == INF:
                        continue
                    if best[r - 1][i] + c < best[r][j]:
                        best[r][j] = best[r - 1][i] + c
                        back[r][j] = i
        score = best[rows_n][n] + 0.18 * (rows_n - len(greedy))
        if score < best_score:
            out, j = [], n
            for r in range(rows_n, 0, -1):
                i = back[r][j]
                out.append(toks[i:j])
                j = i
            best_out, best_score = out[::-1], score
    return best_out


def draw_tokens(d, x, y, row, fmap, fill, anchor="lm"):
    sp = fmap("r").getlength(" ")
    for w, st in row:
        for txt, s in segs(w, st):
            f = fmap(s)
            d.text((x, y), txt, font=f, fill=fill, anchor=anchor)
            x += f.getlength(txt)
        x += sp


def draw_row(d, x, y, row, px, fill):
    draw_tokens(d, x, y, row, body_fonts(px), fill)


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
class Renderer(Layouts):
    T = staticmethod(T)
    BlendDraw = BlendDraw
    smart_fn = staticmethod(smart)

    def font_fn(self, kind, px):
        return font(kind, px * self.S)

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
        self.endcard = last_word(len(SECS) - 1) + 1.2       # the closing title, after the last line has had a moment
        self.reading_at = self.endcard + 3.0
        self.sfx = []                 # times of picture landings, for foley
        # chapter cards (soft): for a chapter that ends at E (last word) and a next chapter that starts at S —
        #   E → E+hold · then a dissolve into the dimmed background as the card comes up (config.yaml → cards) ·
        #   card holds while the collage rebuilds underneath · from S−out_before the card dissolves · new chapter from S−0.3
        self.chapters = []
        for i in range(1, len(SECS)):
            E, S_ = last_word(i - 1), SECS[i]["start"]
            self.chapters.append({"sid": SECS[i]["id"], "prev": SECS[i - 1]["id"], "E": E, "S": S_,
                                  "full": E + CARD_FULL, "num": ROMAN[SECS[i]["id"]], "title": SECS[i]["title"]})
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
        elif kind == "v8":                                  # the draft 8 hero pictures, reused in draft 9 (assets/v8, licences in assets/v8/credits.json)
            hits = [p for p in sorted((ROOT / "assets" / "v8").glob(f"{val}.*")) if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
            if not hits:
                MISSING.add(val)
                self._img[src] = (None, True)
                return self._img[src]
            im = Image.open(hits[0])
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
        for word in smart(title).split():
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
    def label_img(self, title, sub=None, maxw=None, scale=1.0):
        """Obsidian stamp with a crimson edge: the name in bold capitals, and who / what / when underneath.
        Both lines take *italic* markup (titles of works) and get typographic quotes."""
        S = self.S
        key = ("label", title, sub, maxw, scale)
        if key in self._img:
            return self._img[key]
        pt, ps = 25 * S * scale, 22 * S * scale
        f_title = lambda s: font("bi" if "i" in s else "b", pt)          # noqa: E731
        f_sub = lambda s: font("i" if "i" in s else "r", ps)             # noqa: E731
        pad_x, pad_y = int(16 * S * scale), int(9 * S * scale)
        limit = (maxw or 10 ** 6) - 2 * pad_x
        sub_col = tuple(int(c * 0.72) for c in self.C["label_ink"])
        upper = re.sub(r"[^*]+", lambda m: m.group(0).upper(), title or "")
        rows = []
        if title:
            toks = tokens(upper)
            rows += [(r, f_title, pt, self.C["label_ink"]) for r in (wrap_balanced(toks, f_title, limit) if row_width(toks, f_title) > limit else [toks])]
        if sub:
            toks = tokens(sub)
            rows += [(r, f_sub, ps, sub_col) for r in (wrap_balanced(toks, f_sub, limit) if row_width(toks, f_sub) > limit else [toks])]
        w = int(max(row_width(r, fm) for r, fm, _, _ in rows) + 2 * pad_x)
        h = int(pad_y * 2 + sum(px * 1.2 for _, _, px, _ in rows))
        im = Image.new("RGBA", (w, h), self.C["label_bg"] + (248,))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, max(2, int(4 * S)), h], fill=self.C["accent"] + (255,))
        y = pad_y
        for r, fm, px, col in rows:
            draw_tokens(d, pad_x, y + px * 0.62, r, fm, col + (255,))
            y += px * 1.2
        self._img[key] = im
        return im

    def chip_img(self, text, style="paper", px=34):
        """A stamp: paper-white with black ink, or crimson with white bold ink. Takes *italic* markup."""
        S = self.S
        key = ("chip", text, style, px)
        if key in self._img:
            return self._img[key]
        acc = style == "accent"
        fm = lambda s: font(("bi" if acc else "i") if "i" in s else ("b" if acc else "r"), px * S)   # noqa: E731
        toks = tokens(text)
        pad = int(20 * S)
        h = int(px * S * 1.55)
        bg = self.C["accent"] if acc else self.C["strip"]
        ink = self.C["strip"] if acc else self.C["ink"]
        im = Image.new("RGBA", (int(row_width(toks, fm) + 2 * pad), h), bg + (255,))
        draw_tokens(ImageDraw.Draw(im), pad, h * 0.52, toks, fm, ink + (255,))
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
        # the film opens on a full wall; under each chapter card six large pieces of the new chapter slide in, one by one,
        # over the old wall (the collage is never cleared, so nothing resets or jumps)
        starts = [(0.05, SECS[0]["id"], 0.06, 0.16)] + [(ch["E"] + CARD_FULL + 0.1, ch["sid"], 0.3, 0.5) for ch in self.chapters]
        for st, sid, step, dur in starts:
            themes = c["section_themes"].get(sid, [])
            cands = [k for th in themes for k in BY_THEME.get(th, [])] or list(POOL)
            for j in range(6):
                ev = {"t": st + step * j, "id": rng.choice(cands), "seed": rng.randint(0, 10 ** 9), "w": rng.uniform(420, 760) * S,
                      "rot": 0.0, "cut": "rect",
                      "x": (j % 3) / 2 * 0.9 + 0.05, "y": (j / 6) * 0.95, "dur": dur}
                d = {"l": ev["x"], "r": 1 - ev["x"], "t": ev["y"], "b": 1 - ev["y"]}
                ev["edge"] = min(d, key=d.get)
                events.append(ev)
        events.sort(key=lambda e: e["t"])
        self.events = events

    def make_piece(self, ev):
        if "img" in ev:
            return ev["img"]
        rng = random.Random(ev["seed"])
        src = Image.open(ROOT / POOL[ev["id"]]["local"]).convert("RGB")
        src.thumbnail((1200, 1200))
        sw, sh = src.size
        # a crop the grade would turn mostly black reads as a hole in the wall: try a few crops and keep the first that
        # is mostly picture (the first try is the crop earlier drafts used, so bright pictures are cut as before)
        q = 8
        black = (np.asarray(src.convert("L").resize((max(1, sw // q), max(1, sh // q))), np.float32) - 115.0) * 1.45 + 100.0 < 12.0
        best = None
        for _ in range(8):
            area, asp = rng.uniform(0.4, 1.0), rng.uniform(0.6, 1.6)
            cw = min(sw, int(math.sqrt(area * sw * sh * asp)))
            ch = min(sh, int(cw / asp))
            x0, y0 = rng.randint(0, max(0, sw - cw)), rng.randint(0, max(0, sh - ch))
            frac = float(black[y0 // q:(y0 + ch) // q + 1, x0 // q:(x0 + cw) // q + 1].mean())
            if best is None or frac < best[0]:
                best = (frac, cw, ch, x0, y0)
            if frac < 0.4:
                break
        _, cw, ch, x0, y0 = best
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

    def canvas_at(self, t):
        """The wall of landed pieces at time t. It is built once from the start of the film and only ever added to."""
        c = self._canvas
        if c is None or t < c["t"]:
            c = {"t": 0.0, "img": Image.new("RGBA", (self.W, self.H), self.C["background"] + (255,)), "i": 0}
        while c["i"] < len(self.events):
            ev = self.events[c["i"]]
            if ev["t"] + ev["dur"] > t:
                break
            im = self.make_piece(ev)
            x, y = self.piece_xy(ev, ev["t"] + ev["dur"] + 1)
            self.paste(c["img"], im, x, y)
            ev.pop("img", None)                           # landed for good: free the memory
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
            im = self.make_piece(ev)
            x, y = self.piece_xy(ev, t)
            self.paste(frame, im, x, y)
        return frame

    # ── chapter-change timeline ─────────────────────────────
    def chapter_window(self, t):
        """The chapter change under way at t (from the last word of one chapter to the first word of the next)."""
        for ch in self.chapters:
            if ch["E"] <= t < ch["S"]:
                return ch
        return None

    @staticmethod
    def fg_old(ch, t):
        """How much of the ending chapter (stage, text, tag) is still visible: hold, then a one-second dissolve."""
        return 1 - ease((t - (ch["E"] + CARD_HOLD)) / CARD_DISSOLVE)

    def dim_k(self, t):
        """How far the background is dimmed for a chapter card (never to black)."""
        ch = self.chapter_window(t)
        if ch is None:
            return 0.0
        up = ease((t - (ch["E"] + CARD_HOLD)) / CARD_DISSOLVE)
        down = ease((t - (ch["S"] - CARD_OUT)) / (CARD_OUT_LEN + 0.1))
        return up * (1 - down)

    def sid_f(self, t):
        """The chapter as a smooth number, for the background tint: it glides to the next value while the card holds."""
        v = float(SECS[0]["id"])
        for ch in self.chapters:
            a, b = ch["E"] + CARD_FULL, ch["S"] - CARD_OUT
            v += (ch["sid"] - ch["prev"]) * ease((t - a) / max(0.5, b - a))
        return v

    def vignette(self, s):
        if s not in self._vig:
            yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
            r = np.sqrt(((xx - self.W / 2) / (self.W / 2)) ** 2 + ((yy - self.H * 0.45) / (self.H / 2)) ** 2)
            self._vig[s] = (1 - s * np.clip(r - 0.35, 0, 1) ** 1.4)[..., None]
        return self._vig[s]

    def background(self, t):
        """Crushed-black monochrome collage with one slow, continuous breathing drift across the whole film (no resets),
        fine grain and a stage scrim. Under a chapter card it dims (to about half, never to black) and its tint glides."""
        img = self.collage_frame(t)
        z = 1.035 + 0.012 * math.sin(2 * math.pi * t / 47.0)
        cw, chh = self.W / z, self.H / z
        x0 = (self.W - cw) / 2 + 0.006 * self.W * math.sin(2 * math.pi * t / 61.0)
        y0 = (self.H - chh) * 0.45 + 0.005 * self.H * math.sin(2 * math.pi * t / 53.0 + 1.0)
        img = img.resize((self.W, self.H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + chh))
        a = np.asarray(img.convert("RGB"), np.float32)
        lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
        lum = np.clip((lum - 115.0) * 1.45 + 100.0, 0.0, 255.0)
        sid = self.sid_f(t)
        tint = np.array([1.02 + 0.012 * sid, 0.99, 1.04 - 0.012 * sid], np.float32)
        a = lum[..., None] * tint
        dim = CFG["collage"]["dim"] * (0.95 + 0.02 * sid) * (1 - 0.5 * self.dim_k(t))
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
        """One whole sentence on screen at a time, as a block of paper strips at the top of the text band.

        Lines break for balance (no one-word last row). The whole sentence appears as it starts; rows the voice has not
        reached yet sit at 40% and brighten when their first word is spoken (word alignment). The finished sentence holds
        through the pause and hands over to the next with a short rise and fade; a chapter's last sentence stays until the
        chapter card has dissolved it, and the film's last sentence until the closing title covers it."""
        tc, L = CFG["text"], CFG["layout"]
        S = self.S
        px = tc["size_px"] * S
        self.px = px
        pad = tc["pad_x_px"] * S
        self.strip_h = int(tc["strip_h_em"] * px)
        self.strip_gap = tc["gap_px"] * S
        maxw = (self.sx1 - self.sx0) - 2 * pad
        self.col_top = L["text_y"][0] * S
        band = (L["text_y"][1] - L["text_y"][0]) * S
        self.blocks = []
        self.text_report = []
        for si, s in enumerate(SECS):
            n = len(s["lines"])
            for li, ln in enumerate(s["lines"]):
                toks = tokens(ln["text"])
                size = px
                rows = wrap_balanced(toks, body_fonts(size), maxw)
                while (len(rows) > 5 or len(rows) * (self.strip_h + self.strip_gap) > band) and size > 30 * S:
                    size *= 0.95
                    rows = wrap_balanced(toks, body_fonts(size), maxw)
                times = self.row_times(s["id"], li + 1, toks, rows, ln)
                nxt = s["lines"][li + 1]["start"] if li + 1 < n else None
                if nxt is not None:
                    t_out = max(ln["end"] + 0.05, nxt - 0.48)
                elif si + 1 < len(SECS):
                    t_out = last_word(si) + CARD_FULL + 0.1          # gone under the card (the dissolve hides it first)
                else:
                    t_out = self.endcard + 1.0                       # under the closing title
                # handover: the finished sentence rises away (0.16 s) just before the next one rises in (0.24 s), so the two
                # never share the band
                self.blocks.append({"sec": s["id"], "line": li + 1, "t_in": ln["start"] - 0.32, "t_out": t_out,
                                    "rows": [self.render_strip(r, self.strip_h, size) for r in rows], "times": times})
                self.text_report.append((s["id"], li + 1, [" ".join(w.replace("\x00", "") for w, _ in r) for r in rows]))

    def row_times(self, sid, lid, toks, rows, ln):
        """When the voice reaches the first word of each row (from words.json; interpolated where a word wasn't matched)."""
        rec = next((r for r in WORDS if r["sec"] == sid and r["line"] == lid), None)
        script = [bare(w) for w, _ in toks]
        known = {}
        if rec and rec["words"]:
            heard = [bare(w["w"]) for w in rec["words"]]
            sm = difflib.SequenceMatcher(None, script, heard, autojunk=False)
            for a_, b_, size in sm.get_matching_blocks():
                for k in range(size):
                    known[a_ + k] = rec["words"][b_ + k]["s"]
        chars = [0]
        for w, _ in toks:
            chars.append(chars[-1] + len(w) + 1)
        anchors = [(-1, ln["start"], 0)] + [(i, known[i], chars[i]) for i in sorted(known)] + [(len(toks), ln["end"], chars[-1])]

        def at(i):
            if i in known:
                return known[i]
            lo = max((a_ for a_ in anchors if a_[0] < i), key=lambda a_: a_[0])
            hi = min((a_ for a_ in anchors if a_[0] > i), key=lambda a_: a_[0])
            c0, c1 = (0 if lo[0] < 0 else lo[2]), hi[2]
            return lo[1] + (hi[1] - lo[1]) * (chars[i] - c0) / max(1, c1 - c0)
        out, i = [], 0
        for r in rows:
            out.append(at(i) - 0.08)
            i += len(r)
        return out

    def render_strip(self, row, strip_h, px=None):
        px = px or self.px
        pad = int(CFG["text"]["pad_x_px"] * self.S)
        tw = text_width(row, px)
        im = Image.new("RGBA", (int(tw + 2 * pad), strip_h), self.C["strip"] + (255,))
        draw_row(ImageDraw.Draw(im), pad, strip_h * 0.52, row, px, self.C["ink"] + (255,))
        return im

    def draw_text(self, frame, t, only=None):
        S = self.S
        for b in self.blocks:
            if (only is not None and b["sec"] != only) or t < b["t_in"] or t >= b["t_out"] + 0.16:
                continue
            k_in = ease_out((t - b["t_in"]) / 0.24, 3)
            k_out = ease((t - b["t_out"]) / 0.16)
            a = k_in * (1 - k_out)
            if a <= 0.003:
                continue
            y = self.col_top + (1 - k_in) * 16 * S - k_out * 20 * S
            for j, (im, tr) in enumerate(zip(b["rows"], b["times"])):
                ra = 1.0 if j == 0 else 0.4 + 0.6 * ease((t - tr) / 0.16)
                self.paste(frame, im, self.sx0, y, a * ra)
                y += im.height + self.strip_gap

    # ── header tags ─────────────────────────────────────────
    def tag_img(self, text, bold=False, px_override=None):
        px = (px_override or 30) * self.S
        fm = lambda s: font(("bi" if bold else "i") if "i" in s else ("b" if bold else "r"), px)   # noqa: E731
        toks = tokens(text)
        h = int(60 * self.S)
        pad = int(28 * self.S)
        im = Image.new("RGBA", (int(row_width(toks, fm) + 2 * pad), h), self.C["strip"] + (255,))
        draw_tokens(ImageDraw.Draw(im), pad, h * 0.53, toks, fm, self.C["ink"] + (255,))
        return im

    def build_tags(self):
        """The header tag of each chapter is its Title Case title, exactly as on the chapter card: "II · What Heroes Share"."""
        name = (CFG.get("series_name") or "").strip()
        self.tag_series = self.tag_img(name, bold=True) if name else None
        max_total = self.sx1 - 60 * self.S
        base_x = (self.tag_series.width + 16 * self.S) if self.tag_series else 0
        avail = max(120 * self.S, max_total - base_x)
        self.tag_secs = {}
        for s in SECS:
            px = 30
            label = f"{ROMAN[s['id']]} · {s['title']}"
            im = self.tag_img(label, px_override=px)
            while im.width > avail and px > 18:
                px -= 2
                im = self.tag_img(label, px_override=px)
            self.tag_secs[s["id"]] = im

    def draw_tags(self, frame, t, sid=None):
        if t < self.title_end or t >= self.endcard + 1.0:
            return
        y = 230 * self.S
        k0 = ease((t - self.title_end) / 0.5)
        x_sec = 60 * self.S
        if self.tag_series is not None:
            self.paste(frame, self.tag_series, 60 * self.S, y, k0)
            x_sec += self.tag_series.width + 16 * self.S
        sid = section_at(t) if sid is None else sid
        im = self.tag_secs[sid]
        ch = next((c for c in self.chapters if c["sid"] == sid), None)
        st = (ch["S"] - 0.3) if ch else self.title_end                 # arrives with the chapter's first picture
        k = ease_out((t - st) / 0.4, 4)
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
        tc = CFG.get("title_card", {})
        bg, _ = self.src_image(tc.get("background", "file:assets/public_domain/flood_tablet.jpg"))
        bg = ImageOps.fit(bg.convert("RGB"), (self.W, self.H), Image.LANCZOS, centering=tuple(tc.get("focus", (0.5, 0.5))))
        bg = ImageEnhance.Brightness(ImageOps.grayscale(bg).convert("RGB")).enhance(tc.get("brightness", 0.22))
        self.title_bg = bg.convert("RGBA")
        self.title_faces = [{"src": s} for s in tc.get("faces", [])]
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
        books = [tuple(b) for b in CFG["further_reading"]]
        y = 440 * S
        for title, by in books:
            d.text((cx, y), title, font=font("ti", 46 * S), fill=self.C["label_ink"] + (255,), anchor="mm")
            d.text((cx, y + 44 * S), by, font=font("r", 25 * S), fill=tuple(int(c * 0.7) for c in self.C["label_ink"]) + (255,), anchor="mm")
            y += 122 * S
        self.reading_card = rd
        # chapter cards: the numeral and the Title Case title as separate layers, so each can arrive in its own time
        self.chapter_imgs = {}
        ft_map = lambda s: font("t", 104 * S)                           # noqa: E731
        for chp in self.chapters:
            num = Image.new("RGBA", (int(300 * S), int(130 * S)), (0, 0, 0, 0))
            ImageDraw.Draw(num).text((150 * S, 65 * S), chp["num"], font=font("t", 76 * S), fill=self.C["accent"] + (255,), anchor="mm")
            toks = tokens(chp["title"])
            rows = wrap_balanced(toks, ft_map, 820 * S) if row_width(toks, ft_map) > 820 * S else [toks]
            lh = 104 * S * 1.05
            title = Image.new("RGBA", (self.W, int(lh * len(rows) + 40 * S)), (0, 0, 0, 0))
            d = ImageDraw.Draw(title)
            for i, r in enumerate(rows):
                draw_tokens(d, cx - row_width(r, ft_map) / 2, 20 * S + lh * (i + 0.5), r, ft_map, self.C["label_ink"] + (255,))
            self.chapter_imgs[chp["sid"]] = {"num": num, "title": title}

    def draw_title(self, frame, t, alpha):
        S = self.S
        self.paste(frame, self.title_bg, 0, 0, alpha)
        k = ease_out(t / 0.9, 3)
        self.paste(frame, self.title_img, self.scx - self.title_img.width / 2, 470 * S + (1 - k) * 30 * S, alpha * k)
        # five faces, one after another: the same figure in different people
        n = len(self.title_faces)
        if not n:
            return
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
        # actually appears, and the two cross over. The last scene of a chapter holds until the chapter card has dissolved it.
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
                last["t1"] = max(last["t1"], last_word(sec_no - 1) + CARD_FULL + 0.3)   # dissolved by the chapter card

    @staticmethod
    def first_visible(it):
        """When a scene first shows something: its first picture or stamp, else its start."""
        ts = [x["t"] for x in it.get("items", []) if "t" in x]
        if it["kind"] == "quote" and it.get("at_text"):          # a quote card shows nothing until its words arrive
            return T(it["at_text"])
        if it["kind"] == "list" and it.get("title_at"):
            return min([T(it["title_at"])] + ts)
        if it["kind"] in ("cards", "list", "spotlight", "split", "slats", "pinboard", "aperture", "triptych", "salon", "redraw", "lineup", "reveal", "fullbleed") and ts:
            return min(ts) - (0.35 if it["kind"] == "list" else 0.0)
        if it["kind"] == "cards" and it.get("correction"):
            c = it["correction"]
            return T(c["wrong_at"]) if c.get("wrong_at") else it["t0"] + 0.3
        return it["t0"]

    def life(self, t, t0, t1, din=0.32, dout=0.24):
        """Unhurried entry (rise and fade in) and exit."""
        ui = ease_out((t - t0) / din, 3)
        uo = ease((t - (t1 - dout)) / dout)
        return clamp((t - t0) / max(0.05, din * 0.7)) * (1 - uo), ui, uo

    def draw_stage(self, frame, t, only=None):
        for it in self.items:
            if (only is None or it["sec"] == only) and it["t0"] - 0.05 <= t < it["t1"]:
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
        side = bool(chips) and len(placed) == 1 and placed[0][1].width < 0.56 * (self.sx1 - self.sx0)
        if chips and len(placed) == 1 and not side:      # one wide picture: room under it for the chips
            placed = self.layout_row(it, max(reserve, 80 * S * (1 + (len(chips) > 2))))
        if side:                                         # one narrow picture: chips in a column beside it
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
            if side:                                     # column to the right of the single picture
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
            ka, kui, _ = self.life(t, T(c["wrong_at"]) if c.get("wrong_at") else it["t0"] + 0.3, it["t1"], din=0.35)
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

    def big_stamp(self, text, px=150):
        key = ("bigstamp", text, px)
        if key not in self._img:
            S = self.S
            f = font("t", px * S)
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
        """A family tree on a paper panel: one ancestor at the root, N living lineages at the tips. Each tip is named when
        it is spoken; the shared solution then lands on every tip, with a picture of each lineage above it."""
        S = self.S
        bw, bh = self.sx1 - self.sx0, self.sy1 - self.sy0 - 10 * S
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        n = len(it["tips"])
        root, split = (0.5, 0.87), (0.5, 0.80)      # a low, compact tree leaves room for large pictures at the tips
        span = 0.5 if n == 2 else 0.66
        tips = [(0.5 - span / 2 + span * i / max(1, n - 1), 0.66) for i in range(n)]
        kinks = [(split[0] + (tx - split[0]) * 0.45, 0.735) for tx, _ in tips]
        prog = clamp((t - it["t0"] - 0.3) / 2.0)
        panel = Image.new("RGBA", (int(bw), int(bh)), self.C["strip"] + (255,))
        d = BlendDraw(panel)
        ink = self.C["ink"]

        def seg(p_, q, k):
            if k > 0:
                d.line([(p_[0] * bw, p_[1] * bh), ((p_[0] + (q[0] - p_[0]) * k) * bw, (p_[1] + (q[1] - p_[1]) * k) * bh)], fill=ink + (255,), width=int(6 * S))
        seg(root, split, clamp(prog / 0.25))
        for tip, kink in zip(tips, kinks):
            k = clamp((prog - 0.25) / 0.75)
            seg(split, kink, clamp(k / 0.5))
            seg(kink, tip, clamp((k - 0.5) / 0.5))
        r0 = 9 * S
        d.ellipse([root[0] * bw - r0, root[1] * bh - r0, root[0] * bw + r0, root[1] * bh + r0], fill=ink + (255,))
        # the ancestor, under the root
        kr = ease((t - T(it["root_at"])) / 0.4) if it.get("root_at") else clamp(prog / 0.25)
        if kr > 0:
            fm = lambda s: font("i", 29 * S)                             # noqa: E731
            toks = tokens(it["root"])
            rows = wrap_balanced(toks, fm, bw - 50 * S) if row_width(toks, fm) > bw - 50 * S else [toks]
            yy = root[1] * bh + 30 * S
            for r in rows:
                draw_tokens(d, root[0] * bw - row_width(r, fm) / 2, yy, r, fm, ink + (int(255 * kr),))
                yy += 29 * S * 1.3
        # the living lineages: name, picture (with a short note of what it is), and the shared solution
        ft = font("r", 36 * S)
        tsol = T(it["solution_at"])
        imgs, subs = it.get("tip_imgs") or [], it.get("tip_subs") or []
        chips = []
        for i, (tip, name) in enumerate(zip(tips, it["tips"])):
            X, Y = tip[0] * bw, tip[1] * bh
            tn = T(it["tip_at"][i]) if it.get("tip_at") else it["t0"] + 2.2
            kn = ease((t - tn) / 0.35) * clamp((prog - 0.6) / 0.4)
            if kn > 0:
                d.text((X, Y - 14 * S), smart(name), font=ft, fill=ink + (int(255 * kn),), anchor="md")
            kp, kpui, _ = self.life(t, tsol, it["t1"], din=0.4)
            if i < len(imgs) and kp > 0:
                pic = self.picture(imgs[i], 360 * S, Y - 92 * S - 34 * S)
                if pic is not None:
                    im = pic[0]
                    top = Y - 92 * S - im.height
                    self.paste(panel, im, X - im.width / 2, top + (1 - kpui) * 16 * S, kp)
                    d.line([(X - im.width / 2, top), (X + im.width / 2, top), (X + im.width / 2, top + im.height),
                            (X - im.width / 2, top + im.height), (X - im.width / 2, top)], fill=ink + (int(200 * kp),), width=max(1, int(2 * S)))
                    if i < len(subs):
                        d.text((X, Y - 58 * S), smart(subs[i]), font=font("i", 25 * S), fill=ink + (int(230 * kp),), anchor="md")
                    chips.append((X, top, i))
            elif i >= len(imgs):
                chips.append((X, Y - 70 * S, i))
        self.paste(frame, panel, self.sx0, self.sy0 + (1 - ui) * 40 * S, a)
        for X, top, i in chips:
            ka, kui, _ = self.life(t, tsol + 0.15 + 0.18 * i, it["t1"], din=0.3)
            ch = self.chip_img(it["solution"], "accent", px=32)
            self.paste(frame, ch, self.sx0 + X - ch.width / 2, self.sy0 + top - ch.height * 0.55 + (1 - kui) * 12 * S, ka * a)

    FACES_V7 = ["file:assets/public_domain/gilgamesh.jpg", "pool:aic_862", "hero:link_botw", "file:assets/v4/achilles.jpg", "pool:wellcome_shcnbaq7",
             "still:nausicaa", "pool:cma_170811", "hero:aragorn", "file:assets/public_domain/heracles.jpg", "pool:aic_29230", "hero:frodo",
             "file:assets/v6/knight_manesse.jpg", "pool:aic_11", "hero:master_chief", "pool:wellcome_jbmrvh53", "hero:sam", "pool:cma_153683",
             "still:nausicaa_study", "pool:wellcome_mvexkxsk", "hero:link", "pool:cma_98348", "hero:goku",
             "pool:wellcome_rp6na57s", "still:link_oot", "pool:cma_140084", "file:assets/public_domain/odysseus.jpg",
             "file:assets/v6/knight_manesse.jpg"]

    def faces(self):
        """The heroes for the face wall: every v8 picture shown on the stage (in scene order), then the grid's extras."""
        if not hasattr(self, "_faces"):
            seen = []
            for sc in SCENES:
                for x in sc.get("items", []):
                    if str(x.get("src", "")).startswith("v8:") and x["src"] not in seen and not x.get("no_wall"):
                        seen.append(x["src"])
                if sc["kind"] == "grid":
                    seen += [s for s in sc.get("extra", []) if s not in seen]
            seen += [s for s in CFG.get("title_card", {}).get("faces", []) if s not in seen]
            self._faces = seen
        return self._faces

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
        pool_srcs = list(self.faces())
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
        if it.get("chips"):                              # stamps stacked over the lower half of the grid, one per idea
            chips = [(c, self.chip_img(c["text"], c.get("style", "paper"), px=34)) for c in it["chips"]]
            y = self.sy1 - 16 * S - sum(ch.height + 14 * S for _, ch in chips)
            for c, ch in chips:
                ka, kui, _ = self.life(t, T(c["at"]), it["t1"], din=0.3)
                self.paste(frame, ch, self.scx - ch.width / 2, y + (1 - kui) * 14 * S, ka * a)
                y += ch.height + 14 * S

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
        d.text((pad, pad), smart(it.get("title", "")), font=font("t", 46 * S), fill=ink + (255,))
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
                sym = name in (set(it["highlight"]) if it.get("highlight") else self.SYMBOLIC)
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
        for pic, lab in ((bp, None), (pp, ("Karl Popper", "philosopher, *Objective Knowledge*, 1972"))):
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
                rows = split_two(lab, lb) if lb.getlength(lab) > im.width + 40 * S else [lab]
                yy = ybase + px * 0.62
                for r in rows:
                    d.text((X + im.width / 2, yy), smart(r), font=lb, fill=white + (int(230 * al),), anchor="mt")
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
        ft = font("t", 84 * S)                           # an optional term, set large under the heading when it is spoken
        term_h = (ft.size * 1.2 + 34 * S) if it.get("term") else 0
        total = sum(ch.height + 16 * S for _, ch in chips) + (fin.height + 50 * S if fin else 0) + (64 * S if it.get("title") else 0) + term_h
        y = self.sy0 + max(0, ((self.sy1 - self.sy0) - total) / 2)
        if it.get("title"):                              # the heading arrives with the first stamp
            th = T(it["title_at"]) if it.get("title_at") else min(T(c["at"]) for c in it["items"]) - 0.35
            ka = a * ease((t - th) / 0.4)
            BlendDraw(frame).text((self.scx, y + 20 * S), smart(it["title"]).upper(), font=font("b", 30 * S), fill=self.C["accent"] + (int(255 * ka),), anchor="mm")
            y += 64 * S
        if it.get("term"):
            kt, ktui, _ = self.life(t, T(it["term_at"]) if it.get("term_at") else it["t0"], it["t1"], din=0.5)
            al = a * kt
            d = BlendDraw(frame)
            d.text((self.scx, y + ft.size * 0.5 + (1 - ktui) * 14 * S), smart(it["term"]), font=ft, fill=self.C["label_ink"] + (int(255 * al),), anchor="mm")
            y += ft.size * 1.2
            d.line([(self.scx - 50 * S, y), (self.scx + 50 * S, y)], fill=self.C["accent"] + (int(255 * al),), width=max(1, int(3 * S)))
            y += 34 * S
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
        """A sentence set large between crimson quotation marks (the opening one hangs in the margin), with its source
        underneath, the title of the work in italics."""
        S = self.S
        a, ui, uo = self.life(t, it["t0"], it["t1"])
        f = font("ti", 74 * S)
        fm = lambda s: f                                                 # noqa: E731
        key = ("quote", it["text"])
        if key not in self._img:
            toks = tokens(it["text"])
            self._img[key] = wrap_balanced(toks, fm, 760 * S) if row_width(toks, fm) > 760 * S else [toks]
        rows = self._img[key]
        tq = T(it["at_text"])
        kq, kqui, _ = self.life(t, tq, it["t1"], din=0.7)
        al = a * kq
        if al <= 0.003:
            return
        lh = f.size * 1.2
        by_rows = []
        fb = lambda s: font("i" if "i" in s else "r", 27 * S)           # noqa: E731
        if it.get("by"):
            toks = tokens(it["by"])
            by_rows = wrap_balanced(toks, fb, 800 * S) if row_width(toks, fb) > 800 * S else [toks]
        block_h = lh * len(rows) + (40 * S + 27 * S * 1.35 * len(by_rows) if by_rows else 0)
        y = self.sy0 + ((self.sy1 - self.sy0) - block_h) / 2 + (1 - kqui) * 18 * S
        d = BlendDraw(frame)
        red, white = self.C["accent"], self.C["label_ink"]
        for i, r in enumerate(rows):
            wr = row_width(r, fm)
            x = self.scx - wr / 2
            ym = y + lh * (i + 0.5)
            if i == 0:
                d.text((x - 4 * S, ym), "“", font=f, fill=red + (int(255 * al),), anchor="rm")
            draw_tokens(d, x, ym, r, fm, white + (int(255 * al),))
            if i == len(rows) - 1:
                d.text((x + wr + 2 * S, ym), "”", font=f, fill=red + (int(255 * al),), anchor="lm")
        if by_rows:
            ka = a * ease((t - (tq + 0.8)) / 0.6)
            yy = y + lh * len(rows) + 40 * S
            gray = tuple(int(c * 0.78) for c in white)
            for r in by_rows:
                draw_tokens(d, self.scx - row_width(r, fb) / 2, yy, r, fb, gray + (int(255 * ka),))
                yy += 27 * S * 1.35

    # ── chapter cards ───────────────────────────────────────
    def draw_card(self, frame, t, ch):
        """The card over the dimmed, still-moving background: the numeral fades in, the hairline draws, the title rises in;
        all of it dissolves again in the second before the next chapter's first words."""
        S = self.S
        E, S_ = ch["E"], ch["S"]
        o = 1 - ease((t - (S_ - CARD_OUT)) / CARD_OUT_LEN)
        if o <= 0.003:
            return
        imgs = self.chapter_imgs[ch["sid"]]
        drift = (0.5 - (t - E) / max(1.0, S_ - E)) * 12 * S          # a slow upward drift for the whole card
        top = 640 * S + drift
        kn = ease((t - (E + CARD_HOLD + 0.4)) / 0.5) * o
        if kn > 0.003:
            self.paste(frame, imgs["num"], self.scx - imgs["num"].width / 2, top + 5 * S, kn)
        kl = ease_out((t - (E + CARD_HOLD + 0.52)) / 0.5, 3)
        if kl > 0.003:
            half = 60 * S * kl
            BlendDraw(frame).line([(self.scx - half, top + 140 * S), (self.scx + half, top + 140 * S)],
                                  fill=self.C["accent"] + (int(255 * o),), width=max(1, int(3 * S)))
        kt = ease_out((t - (E + CARD_HOLD + 0.65)) / 0.6, 3)
        if kt > 0.003:
            lh = 104 * S * 1.05
            self.paste(frame, imgs["title"], 0, top + 240 * S - (20 * S + lh / 2) + (1 - kt) * 22 * S, kt * o)

    def draw_fg(self, frame, t, sid):
        """Stage, narration text and header tag (of chapter `sid` only, or of whatever is current when sid is None)."""
        self.draw_stage(frame, t, only=sid)
        self.draw_text(frame, t, only=sid)
        self.draw_tags(frame, t, sid=sid)

    # ── frame ───────────────────────────────────────────────
    def frame(self, t):
        if t >= self.reading_at + 0.6:                   # further reading, then fade to black
            out = self.reading_card.copy()
            k = clamp((DUR - 0.8 - t) / 0.8) if t > DUR - 0.8 else 1.0
            if k < 1:
                out = Image.blend(Image.new("RGBA", out.size, (0, 0, 0, 255)), out, k)
            return np.asarray(out.convert("RGB"))
        if t >= self.endcard + 1.0:
            out = self.end_card.copy()
            if t >= self.reading_at:
                out.alpha_composite(self.reading_card.copy() if t >= self.reading_at + 0.6 else Image.blend(Image.new("RGBA", out.size, (0, 0, 0, 0)), self.reading_card, ease((t - self.reading_at) / 0.6)))
            return np.asarray(out.convert("RGB"))
        frame = self.background(t)
        if t < self.title_end + 0.7:
            k_in = ease(t / 0.8)
            self.draw_title(frame, t, (1 - ease((t - self.title_end) / 0.7)) * k_in)
            if k_in < 1:
                frame = Image.blend(Image.new("RGBA", frame.size, (0, 0, 0, 255)), frame, k_in)
        ch = self.chapter_window(t)
        if ch is None:
            self.draw_fg(frame, t, None)
        else:
            fo = self.fg_old(ch, t)                       # the ending chapter dissolves (on its own layer)
            if fo > 0.997:
                self.draw_fg(frame, t, ch["prev"])
            elif fo > 0.003:
                layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
                self.draw_fg(layer, t, ch["prev"])
                layer.putalpha(layer.getchannel("A").point(lambda v: int(v * fo + 0.5)))
                frame.alpha_composite(layer)
            self.draw_card(frame, t, ch)
            self.draw_fg(frame, t, ch["sid"])            # the new chapter's first picture, tag and words (from S−0.3)
        if t >= self.endcard:
            self.paste(frame, self.end_card, 0, 0, ease((t - self.endcard) / 1.0))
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
    """Voice + score + chapter-card sound → one 48 kHz stereo track at the loudness target.

    The score is ducked under the voice with a smooth gain curve (no level steps at line edges): it starts to dip 0.3 s
    before a line, stays down through short gaps, and rises again over about half a second once a pause opens up. The
    chapter-card sound is mixed after the ducking, so it is never pulled down. Loudness is set in two passes (measure,
    then a linear gain with a true-peak limit), so the whole film sits at the target without any pumping."""
    import soundfile as sf
    vo_user = ROOT / "assets" / "voiceover_draft9.wav"
    vo = vo_user if vo_user.exists() else D4 / "build" / "vo.wav"
    music_user = ROOT / CFG["music"]["file"]
    sound = D4 / "build" / "sound_bed.wav"
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_sound_v9.py")] + ([str(music_user)] if music_user.exists() else []), check=True)
    m = CFG["music"]
    bed, sr = sf.read(sound, dtype="float32", always_2d=True)
    # duck: 1 while the voice is (about to be) speaking, merged across short gaps, then smoothed with a Hann kernel
    rate = 100                                               # control rate (Hz)
    n = int(len(bed) / sr * rate) + 2
    on = np.zeros(n, np.float32)
    for s_ in SECS:
        for ln in s_["lines"]:
            on[max(0, int((ln["start"] - 0.3) * rate)): int((ln["end"] + 0.6) * rate)] = 1.0
    ker = np.hanning(int(0.5 * rate) + 1).astype(np.float32)
    ker /= ker.sum()
    sm = np.convolve(on, ker, mode="same")
    duck = 10 ** (-m["duck_db"] / 20)
    gain = 1.0 - (1.0 - duck) * np.interp(np.arange(len(bed)) / sr, np.arange(n) / rate, sm)
    ducked = D4 / "build" / "sound_bed_ducked.wav"
    sf.write(ducked, (bed * gain[:, None].astype(np.float32)), sr)
    L = CFG["loudness"]
    trans = D4 / "build" / "transitions.wav"
    # the voice: a gentle compressor, a lookahead limiter set relative to its own loudness, then make-up gain that puts it
    # back at its original loudness, so the score sits exactly as loud under it as before (only the peaks are tamed)
    vin = ["-i", str(vo)]
    i_raw, _ = _loudness(vin, "[0:a]aresample=48000")
    comp = "acompressor=threshold=-22dB:ratio=2:attack=5:release=120:knee=6"
    i_c, p_c = _loudness(vin, f"[0:a]aresample=48000,{comp}")
    # peaks 15 dB above the (mono) voice's loudness; doubled to stereo that is 12 dB, which lets the final gain be linear
    lim = min(1.0, max(0.0625, 10 ** ((i_c + 15.0) / 20)))
    vchain = f"aresample=48000,{comp},alimiter=limit={lim:.4f}:attack=5:release=80:level=false:latency=true"
    i_l, _ = _loudness(vin, f"[0:a]{vchain}")
    vchain += f",volume={i_raw - i_l:.2f}dB"
    ins = ["-i", str(vo), "-i", str(ducked), "-i", str(trans)]
    pre = (f"[1:a]aresample=48000[bed];[2:a]aresample=48000[tr];"
           f"[0:a]{vchain},pan=stereo|c0=c0|c1=c0,apad[v];[v][bed][tr]amix=inputs=3:duration=longest:normalize=0,"
           f"atrim=0:{DUR}")
    # a safety limiter on the sum (where the chapter-card sound meets the voice), 12.8 dB above the mix's loudness
    i_m, _ = _loudness(ins, pre)
    pre += f",alimiter=limit={min(1.0, max(0.0625, 10 ** ((i_m + 12.8) / 20))):.4f}:attack=5:release=100:level=false:latency=true"
    target = f"I={L['integrated_lufs']}:TP={L['true_peak_db']}:LRA=11"
    # loudness in two passes: measure, then one linear gain to the target (no gain riding)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + ins + ["-filter_complex", pre + f",loudnorm={target}:print_format=json[a]",
                        "-map", "[a]", "-f", "null", "-"], capture_output=True, text=True, check=True)
    js = json.loads(r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1])
    meas = (f"measured_I={js['input_i']}:measured_TP={js['input_tp']}:measured_LRA={js['input_lra']}:"
            f"measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true")
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-nostats"] + ins + ["-filter_complex", pre + f",loudnorm={target}:{meas}:print_format=json,aresample=48000[a]",
                        "-map", "[a]", "-ar", "48000", str(out_wav)], capture_output=True, text=True, check=True)
    kind = json.loads(r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1]).get("normalization_type")
    print(f"mix: voice {i_raw:.1f} LUFS; compressor → {i_c:.1f} LUFS, peaks {p_c:.1f} dBTP; limiter at {20 * math.log10(lim):.1f} dBFS "
          f"(up to {p_c - 20 * math.log10(lim):.1f} dB off the loudest peaks); make-up {i_raw - i_l:+.1f} dB; mix {i_m:.1f} LUFS; final gain {kind}",
          flush=True)


def _loudness(inputs, fc):
    """(integrated loudness LUFS, true peak dBTP) of a filtergraph's output."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + inputs + ["-filter_complex", fc + ",ebur128=peak=true[a]", "-map", "[a]",
                        "-f", "null", "-"], capture_output=True, text=True, check=True)
    tail = r.stderr[r.stderr.rindex("Summary:"):]
    return (float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail).group(1)), float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail).group(1)))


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
