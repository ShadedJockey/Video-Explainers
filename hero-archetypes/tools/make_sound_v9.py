"""Draft 8 sound: the draft 7 score (marking the chapters), plus the Aurora Bloom on the title and every chapter card.

    python tools/make_sound_v9.py [path/to/music.mp3]
        → draft9/build/sound_bed.wav     (score; ducked under the voice in the mix)
        → draft9/build/transitions.wav   (Aurora Bloom at the title, each chapter card and the closing title; not ducked)

The score: slow pad chords in A minor (Am9 – Fmaj7 – Cadd9 – G6), a soft sine bass, a high shimmer that grows through the
last chapters, a short bell motif on the title and the close, and a resolution to C major at the end. New in draft 7: the
chord cycle restarts on every chapter card (each chapter gets a whole number of chords, 6–10 s each), and the score dips
gently as a chapter ends and swells back as its card comes up, with the Aurora Bloom blooming as the card reaches full.
Everything is synthesised here (filtered detuned saws and sines, a synthetic hall), so there is nothing to license.
With a music file given, that file is looped instead of the score (the Aurora Bloom stays).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml
from scipy.signal import butter, sawtooth, sosfilt

sys.path.insert(0, str(Path(__file__).parent))
import cosmic_sfx  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
D7 = ROOT / "draft9"
CFG = yaml.safe_load((D7 / "config.yaml").read_text())
TIMING = json.loads((D7 / "build" / "timing.json").read_text())
SECS, DUR = TIMING["sections"], TIMING["duration"]
SR = 48000
CARDS = CFG.get("cards", {})
CARD_HOLD = CARDS.get("hold", 0.6)                # as in tools/render_v9.py
CARD_FULL = CARD_HOLD + CARDS.get("dissolve", 0.8)

CHORDS = [  # (bass MIDI, pad MIDI notes)
    (45, [57, 60, 64, 71]),   # Am9   A2 | A3 C4 E4 B4
    (41, [53, 57, 60, 64]),   # Fmaj7 F2 | F3 A3 C4 E4
    (48, [55, 60, 62, 64]),   # Cadd9 C3 | G3 C4 D4 E4
    (43, [55, 59, 62, 64]),   # G6    G2 | G3 B3 D4 E4
]
FINAL = (48, [55, 60, 64, 67, 74])   # C major (add9 on top) for the closing title


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def db(x):
    return 10 ** (x / 20)


def lp(x, f, order=2):
    return sosfilt(butter(order, f, btype="low", fs=SR, output="sos"), x, axis=0)


def env_seg(n, a, r):
    e = np.ones(n)
    ia, ir = min(n, int(a * SR)), min(n, int(r * SR))
    e[:ia] = np.sin(np.linspace(0, np.pi / 2, ia)) ** 2
    if ir:
        e[n - ir:] *= np.cos(np.linspace(0, np.pi / 2, ir)) ** 2
    return e


def last_word(i):
    return SECS[i]["lines"][-1]["end"]


ENDCARD = last_word(len(SECS) - 1) + 1.2         # as in tools/render_v9.py


def chapter_times():
    """(E: last word of the chapter before, full: card fully up, S: first word of the chapter) for each chapter change."""
    return [(last_word(i - 1), last_word(i - 1) + CARD_FULL, SECS[i]["start"]) for i in range(1, len(SECS))]


def intensity(t):
    """Score level over time: per-chapter plateaus from config, a gentle dip as each chapter ends and a swell as its card
    comes up, a quiet start and a full close."""
    E = CFG["music"]["envelope"]
    lv = {s["id"]: E.get(s["id"], 0.5) for s in SECS}
    pts = [(0.0, 0.35), (2.5, 0.5), (SECS[0]["start"] - 1.2, lv[SECS[0]["id"]])]
    for i, (e, full, s) in enumerate(chapter_times(), start=1):
        prev, nxt = lv[SECS[i - 1]["id"]], lv[SECS[i]["id"]]
        pts += [(e + 0.2, prev), (e + CARD_HOLD + 0.5, 0.78 * prev), (full + 0.5, 1.08 * nxt), (s - 0.2, nxt)]
    pts += [(last_word(len(SECS) - 1) + 0.2, lv[SECS[-1]["id"]]), (ENDCARD, 1.0), (DUR - 1.2, 0.9), (DUR, 0.0)]
    xs, ys = zip(*sorted(pts))
    return np.interp(t, xs, ys)


def bell(f, n, rng):
    tt = np.arange(n) / SR
    mod = np.sin(2 * np.pi * f * 1.41 * tt) * 2.0 * np.exp(-tt / 0.6)
    return np.sin(2 * np.pi * f * tt + mod) * (1 - np.exp(-tt / 0.003)) * np.exp(-tt / 1.8)


def chord_slots():
    """(start, length, chord) for every chord: each chapter (card to card) holds a whole number of chords, starting on Am9;
    the last chord before the closing title is Fmaj7, leading into the final C."""
    bounds = [0.0] + [full for _, full, _ in chapter_times()] + [ENDCARD - 0.4]
    slots = []
    for a, b in zip(bounds, bounds[1:]):
        m = max(1, int(round((b - a) / 8.0)))
        L = (b - a) / m
        for k in range(m):
            slots.append([a + k * L, L, CHORDS[k % len(CHORDS)]])
    slots[-1][2] = CHORDS[1]
    return slots


def score(n, rng):
    t = np.arange(n) / SR
    warm = np.zeros((n, 2))
    bright = np.zeros((n, 2))
    bass = np.zeros(n)
    shimmer = np.zeros((n, 2))
    for k, (st, L, chord) in enumerate(chord_slots()):
        start = max(0.0, st - 1.2)
        stop = min(st + L + 2.2, ENDCARD + 1.2)
        i0, i1 = int(start * SR), int(stop * SR)
        if i1 <= i0:
            continue
        tt = t[i0:i1]
        e = env_seg(i1 - i0, 2.4, 2.8)
        b, notes = chord
        for side, det in ((0, 0.9982), (1, 1.0018)):
            v = sum(sawtooth(2 * np.pi * hz(m) * det * tt + rng.uniform(0, 6)) + 0.6 * np.sin(2 * np.pi * hz(m) * tt) for m in notes) / len(notes)
            warm[i0:i1, side] += v * e
            bright[i0:i1, side] += v * e
            shimmer[i0:i1, side] += sum(np.sin(2 * np.pi * hz(m + 24) * det * tt + rng.uniform(0, 6)) for m in notes[1:3]) / 2 * e * \
                (0.6 + 0.4 * np.sin(2 * np.pi * 0.17 * tt + side))
        bass[i0:i1] += (np.sin(2 * np.pi * hz(b) * tt) + 0.25 * np.sin(2 * np.pi * 2 * hz(b) * tt)) * e
    # the closing C major, held to the end
    i0 = int((ENDCARD - 0.4) * SR)
    tt = t[i0:]
    e = env_seg(n - i0, 2.0, 3.5)
    b, notes = FINAL
    for side, det in ((0, 0.9982), (1, 1.0018)):
        v = sum(sawtooth(2 * np.pi * hz(m) * det * tt) + 0.6 * np.sin(2 * np.pi * hz(m) * tt) for m in notes) / len(notes)
        warm[i0:, side] += v * e
        bright[i0:, side] += v * e
        shimmer[i0:, side] += sum(np.sin(2 * np.pi * hz(m + 24) * det * tt) for m in notes[2:4]) / 2 * e
    bass[i0:] += (np.sin(2 * np.pi * hz(b) * tt) + 0.25 * np.sin(2 * np.pi * 2 * hz(b) * tt)) * e
    hp = butter(2, 140, btype="high", fs=SR, output="sos")
    warm = sosfilt(hp, lp(warm, 2600, 2), axis=0)        # keep the chords in the range phone speakers play well
    bright = sosfilt(hp, lp(bright, 5000, 2), axis=0)
    bass = lp(bass, 200, 2)
    I = intensity(t)
    sid_bright = 0.3 + 0.7 * np.clip((I - 0.5) / 0.5, 0, 1)   # brighter as the argument builds
    pad = warm * (0.8 * I)[:, None] + bright * (0.3 * sid_bright * I)[:, None]
    sh = shimmer * (0.08 + 0.32 * np.clip((I - 0.55) / 0.45, 0, 1))[:, None] * I[:, None]
    mix = pad + sh + (bass * 0.22 * I)[:, None]
    # bell motif: title and close
    for t0, notes in ((0.7, [69, 72, 76, 74]), (ENDCARD + 0.3, [72, 76, 79, 86])):
        for j, m in enumerate(notes):
            i0 = int((t0 + 0.55 * j) * SR)
            nn = min(n - i0, int(4 * SR))
            if nn > 0:
                bb = bell(hz(m), nn, rng) * 0.22
                mix[i0:i0 + nn, 0] += bb * (0.6 + 0.1 * j)
                mix[i0:i0 + nn, 1] += bb * (0.9 - 0.1 * j)
    return cosmic_sfx.space(mix, decay=3.2, mix=0.35, seed=11)[:n]


def main():
    n = int(DUR * SR) + SR
    rng = np.random.default_rng(66)
    music_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if music_path and music_path.exists():
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(music_path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                             capture_output=True, check=True).stdout
        mus = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
        mus = np.tile(mus, (int(np.ceil(n / len(mus))), 1))[:n]
        mus = mus * intensity(np.arange(n) / SR)[:, None]
    else:
        mus = score(n, rng)
    mus /= np.sqrt(np.mean(mus ** 2)) + 1e-9
    bed = mus * db(CFG["music"]["level_db"] - 16)
    sf.write(D7 / "build" / "sound_bed.wav", np.clip(bed, -0.98, 0.98).astype(np.float32), SR)
    # Aurora Bloom: its bloom lands as each card reaches full view, on the title, and on the closing title
    tr = CFG.get("transition", {})
    trk = np.zeros((n, 2))
    if tr.get("sound"):
        x, anchor = cosmic_sfx.make(tr["sound"])
        x = x * db(tr.get("level_db", -12))
        anchors = [1.0] + [full for _, full, _ in chapter_times()] + [ENDCARD + 0.6]
        for ta in anchors:
            i0 = int((ta - anchor) * SR)
            j0, j1 = max(0, i0), min(n, i0 + len(x))
            if j1 > j0:
                trk[j0:j1] += x[j0 - i0:j1 - i0]
    sf.write(D7 / "build" / "transitions.wav", np.clip(trk, -0.98, 0.98).astype(np.float32), SR)
    print("wrote draft9/build/sound_bed.wav and transitions.wav", f"{n / SR:.1f}s")
    print("chord slots:", len(chord_slots()), "· lengths", f"{min(s[1] for s in chord_slots()):.1f}–{max(s[1] for s in chord_slots()):.1f}s")


if __name__ == "__main__":
    main()
