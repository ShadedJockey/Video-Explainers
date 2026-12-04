"""Draft 8 stage layouts for the hero pictures (mixed into the draft 8 renderer).

Every foreground hero picture in draft 8 is new and appears once, and the layouts vary from beat to beat:
  spotlight  one picture, large, with a slow camera move; it opens from its centre line; label tucked into its corner
  split      two heroes in diagonal halves of one frame, a crimson seam between them, each sliding in on its word
  slats      a picture arrives in vertical slats, each dropping into place a moment after the last; the next arrives over it
  timeline   years on a hairline; the pictures stand on it and the line glides past, so each era reaches the centre
  pinboard   prints with white borders and a slight tilt dropped onto the stage, each on its word
  aperture   a portrait opened through a widening circle and kept in a crimson ring; label and chips beside it
  mappins    an old world map; small portraits drop onto the places their stories come from
  triptych   three tall panels that open like shutters, one after another
  salon      a gallery wall of frames of different sizes, hung one by one; it can dim on a word and light up again
  redraw     one hero redrawn across the centuries: each version slides in over the last, which steps back
  lineup     full-length figures emerging from the dark side by side on a crimson baseline; the row recentres as each joins
  reveal     the camera starts close on a face that fills the stage, then pulls back to the whole portrait beside its label
  fullbleed  one photograph over the whole frame, the collage gone; the narration sits on it and a stamp lands on its word
"""
import math

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x, p=3):
    x = clamp(x)
    return 1 - (1 - x) ** p


class Layouts:
    """Mixin: needs self.S, self.sx0/sx1/sy0/sy1, self.scx, self.C, self.paste, self.src_image, self.label_img,
    self.chip_img, self.big_stamp, self.life, self._img and a time function T (passed in as self.T)."""

    # ── helpers ─────────────────────────────────────────────
    def cover_crop(self, src, w, h, zoom=1.0, focus=(0.5, 0.42), pan=(0.0, 0.0)):
        """The picture cropped to fill w×h, zoomed by `zoom` around `focus` and shifted by `pan` (fractions of the crop)."""
        im, _ = self.src_image(src)
        if im is None:
            return None
        w, h = max(2, int(w)), max(2, int(h))
        iw, ih = im.size
        s = max(w / iw, h / ih) * zoom
        cw, ch = min(iw, w / s), min(ih, h / s)
        cx = clamp(focus[0] * iw + pan[0] * cw, cw / 2, iw - cw / 2)
        cy = clamp(focus[1] * ih + pan[1] * ch, ch / 2, ih - ch / 2)
        return im.resize((w, h), Image.BICUBIC, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))

    def hairline(self, im, alpha=200, width=2):
        d = ImageDraw.Draw(im)
        b = max(1, int(width * self.S))
        d.rectangle([0, 0, im.width - 1, im.height - 1], outline=(245, 245, 245, alpha), width=b)
        return im

    def progress(self, t, t0, t1):
        return clamp((t - t0) / max(1.0, t1 - t0))

    def kb(self, it, x_it, t, w, h, z=(1.0, 1.07)):
        """Ken Burns: zoom and pan across the scene's life."""
        p = self.progress(t, x_it["t"], it["t1"])
        z0, z1 = x_it.get("zoom", z)
        pan = x_it.get("pan", [0, 0, 0, 0])
        return self.cover_crop(x_it["src"], w, h, z0 + (z1 - z0) * ease(p), tuple(x_it.get("focus", (0.5, 0.42))),
                               (pan[0] + (pan[2] - pan[0]) * p, pan[1] + (pan[3] - pan[1]) * p))

    def nat_aspect(self, src, lo=0.7, hi=1.9):
        im, _ = self.src_image(src)
        return clamp(im.width / im.height, lo, hi) if im is not None else 1.3

    def chips_row(self, frame, t, it, chips, y, px=30, a_all=1.0):
        """Chips in centred rows starting at y, each arriving on its word. Returns the y below them."""
        S = self.S
        rows, cur, cw = [], [], 0
        for c in chips:
            ch = self.chip_img(c["text"], c.get("style", "paper"), px=px)
            if cur and cw + ch.width + 14 * S > (self.sx1 - self.sx0):
                rows.append((cur, cw))
                cur, cw = [], 0
            cur.append((c, ch))
            cw += ch.width + 14 * S
        if cur:
            rows.append((cur, cw))
        for row, rw in rows:
            xx = self.scx - (rw - 14 * S) / 2
            for c, ch in row:
                ka, kui, _ = self.life(t, self.T(c["at"]), it["t1"], din=0.3)
                self.paste(frame, ch, xx, y + (1 - kui) * 12 * S, ka * a_all)
                xx += ch.width + 14 * S
            y += ch.height + 14 * S
        return y

    def correction(self, frame, t, it, y, a_all=1.0, x=None):
        """A paper chip that is struck through, and its crimson replacement underneath (centred, or left-aligned at x)."""
        S = self.S
        c = it["correction"]
        ka, kui, _ = self.life(t, self.T(c["wrong_at"]), it["t1"], din=0.35)
        wrong = self.chip_img(c["wrong"], "paper", px=32 if x is None else 29)
        xw = self.scx - wrong.width / 2 if x is None else x
        self.paste(frame, wrong, xw, y + (1 - kui) * 12 * S, ka * a_all)
        ks = ease_out((t - self.T(c["strike_at"])) / 0.45)
        if ks > 0 and ka > 0:
            BlendDraw = self.BlendDraw
            ym = y + wrong.height * 0.52
            BlendDraw(frame).line([(xw + 10 * S, ym), (xw + 10 * S + (wrong.width - 20 * S) * ks, ym)],
                                  fill=self.C["accent"] + (int(255 * ka * a_all),), width=int(6 * S))
        kr, krui, _ = self.life(t, self.T(c["right_at"]), it["t1"], din=0.35)
        right = self.chip_img(c["right"], "accent", px=30 if x is None else 28)
        self.paste(frame, right, self.scx - right.width / 2 if x is None else x, y + wrong.height + 14 * S + (1 - krui) * 12 * S, kr * a_all)
        return y + wrong.height + right.height + 28 * S

    def chips_col(self, frame, t, it, chips, x, y, px=28, a_all=1.0, slide=24):
        """Chips stacked in a left-aligned column at x, each sliding in on its word. Returns the y below them."""
        S = self.S
        for c in chips:
            ka, kui, _ = self.life(t, self.T(c["at"]), it["t1"], din=0.3)
            ch = self.chip_img(c["text"], c.get("style", "paper"), px=px)
            self.paste(frame, ch, x - (1 - kui) * slide * S, y, ka * a_all)
            y += ch.height + 14 * S
        return y

    def corner_label(self, frame, t, x_it, it, x, y, maxw, align="left", delay=0.35, a_all=1.0, scale=1.0):
        """The museum label, slid in from the side and tucked over a picture's corner."""
        if not (x_it.get("label") or x_it.get("sub")):
            return None
        S = self.S
        lab = self.label_img(x_it.get("label"), x_it.get("sub"), maxw=maxw, scale=scale)
        k = ease_out((t - (x_it["t"] + delay)) / 0.45, 3)
        ka, _, _ = self.life(t, x_it["t"] + delay, it["t1"], din=0.35)
        if ka <= 0:
            return lab
        dx = (1 - k) * 40 * S * (-1 if align == "left" else 1)
        lx = x if align == "left" else x - lab.width
        lx = clamp(lx, self.sx0 - 4 * S, self.sx1 - lab.width + 4 * S)
        self.paste(frame, lab, lx + dx, y, ka * a_all)
        return lab

    # ── spotlight ───────────────────────────────────────────
    def st_spotlight(self, frame, t, it):
        """One picture, large, opening from its centre line under a slow camera move. A portrait stands at the left of the
        stage at full height with its label, chips or correction in a column beside it; a landscape fills the width with its
        label tucked into the top corner and the chips underneath."""
        S = self.S
        x_it = it["items"][0]
        a, ui, uo = self.life(t, x_it["t"], it["t1"], din=0.5, dout=0.35)
        if a <= 0:
            return
        asp = x_it.get("aspect") or self.nat_aspect(x_it["src"], 0.6, 1.9)
        side = asp < 1.15
        aw, full_h = self.sx1 - self.sx0, self.sy1 - self.sy0 - 6 * S
        if side:
            h = full_h
            w = min(h * asp, aw * 0.56)
            h = w / asp
            right = it.get("side") == "right"
            x, y = (self.sx1 - w if right else self.sx0), self.sy0 + (full_h - h) / 2
        else:
            extra = it.get("chips") or it.get("correction") or it.get("caption")
            reserve = it.get("reserve", 150 if it.get("correction") else (80 if extra else 10)) * S
            w = min(aw, (full_h - reserve) * asp)
            h = w / asp
            x, y = self.scx - w / 2, self.sy0 + (full_h - reserve - h) / 2
        y += (1 - ui) * 18 * S
        pic = self.kb(it, x_it, t, w, h)
        if pic is None:
            return
        pic = self.hairline(pic.copy())
        kr = ease_out((t - x_it["t"]) / 0.7, 3)               # opens from the centre line
        vis = max(2, int(w * kr))
        self.paste(frame, pic.crop((int((w - vis) / 2), 0, int((w - vis) / 2) + vis, int(h))), x + (w - vis) / 2, y, a)
        BlendDraw = self.BlendDraw
        BlendDraw(frame).line([(x + (w - vis) / 2, y + h + 6 * S), (x + (w + vis) / 2, y + h + 6 * S)],
                              fill=self.C["accent"] + (int(255 * a),), width=max(1, int(4 * S)))
        if it.get("stamp"):
            st = it["stamp"]
            ka, kui, _ = self.life(t, self.T(st["at"]), it["t1"], din=0.4)
            im = self.big_stamp(st["text"], st.get("px", 150))
            self.paste(frame, im, x + w / 2 - im.width / 2, y + h * 0.16 + (1 - kui) * 18 * S, ka * a)
        if side:
            cx = self.sx0 if right else x + w + 30 * S
            cw = (x - 30 * S - self.sx0) if right else (self.sx1 - cx + 6 * S)
            yy = y + h * 0.10
            lab = self.corner_label(frame, t, x_it, it, cx, yy, maxw=cw, delay=0.4, a_all=a)
            yy += (lab.height if lab is not None else 0) + 30 * S
            if it.get("correction"):
                yy = self.correction(frame, t, it, yy, a, x=cx)
            if it.get("chips"):
                yy = self.chips_col(frame, t, it, it["chips"], cx, yy, a_all=a)
            if it.get("caption"):
                self.chips_col(frame, t, it, [dict(it["caption"], style="accent")], cx, yy, a_all=a)
            return
        self.corner_label(frame, t, x_it, it, x - 12 * S, y + 16 * S, maxw=min(w * 0.75, 560 * S), a_all=a)
        yb = y + h + 26 * S
        if it.get("correction"):
            self.correction(frame, t, it, yb, a)
        elif it.get("chips"):
            self.chips_row(frame, t, it, it["chips"], yb, a_all=a)
        if it.get("caption"):
            c = it["caption"]
            ka, kui, _ = self.life(t, self.T(c["at"]), it["t1"], din=0.35)
            ch = self.chip_img(c["text"], "accent", px=30)
            self.paste(frame, ch, self.scx - ch.width / 2, yb + (1 - kui) * 12 * S, ka * a)

    # ── split ───────────────────────────────────────────────
    def split_masks(self, bw, bh, top_x, bot_x, gap):
        key = ("splitmask", bw, bh, int(top_x), int(bot_x), int(gap))
        if key not in self._img:
            ma = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(ma).polygon([(0, 0), (top_x - gap / 2, 0), (bot_x - gap / 2, bh), (0, bh)], fill=255)
            mb = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(mb).polygon([(top_x + gap / 2, 0), (bw, 0), (bw, bh), (bot_x + gap / 2, bh)], fill=255)
            self._img[key] = (ma, mb)
        return self._img[key]

    def st_split(self, frame, t, it):
        S = self.S
        A, B = it["items"][:2]
        reserve = it.get("reserve", 80 if it.get("caption") else 10) * S
        bw = int(self.sx1 - self.sx0)
        bh = int(min(it.get("max_h", 600) * S, self.sy1 - self.sy0 - reserve))
        x0, y0 = self.sx0, self.sy0 + (self.sy1 - self.sy0 - reserve - bh) / 2
        skew = it.get("skew", 0.22) * bw
        top_x, bot_x = (bw / 2 + skew / 2, bw / 2 - skew / 2) if it.get("dir", "/") == "/" else (bw / 2 - skew / 2, bw / 2 + skew / 2)
        gap = 12 * S
        ma, mb = self.split_masks(bw, bh, top_x, bot_x, gap)
        ex = max(top_x, bot_x)
        BlendDraw = self.BlendDraw
        for x_it, mask, side in ((A, ma, -1), (B, mb, 1)):
            a, ui, uo = self.life(t, x_it["t"], it["t1"], din=0.55)
            if a <= 0:
                continue
            pw = int(ex + 40 * S) if side < 0 else int(bw - min(top_x, bot_x) + 40 * S)
            pic = self.kb(it, x_it, t, pw, bh, z=(1.06, 1.12))
            if pic is None:
                continue
            panel = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            off = (1 - ui) * 140 * S * side
            px = int(0 + off) if side < 0 else int(bw - pw + off)
            panel.alpha_composite(pic, (max(0, px), 0), (max(0, -px), 0, min(pic.width, bw - px), bh))
            al = Image.composite(panel.getchannel("A"), Image.new("L", (bw, bh), 0), mask)
            panel.putalpha(al)
            self.paste(frame, panel, x0, y0, a)
        k1 = ease_out((t - min(A["t"], B["t"])) / 0.7, 3)
        ka, _, _ = self.life(t, min(A["t"], B["t"]), it["t1"])
        if ka > 0:
            xa, ya = x0 + top_x, y0
            xb, yb = x0 + bot_x, y0 + bh
            BlendDraw(frame).line([(xa, ya), (xa + (xb - xa) * k1, ya + (yb - ya) * k1)], fill=self.C["accent"] + (int(255 * ka),),
                                  width=max(1, int(4 * S)))
        aA, _, _ = self.life(t, A["t"], it["t1"])
        aB, _, _ = self.life(t, B["t"], it["t1"])
        self.corner_label(frame, t, A, it, x0 - 8 * S, y0 + 14 * S, maxw=min(top_x, bot_x) + 60 * S, a_all=aA)
        lb = self.label_img(B.get("label"), B.get("sub"), maxw=bw - max(top_x, bot_x) + 60 * S) if B.get("label") else None
        if lb is not None:
            self.corner_label(frame, t, B, it, x0 + bw + 8 * S, y0 + bh - lb.height - 14 * S, maxw=bw - max(top_x, bot_x) + 60 * S,
                              align="right", a_all=aB)
        for x_it, corner in ((A, "bl"), (B, "tr")):
            if not x_it.get("tag"):
                continue
            ka, kui, _ = self.life(t, self.T(x_it["tag_at"]) if x_it.get("tag_at") else x_it["t"] + 0.3, it["t1"], din=0.3)
            ch = self.chip_img(x_it["tag"], "accent", px=30)
            cx = x0 + 18 * S if corner == "bl" else x0 + bw - ch.width - 18 * S
            cy = y0 + bh - ch.height - 18 * S if corner == "bl" else y0 + 18 * S
            self.paste(frame, ch, cx, cy + (1 - kui) * 10 * S, ka)
        if it.get("caption"):
            c = it["caption"]
            ka, kui, _ = self.life(t, self.T(c["at"]), it["t1"], din=0.35)
            ch = self.chip_img(c["text"], "accent", px=30)
            self.paste(frame, ch, self.scx - ch.width / 2, y0 + bh + 22 * S + (1 - kui) * 12 * S, ka)

    # ── slats ───────────────────────────────────────────────
    def st_slats(self, frame, t, it):
        S = self.S
        n = it.get("n", 6)
        items = it["items"]
        aw, ah = self.sx1 - self.sx0, self.sy1 - self.sy0 - it.get("reserve", 20) * S
        asp = it.get("aspect", 1.45)
        w = int(min(aw, ah * asp))
        h = int(w / asp)
        x0, y0 = self.scx - w / 2, self.sy0 + (ah - h) / 2
        a_all, _, _ = self.life(t, items[0]["t"], it["t1"], din=0.3)
        first = 0                                             # skip pictures fully covered by a later one
        for i, x_it in enumerate(items):
            if t >= x_it["t"] + 0.055 * n + 0.5:
                first = i
        sw = w / n
        for i, x_it in enumerate(items[first:], start=first):
            if t < x_it["t"]:
                break
            pic = self.kb(it, x_it, t, w, h, z=(1.03, 1.09))
            if pic is None:
                continue
            for k in range(n):
                ks = ease_out((t - (x_it["t"] + 0.055 * k)) / 0.45, 3)
                if ks <= 0:
                    continue
                sl = pic.crop((int(k * sw), 0, int((k + 1) * sw) if k < n - 1 else w, h))
                dy = (1 - ks) * h * 0.22 * (-1 if k % 2 == 0 else 1)
                self.paste(frame, sl, x0 + int(k * sw), y0 + dy, a_all * ks)
        cur = max((i for i, x_it in enumerate(items) if t >= x_it["t"]), default=None)
        if cur is not None:
            fr = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            self.paste(frame, self.hairline(fr, alpha=150), x0, y0, a_all * ease((t - items[0]["t"] - 0.4) / 0.3))
            x_it = items[cur]
            nxt = items[cur + 1]["t"] if cur + 1 < len(items) else it["t1"]
            sub = dict(it, t1=nxt + 0.1)
            self.corner_label(frame, t, x_it, sub, x0 - 12 * S, y0 + h - 40 * S, maxw=min(w * 0.8, 560 * S), delay=0.45, a_all=a_all)
        if it.get("chips"):
            self.chips_row(frame, t, it, it["chips"], y0 + h + 58 * S, a_all=a_all)

    # ── timeline ────────────────────────────────────────────
    def st_timeline(self, frame, t, it):
        S = self.S
        items = it["items"]
        sp = it.get("spacing", 360) * S
        ph = it.get("pic_h", 390) * S
        axis_y = self.sy0 + ph + 64 * S
        xs = [i * sp for i in range(len(items))]
        a_all, ui, _ = self.life(t, it["t0"], it["t1"], din=0.4)
        if a_all <= 0:
            return
        m0, m1 = self.T(it.get("move_from", it["at"])), self.T(it.get("move_to", it["until"]))
        off = xs[0] + (xs[-1] - xs[0]) * ease((t - m0) / max(0.5, m1 - m0))
        BlendDraw = self.BlendDraw
        d = BlendDraw(frame)
        d.line([(self.sx0 - 40 * S, axis_y), (self.sx1 + 40 * S, axis_y)], fill=self.C["label_ink"] + (int(110 * a_all),), width=max(1, int(2 * S)))
        fy = self.font_fn("t", 52)
        fs = self.font_fn("i", 24)
        for x_it, cx in zip(items, xs):
            dist = abs(cx - off) / sp
            if dist > 2.6:
                continue
            sc = 1 - 0.2 * min(1.0, dist)
            key = ("tl", x_it["src"], int(sp), int(ph), round(sc, 2))
            if key not in self._img:
                pic = self.picture(x_it["src"], sp * 0.86 * sc, ph * sc)
                self._img[key] = pic[0] if pic else None
            im = self._img[key]
            if im is None:
                continue
            X = self.scx + (cx - off)
            al = a_all * (1 - 0.6 * min(1.0, dist))
            if X + im.width / 2 > self.sx1 + 20 * S or X - im.width / 2 < self.sx0 - 20 * S:
                al *= 0.35
            self.paste(frame, im, X - im.width / 2, axis_y - 20 * S - im.height + (1 - ui) * 20 * S, al)
            d.line([(X, axis_y - 10 * S), (X, axis_y + 10 * S)], fill=self.C["accent"] + (int(255 * al),), width=max(1, int(3 * S)))
            yr = str(x_it.get("year", ""))
            d.text((X, axis_y + 46 * S), yr, font=fy, fill=self.C["label_ink"] + (int(255 * al),), anchor="mm")
            if x_it.get("label"):
                d.text((X, axis_y + 92 * S), self.smart_fn(x_it["label"]), font=fs, fill=tuple(int(c * 0.8) for c in self.C["label_ink"]) + (int(255 * al),), anchor="mm")
        if it.get("caption"):
            c = it["caption"]
            ka, kui, _ = self.life(t, self.T(c["at"]), it["t1"], din=0.35)
            ch = self.chip_img(c["text"], "accent", px=30)
            self.paste(frame, ch, self.scx - ch.width / 2, axis_y + 130 * S + (1 - kui) * 12 * S, ka * a_all)

    # ── pinboard ────────────────────────────────────────────
    PIN = {2: [(0.30, 0.46, -4), (0.72, 0.50, 3)],
           3: [(0.16, 0.40, -4), (0.50, 0.50, 3), (0.84, 0.38, -3)],
           4: [(0.25, 0.27, -5), (0.73, 0.25, 4), (0.30, 0.73, 3), (0.74, 0.74, -3)]}

    def print_img(self, src, mw, mh, rot):
        key = ("print", src, int(mw), int(mh), rot)
        if key not in self._img:
            S = self.S
            pic = self.picture(src, mw, mh)
            if pic is None:
                self._img[key] = None
                return None
            im = pic[0]
            b = int(12 * S)
            pr = Image.new("RGBA", (im.width + 2 * b, im.height + 2 * b), (238, 234, 226, 255))
            pr.alpha_composite(im, (b, b))
            pr = pr.rotate(rot, Image.BICUBIC, expand=True)
            sh = Image.new("RGBA", pr.size, (0, 0, 0, 0))
            sh.putalpha(pr.getchannel("A").point(lambda v: int(v * 0.55)))
            out = Image.new("RGBA", (pr.width + int(10 * S), pr.height + int(12 * S)), (0, 0, 0, 0))
            out.alpha_composite(sh, (int(10 * S), int(12 * S)))
            out.alpha_composite(pr, (0, 0))
            self._img[key] = out
        return self._img[key]

    def st_pinboard(self, frame, t, it):
        S = self.S
        items = it["items"]
        lay = it.get("layout") or self.PIN[len(items)]
        aw, ah = self.sx1 - self.sx0, self.sy1 - self.sy0
        mw, mh = {2: (0.46, 0.66), 3: (0.28, 0.70), 4: (0.44, 0.44)}[len(items)]
        mw, mh = aw * mw, ah * mh
        for x_it, (fx, fy, rot) in zip(items, lay):
            a, ui, uo = self.life(t, x_it["t"], it["t1"], din=0.35)
            if a <= 0:
                continue
            im = self.print_img(x_it["src"], mw, mh, rot)
            if im is None:
                continue
            cx, cy = self.sx0 + fx * aw, self.sy0 + fy * ah
            drop = (1 - ui) * 46 * S
            self.paste(frame, im, cx - im.width / 2, cy - im.height / 2 - drop, a)
            if x_it.get("label"):
                lab = self.label_img(x_it["label"], x_it.get("sub"), maxw=im.width + 10 * S, scale=0.8)
                ka, _, _ = self.life(t, x_it["t"] + 0.3, it["t1"], din=0.3)
                lx = clamp(cx - lab.width / 2, self.sx0 - 6 * S, self.sx1 - lab.width + 6 * S)
                self.paste(frame, lab, lx, cy + im.height / 2 - 18 * S - drop, ka)

    # ── aperture ────────────────────────────────────────────
    def st_aperture(self, frame, t, it):
        S = self.S
        x_it = it["items"][0]
        a, ui, uo = self.life(t, x_it["t"], it["t1"], din=0.4)
        if a <= 0:
            return
        R = int(it.get("r", 265) * S)
        right = it.get("side", "left") == "right"
        cx = (self.sx1 - R - 16 * S) if right else (self.sx0 + R + 16 * S)
        cy = self.sy0 + (self.sy1 - self.sy0) * 0.47
        pic = self.kb(it, x_it, t, 2 * R, 2 * R, z=(1.04, 1.12))
        if pic is None:
            return
        kr = ease_out((t - x_it["t"]) / 0.9, 3)
        r = max(1, int(R * kr))
        m = Image.new("L", (2 * R, 2 * R), 0)
        ImageDraw.Draw(m).ellipse([R - r, R - r, R + r, R + r], fill=255)
        pic = pic.copy()
        pic.putalpha(m)
        self.paste(frame, pic, cx - R, cy - R, a)
        BlendDraw = self.BlendDraw
        rr = r + 9 * S
        BlendDraw(frame).ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=self.C["accent"] + (int(255 * a),), width=max(1, int(4 * S)))
        tx = (self.sx0) if right else (cx + R + 40 * S)
        maxw = (cx - R - 40 * S - self.sx0) if right else (self.sx1 - tx)
        lab = self.label_img(x_it.get("label"), x_it.get("sub"), maxw=maxw) if x_it.get("label") else None
        ty = cy - R * 0.55
        if lab is not None:
            k = ease_out((t - (x_it["t"] + 0.4)) / 0.45, 3)
            ka, _, _ = self.life(t, x_it["t"] + 0.4, it["t1"], din=0.35)
            lx = max(self.sx0, cx - R - 40 * S - lab.width) if right else tx
            self.paste(frame, lab, lx + (1 - k) * 30 * S * (1 if right else -1), ty, ka)
            ty += lab.height + 24 * S
        for c in it.get("chips", []):
            ka, kui, _ = self.life(t, self.T(c["at"]), it["t1"], din=0.3)
            ch = self.chip_img(c["text"], c.get("style", "accent"), px=it.get("chip_px", 31))
            lx = max(self.sx0, cx - R - 40 * S - ch.width) if right else tx
            self.paste(frame, ch, lx + (1 - kui) * 24 * S * (1 if right else -1), ty, ka * a)
            ty += ch.height + 16 * S

    # ── map with pins ───────────────────────────────────────
    def st_mappins(self, frame, t, it):
        S = self.S
        a, ui, uo = self.life(t, it["t0"], it["t1"], din=0.5)
        if a <= 0:
            return
        bw, bh = int(self.sx1 - self.sx0), int(it.get("max_h", 600) * S)
        x0, y0 = self.sx0, self.sy0 + (self.sy1 - self.sy0 - bh) / 2
        key = ("mapbg", it["map"], bw, bh)
        if key not in self._img:
            src, _ = self.src_image(it["map"])
            if it.get("map_crop"):                       # a region of the map (fractions x0, y0, x1, y1)
                x_0, y_0, x_1, y_1 = it["map_crop"]
                src = src.crop((int(x_0 * src.width), int(y_0 * src.height), int(x_1 * src.width), int(y_1 * src.height)))
            m = ImageOps.fit(src.convert("RGB"), (bw, bh), Image.LANCZOS, centering=tuple(it.get("map_focus", (0.5, 0.5))))
            m = ImageEnhance.Brightness(m).enhance(it.get("map_brightness", 0.62)).convert("RGBA")
            self._img[key] = self.hairline(m, alpha=120)
        self.paste(frame, self._img[key], x0, y0 + (1 - ui) * 16 * S, a)
        BlendDraw = self.BlendDraw
        d = BlendDraw(frame)
        cs = int(it.get("card", 168) * S)
        for x_it in it["items"]:
            ka, kui, _ = self.life(t, x_it["t"], it["t1"], din=0.35)
            if ka <= 0:
                continue
            px, py = x0 + x_it["pos"][0] * bw, y0 + x_it["pos"][1] * bh
            qx, qy = x0 + x_it["card_at"][0] * bw, y0 + x_it["card_at"][1] * bh
            kl = ease_out((t - x_it["t"]) / 0.35, 3)
            d.line([(px, py), (px + (qx - px) * kl, py + (qy - py) * kl)], fill=self.C["accent"] + (int(230 * ka * a),), width=max(1, int(3 * S)))
            d.ellipse([px - 8 * S, py - 8 * S, px + 8 * S, py + 8 * S], fill=self.C["accent"] + (int(255 * ka * a),))
            kc, kcui, _ = self.life(t, x_it["t"] + 0.2, it["t1"], din=0.35)
            pic = self.picture(x_it["src"], cs, cs, fill=True)
            if pic is None:
                continue
            im = pic[0]
            self.paste(frame, im, qx - im.width / 2, qy - im.height / 2 + (1 - kcui) * 14 * S, kc * a)
            if x_it.get("label"):
                lab = self.label_img(x_it["label"], x_it.get("sub"), maxw=max(cs + 80 * S, 240 * S), scale=0.78)
                lx = clamp(qx - lab.width / 2, self.sx0 - 6 * S, self.sx1 - lab.width + 6 * S)
                self.paste(frame, lab, lx, qy + im.height / 2 - 8 * S, kc * a)

    # ── triptych ────────────────────────────────────────────
    def st_triptych(self, frame, t, it):
        S = self.S
        items = it["items"]
        n = len(items)
        g = 18 * S
        aw = self.sx1 - self.sx0
        reserve = it.get("reserve", 190 if it.get("chips") else (120 if it.get("caption") else 80)) * S
        pw = (aw - g * (n - 1)) / n
        ph = min(it.get("max_h", 520) * S, self.sy1 - self.sy0 - reserve)
        y0 = self.sy0 + 6 * S
        lows = []
        for i, x_it in enumerate(items):
            a, ui, uo = self.life(t, x_it["t"], it["t1"], din=0.4)
            if a <= 0:
                continue
            x_it2 = dict(x_it)
            x_it2.setdefault("pan", [0, -0.05 if i % 2 else 0.05, 0, 0.05 if i % 2 else -0.05])
            pic = self.kb(it, x_it2, t, pw, ph, z=(1.05, 1.1))
            if pic is None:
                continue
            pic = self.hairline(pic.copy())
            ko = ease_out((t - x_it["t"]) / 0.6, 3)
            vis = max(2, int(pw * ko))
            x = self.sx0 + i * (pw + g)
            self.paste(frame, pic.crop((int((pw - vis) / 2), 0, int((pw - vis) / 2) + vis, int(ph))), x + (pw - vis) / 2, y0, a)
            yb = y0 + ph + 10 * S
            if x_it.get("label"):
                lab = self.label_img(x_it["label"], x_it.get("sub"), maxw=pw + 16 * S, scale=0.85)
                ka, _, _ = self.life(t, x_it["t"] + 0.35, it["t1"], din=0.3)
                lx = clamp(x + pw / 2 - lab.width / 2, self.sx0 - 6 * S, self.sx1 - lab.width + 6 * S)
                self.paste(frame, lab, lx, yb, ka)
                yb += lab.height + 8 * S
            if x_it.get("tag"):
                ka, kui, _ = self.life(t, self.T(x_it["tag_at"]) if x_it.get("tag_at") else x_it["t"] + 0.4, it["t1"], din=0.3)
                ch = self.chip_img(x_it["tag"], "accent", px=28)
                self.paste(frame, ch, clamp(x + pw / 2 - ch.width / 2, self.sx0, self.sx1 - ch.width), yb + (1 - kui) * 10 * S, ka)
                yb += ch.height + 8 * S
            lows.append(yb)
        yb = max(lows or [y0 + ph + 10 * S]) + 14 * S
        if it.get("chips"):
            yb = self.chips_row(frame, t, it, it["chips"], yb)
        if it.get("caption"):
            c = it["caption"]
            ka, kui, _ = self.life(t, self.T(c["at"]), it["t1"], din=0.35)
            ch = self.chip_img(c["text"], "accent", px=30)
            self.paste(frame, ch, self.scx - ch.width / 2, yb + (1 - kui) * 12 * S, ka)

    # ── salon hang ──────────────────────────────────────────
    SALON = {5: [(0.00, 0.02, 0.36, 0.52), (0.40, 0.00, 0.28, 0.40), (0.72, 0.06, 0.28, 0.36), (0.40, 0.48, 0.28, 0.44), (0.72, 0.50, 0.28, 0.42)],
             6: [(0.00, 0.03, 0.30, 0.40), (0.34, 0.00, 0.32, 0.46), (0.70, 0.05, 0.30, 0.36),
                 (0.02, 0.52, 0.28, 0.40), (0.34, 0.55, 0.30, 0.40), (0.68, 0.50, 0.32, 0.44)]}

    def st_salon(self, frame, t, it):
        S = self.S
        items = it["items"]
        lay = it.get("layout") or self.SALON[len(items)]
        aw = self.sx1 - self.sx0
        ah = self.sy1 - self.sy0 - (it.get("reserve", 80) * S)
        dk = ease((t - self.T(it["dim_at"])) / 0.6) if it.get("dim_at") else 0.0
        uk = ease((t - self.T(it["undim_at"])) / 0.7) if it.get("undim_at") else 0.0   # optional: the lights come back
        dk *= 1 - uk
        m = int(9 * S)
        BlendDraw = self.BlendDraw
        for x_it, (fx, fy, fw, fh) in zip(items, lay):
            a, ui, uo = self.life(t, x_it["t"], it["t1"], din=0.35)
            if a <= 0:
                continue
            w, h = int(fw * aw - 14 * S), int(fh * ah - 14 * S)
            key = ("salon", x_it["src"], w, h)
            if key not in self._img:
                pic = self.cover_crop(x_it["src"], w - 2 * m, h - 2 * m, 1.0, tuple(x_it.get("focus", (0.5, 0.35))))
                fr = Image.new("RGBA", (w, h), (24, 22, 20, 255))
                if pic is not None:
                    fr.alpha_composite(pic, (m, m))
                self._img[key] = self.hairline(fr, alpha=170)
            x, y = self.sx0 + fx * aw, self.sy0 + fy * ah
            al = a * (1 - 0.55 * dk)
            self.paste(frame, self._img[key], x, y + (1 - ui) * 22 * S, al)
            if x_it.get("label"):
                lab = self.label_img(x_it["label"], x_it.get("sub"), maxw=max(w + 30 * S, 250 * S), scale=0.74)
                ka, _, _ = self.life(t, x_it["t"] + 0.3, it["t1"], din=0.3)
                self.paste(frame, lab, clamp(x - 8 * S, self.sx0 - 6 * S, self.sx1 - lab.width + 6 * S), y + h - lab.height * 0.55, ka * al)
        if dk > 0 and it.get("dim_chip"):
            ch = self.chip_img(it["dim_chip"], "accent" if not it.get("undim_at") else "paper", px=32)
            self.paste(frame, ch, self.scx - ch.width / 2, self.sy0 + ah + 18 * S + (1 - ease_out(dk)) * 12 * S, dk)
        if uk > 0 and it.get("undim_chip"):
            ch = self.chip_img(it["undim_chip"], "accent", px=32)
            self.paste(frame, ch, self.scx - ch.width / 2, self.sy0 + ah + 18 * S + (1 - ease_out(uk)) * 12 * S, uk)

    # ── redraw ──────────────────────────────────────────────
    def st_redraw(self, frame, t, it):
        S = self.S
        items = it["items"]
        aw, ah = self.sx1 - self.sx0, self.sy1 - self.sy0 - it.get("reserve", 90) * S
        ts = [x["t"] for x in items]
        a_all, _, _ = self.life(t, ts[0], it["t1"], din=0.35)
        if a_all <= 0:
            return
        for j, x_it in enumerate(items):
            if t < ts[j] - 0.02:
                continue
            depth = sum(ease((t - ts[k]) / 0.7) for k in range(j + 1, len(items)))
            sc = 0.84 ** depth
            key = ("redraw", x_it["src"], round(sc, 2))
            if key not in self._img:
                pic = self.picture(x_it["src"], aw * 0.56 * sc, ah * 0.92 * sc)
                self._img[key] = pic[0] if pic else None
            im = self._img[key]
            if im is None:
                continue
            k_in = ease_out((t - ts[j]) / 0.7, 3)
            cx = self.scx + aw * 0.16 - depth * aw * 0.2 + (1 - k_in) * aw * 0.35
            al = a_all * clamp((t - ts[j]) / 0.35) * (0.45 + 0.55 * 0.62 ** depth)
            y = self.sy0 + (ah - im.height) / 2
            self.paste(frame, im, cx - im.width / 2, y, al)
            if x_it.get("year"):
                yc = self.chip_img(str(x_it["year"]), "accent", px=28)
                self.paste(frame, yc, cx - im.width / 2 - 6 * S, y - yc.height * 0.4, al)
            if depth < 0.5 and x_it.get("label"):
                lab = self.label_img(x_it["label"], x_it.get("sub"), maxw=min(im.width + 120 * S, 520 * S))
                ka = al * (1 - 2 * depth) * clamp((t - ts[j] - 0.4) / 0.35)
                self.paste(frame, lab, clamp(cx - im.width / 2 + 10 * S, self.sx0, self.sx1 - lab.width), y + im.height - 30 * S, ka)
        if it.get("caption"):
            c = it["caption"]
            ka, kui, _ = self.life(t, self.T(c["at"]), it["t1"], din=0.35)
            ch = self.chip_img(c["text"], "accent", px=30)
            self.paste(frame, ch, self.scx - ch.width / 2, self.sy0 + ah + 24 * S + (1 - kui) * 12 * S, ka * a_all)

    # ── lineup ──────────────────────────────────────────────
    def figure_img(self, src, h):
        """A whole figure at height h (never cropped), sharpened when enlarged, its edges feathered into the dark."""
        key = ("fig", src, int(h))
        if key not in self._img:
            im, _ = self.src_image(src)
            if im is None:
                return None
            w = max(2, int(h * im.width / im.height))
            up = h / im.height
            out = im.convert("RGB").resize((w, int(h)), Image.LANCZOS)
            if up > 1.15:
                out = out.filter(ImageFilter.UnsharpMask(radius=1.6 * up, percent=70, threshold=2))
            f = max(4, int(min(w, h) * 0.06))
            ma = Image.new("L", out.size, 0)
            ImageDraw.Draw(ma).rectangle([f, f, w - f, int(h) - 2], fill=255)
            ma = ma.filter(ImageFilter.GaussianBlur(f * 0.6))
            out = out.convert("RGBA")
            out.putalpha(ma)
            self._img[key] = out
        return self._img[key]

    def st_lineup(self, frame, t, it):
        S = self.S
        items = it["items"]
        a_all, _, _ = self.life(t, items[0]["t"], it["t1"], din=0.4)
        if a_all <= 0:
            return
        aw = self.sx1 - self.sx0
        reserve = it.get("reserve", 90) * S
        fh = it.get("fig_h", 600) * S
        gap = it.get("gap", 60) * S
        asp = []
        for x_it in items:
            im, _ = self.src_image(x_it["src"])
            asp.append(im.width / im.height if im is not None else 0.6)
        fh = min(fh, (aw - gap * (len(items) - 1)) / max(0.1, sum(asp)))
        base = self.sy0 + (self.sy1 - self.sy0 - reserve - fh) / 2 + fh

        def xs(k):                                            # left edges when the first k figures are on the stage
            ws = [fh * a for a in asp[:k]]
            x = self.scx - (sum(ws) + gap * (k - 1)) / 2
            out = []
            for w in ws:
                out.append(x)
                x += w + gap
            return out

        arrived = [i for i, x_it in enumerate(items) if t >= x_it["t"]]
        k = len(arrived)
        if k == 0:
            return
        pk = ease((t - items[k - 1]["t"]) / 0.7)
        now, before = xs(k), (xs(k - 1) if k > 1 else xs(1))
        BlendDraw = self.BlendDraw
        kl = ease_out((t - items[0]["t"]) / 0.8, 3)
        span = (aw * 0.42 + aw * 0.5 * min(1.0, (k - 1 + pk) / max(1, len(items) - 1))) if len(items) > 1 else aw * 0.6
        BlendDraw(frame).line([(self.scx - span / 2 * kl, base + 4 * S), (self.scx + span / 2 * kl, base + 4 * S)],
                              fill=self.C["accent"] + (int(255 * a_all),), width=max(1, int(4 * S)))
        for i in arrived:
            x_it = items[i]
            fig = self.figure_img(x_it["src"], fh)
            if fig is None:
                continue
            x = now[i] if i == k - 1 or k == 1 else before[i] + (now[i] - before[i]) * pk
            a, ui, _ = self.life(t, x_it["t"], it["t1"], din=0.6)
            self.paste(frame, fig, x, base - fh + (1 - ui) * 50 * S, a * a_all)
            lab = self.label_img(x_it.get("label"), x_it.get("sub"), maxw=max(fig.width + 80 * S, 300 * S), scale=0.85)
            ka, kui, _ = self.life(t, x_it["t"] + 0.4, it["t1"], din=0.35)
            lx = clamp(x + fig.width / 2 - lab.width / 2, self.sx0 - 4 * S, self.sx1 - lab.width + 4 * S)
            self.paste(frame, lab, lx, base + 22 * S + (1 - kui) * 10 * S, ka * a_all)

    # ── reveal ──────────────────────────────────────────────
    def st_reveal(self, frame, t, it):
        """Close on the face, the picture filling the stage; then the camera pulls back to the whole portrait at one side,
        and the label and chips arrive in the column beside it."""
        S = self.S
        x_it = it["items"][0]
        a, _, _ = self.life(t, x_it["t"], it["t1"], din=0.6, dout=0.35)
        if a <= 0:
            return
        asp = self.nat_aspect(x_it["src"], 0.5, 1.0)
        aw, full_h = self.sx1 - self.sx0, self.sy1 - self.sy0 - 6 * S
        h1 = full_h
        w1 = min(h1 * asp, aw * 0.56)
        h1 = w1 / asp
        right = it.get("side", "right") == "right"
        x1, y1 = (self.sx1 - w1 if right else self.sx0), self.sy0 + (full_h - h1) / 2
        x0, y0, w0, h0 = self.sx0, self.sy0, aw, full_h
        p = ease((t - (x_it["t"] + it.get("hold", 0.5))) / it.get("pull", 1.9))
        x, y, w, h = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p, w0 + (w1 - w0) * p, h0 + (h1 - h0) * p
        f0, f1 = x_it.get("face", x_it.get("focus", (0.5, 0.3))), x_it.get("focus", (0.5, 0.42))
        z0 = it.get("from_zoom", 1.5)
        drift = 1.0 + 0.04 * self.progress(t, x_it["t"], it["t1"])
        pic = self.cover_crop(x_it["src"], w, h, (z0 + (1.0 - z0) * p) * drift,
                              (f0[0] + (f1[0] - f0[0]) * p, f0[1] + (f1[1] - f0[1]) * p))
        if pic is None:
            return
        self.paste(frame, self.hairline(pic.copy(), alpha=int(200 * p)), x, y, a)
        if p > 0.6:
            kb = ease((p - 0.6) / 0.4)
            self.BlendDraw(frame).line([(x + w / 2 - w / 2 * kb, y + h + 6 * S), (x + w / 2 + w / 2 * kb, y + h + 6 * S)],
                                       fill=self.C["accent"] + (int(255 * a),), width=max(1, int(4 * S)))
        settle = x_it["t"] + it.get("hold", 0.5) + it.get("pull", 1.9) * 0.75
        cx = self.sx0 if right else x1 + w1 + 30 * S
        cw = (x1 - 30 * S - self.sx0) if right else (self.sx1 - cx + 6 * S)
        yy = y1 + h1 * 0.10
        lab = self.corner_label(frame, t, dict(x_it, t=settle), it, cx, yy, maxw=cw, delay=0.0, a_all=a)
        yy += (lab.height if lab is not None else 0) + 30 * S
        if it.get("chips"):
            self.chips_col(frame, t, it, it["chips"], cx, yy, a_all=a)

    # ── full bleed ──────────────────────────────────────────
    def st_fullbleed(self, frame, t, it):
        """One photograph over the whole frame under a slow push-in, darkened at the top and bottom so the words and the
        label stay legible; an optional stamp lands on its word."""
        S = self.S
        x_it = it["items"][0]
        a, _, _ = self.life(t, x_it["t"], it["t1"], din=0.8, dout=0.4)
        if a <= 0:
            return
        pic = self.kb(it, x_it, t, self.W, self.H, z=(1.0, 1.08))
        if pic is None:
            return
        key = ("bleedshade", self.W, self.H)
        if key not in self._img:
            g = Image.new("L", (1, 256))
            for yy in range(256):
                v = yy / 255
                g.putpixel((0, yy), int(255 * max(0.62 * clamp(1 - v / 0.42), 0.7 * clamp((v - 0.62) / 0.38), 0.18)))
            shade = Image.new("RGBA", (self.W, self.H), (8, 8, 10, 255))
            shade.putalpha(g.resize((self.W, self.H), Image.BICUBIC))
            self._img[key] = shade
        pic = pic.convert("RGBA")
        pic.alpha_composite(self._img[key])
        self.paste(frame, pic, 0, 0, a)
        lab = self.label_img(x_it.get("label"), x_it.get("sub"), maxw=560 * S)
        ka, kui, _ = self.life(t, x_it["t"] + 0.6, it["t1"], din=0.4)
        self.paste(frame, lab, self.sx0 - (1 - kui) * 30 * S, self.sy1 - lab.height, ka * a)
        if it.get("stamp"):
            st = it["stamp"]
            ks, kui, _ = self.life(t, self.T(st["at"]), it["t1"], din=0.45)
            im = self.big_stamp(st["text"], st.get("px", 170))
            if st.get("align") == "left":                     # tucked above the label, clear of the subject
                sx, sy = self.sx0, self.sy1 - lab.height - im.height - 22 * S
            else:
                sx, sy = self.scx - im.width / 2, self.sy0 + (self.sy1 - self.sy0) * st.get("y", 0.30)
            self.paste(frame, im, sx, sy + (1 - kui) * 20 * S, ks * a)
