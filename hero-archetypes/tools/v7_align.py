"""Word-level timings for the draft 7 narration, so visuals land on the spoken word.

    .tts/qwen/bin/python tools/v7_align.py          → draft7/build/words.json, then the captions re-timed to the words
    .tts/qwen/bin/python tools/v7_align.py --srt    → only re-time draft7/hero_infinite_faces_v7.srt from words.json

Each narration line is transcribed on its own (faster-whisper, word timestamps) and its words are stored with absolute times.
scenes.yaml can then say  s1.3~epic fantasy  (the moment "epic fantasy" is spoken in section 1, line 3).
"""
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "draft7"


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower().replace("ä", "a"))


def captions():
    """Captions cut at the sentence's natural joints (as before), but each cue now starts on its first spoken word and ends
    just after its last one (word-level alignment), instead of being timed by its share of the characters."""
    tm = json.loads((D / "build" / "timing.json").read_text())
    W = {(r["sec"], r["line"]): r["words"] for r in json.loads((D / "build" / "words.json").read_text())}
    n, out = 1, []
    for s in tm["sections"]:
        for ln in s["lines"]:
            txt = re.sub(r"\*+", "", ln["text"])
            parts = re.split(r"(?<=[.?!:,])\s+", txt) if len(txt) > 70 else [txt]
            merged = []
            for p in parts:
                if merged and (len(p) < 24 or len(merged[-1]) < 24):
                    merged[-1] += " " + p
                else:
                    merged.append(p)
            ws = W.get((s["id"], ln["index"]), [])
            heard = [norm(w["w"]) for w in ws]
            toks, owner = [], []
            for k, p in enumerate(merged):
                for w in p.split():
                    toks.append(norm(w))
                    owner.append(k)
            first, last = [None] * len(merged), [None] * len(merged)
            for a, b, size in difflib.SequenceMatcher(None, toks, heard, autojunk=False).get_matching_blocks():
                for j in range(size):
                    k = owner[a + j]
                    w = ws[b + j]
                    first[k] = w["s"] if first[k] is None else min(first[k], w["s"])
                    last[k] = w["e"] if last[k] is None else max(last[k], w["e"])
            tot = sum(len(p) for p in merged)
            a = ln["start"]
            for k, p in enumerate(merged):                    # fall back to the character share where a part went unheard
                est = a + (ln["end"] - ln["start"]) * len(p) / tot
                st = first[k] if first[k] is not None else a
                en = last[k] + 0.25 if last[k] is not None else est
                if k + 1 < len(merged) and first[k + 1] is not None:
                    en = min(en, first[k + 1])
                en = min(max(en, st + 0.6), ln["end"] + 0.4) if k == len(merged) - 1 else max(en, st + 0.6)
                out.append(f"{n}\n{srt_time(max(ln['start'] - 0.05, st))} --> {srt_time(en)}\n{p}\n")
                n += 1
                a = est
    (D / "hero_infinite_faces_v7.srt").write_text("\n".join(out), encoding="utf-8")
    print(f"wrote draft7/hero_infinite_faces_v7.srt ({n - 1} cues, timed to the words)")


def main():
    if "--srt" in sys.argv:
        return captions()
    import librosa
    from faster_whisper import WhisperModel
    tm = json.loads((D / "build" / "timing.json").read_text())
    y, sr = librosa.load(str(D / "build" / "vo.wav"), sr=16000)
    m = WhisperModel("small.en", device="cpu", compute_type="int8")
    out = []
    for s in tm["sections"]:
        for ln in s["lines"]:
            a = max(0.0, ln["start"] - 0.05)
            seg = y[int(a * sr): int((ln["end"] + 0.15) * sr)]
            words = []
            for sg in m.transcribe(seg, language="en", beam_size=5, word_timestamps=True)[0]:
                for w in sg.words or []:
                    words.append({"w": w.word.strip(), "s": round(a + w.start, 3), "e": round(a + w.end, 3)})
            out.append({"sec": s["id"], "line": ln["index"], "start": ln["start"], "end": ln["end"], "words": words})
            print(f"{s['id']}.{ln['index']:<2} {len(words):3} words", flush=True)
    (D / "build" / "words.json").write_text(json.dumps(out, indent=0), encoding="utf-8")
    print("wrote draft7/build/words.json")
    captions()


if __name__ == "__main__":
    main()
