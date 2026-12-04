"""Draft 9 narration in your cloned voice (Qwen3-TTS Base, voice cloning), one line at a time, with a speech check.

    .tts/qwen/bin/python tools/v9_voice.py          (./render.sh v9-voice)
    .tts/qwen/bin/python tools/v9_voice.py --dry    (list which lines are new and which reuse a draft 8 take)

Reads draft9/narration.md and the `voice:` section of draft9/config.yaml. Every line is generated `max_takes` times
and each take is transcribed with faster-whisper and compared with the script. Of the word-perfect takes, the one with
the most expressive reading is kept: the widest pitch movement, at a pace close to `target_wps` (a slightly unhurried,
more lyrical delivery than draft 7). A sentence that ends in a full stop must not rise at its end like a question: the
pitch of its last words is compared with the body of the line, and a take that rises by more than `max_end_rise`
semitones is set aside while a falling one exists. Lines whose words are unchanged from draft 8 reuse the draft 8 take,
unless that take rises at its end. Every line ends with a short fade and a little air, so no ending sounds clipped.

Writes draft9/build/vo.wav, draft9/build/timing.json, draft9/build/voice_report.md and draft9/hero_infinite_faces_v9.srt.
Your reference recording lives in assets/private/ (git-ignored); it is never committed.
"""
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "draft9"
CFG = yaml.safe_load((D / "config.yaml").read_text())
V = CFG["voice"]
CACHES = [D / "build" / "vo_lines", ROOT / "draft8" / "build" / "vo_lines"]   # unchanged lines reuse the draft 8 take


def parse(path):
    secs, cur = [], None
    for raw in path.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        m = re.match(r"^## (\d+)\. (.+)$", s)
        if m:
            cur = {"id": int(m.group(1)), "title": m.group(2).strip(), "tag": m.group(2).strip(), "lines": []}
            secs.append(cur)
            continue
        m = re.match(r"^\[tag:\s*(.+)\]$", s)
        if m and cur is not None:
            cur["tag"] = m.group(1).strip()
            continue
        if raw.startswith("> ") and cur is not None:
            cur["lines"].append({"text": raw[2:].strip()})
    return [x for x in secs if x["lines"] and x["id"] < 90]


def straight(t):
    """Typographic quotes → what the voice model expects (quote marks around a word are not spoken)."""
    return t.replace("’", "'").replace("‘", "'").replace("“", "").replace("”", "")


def plain(t):
    return straight(re.sub(r"\*+", "", t)).replace("—", ", ")


def spoken(t):
    t = plain(t)
    for k, v in V["pronunciations"].items():
        t = t.replace(k, v)
    return t


def words(t):
    t = t.lower().replace("nowsika", "nausicaa").replace("doytch", "deutsch").replace("meso-america", "mesoamerica")
    t = re.sub(r"\b1949\b", "nineteen forty nine", t)
    t = re.sub(r"\b1984\b", "nineteen eighty four", t)
    t = re.sub(r"\b1998\b", "nineteen ninety eight", t)
    t = re.sub(r"\b17\b", "seventeen", t)
    t = t.replace("4,000", "four thousand").replace("4000", "four thousand")
    t = t.replace("idealized", "idealised").replace("criticize", "criticise")
    return re.sub(r"[^a-z' ]", " ", t.replace("ä", "a")).split()


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def trim(x, sr):
    idx = np.where(np.abs(x) > 0.01)[0]
    return x[max(0, idx[0] - int(0.03 * sr)): idx[-1] + int(0.1 * sr)] if len(idx) else x


def finish(x, sr):
    """10 ms fade-in, line_fade_s fade-out (raised cosine), so line edges never click or sound cut."""
    x = x.astype(np.float32).copy()
    n_in = int(0.01 * sr)
    x[:n_in] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n_in))
    n_out = int(V.get("line_fade_s", 0.04) * sr)
    x[-n_out:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, n_out))
    return x


def end_rise(y16, f0=None, vf=None):
    """Semitones between the pitch of the line's last voiced fifth and the body of the line (positive = rises at the end)."""
    import librosa
    if f0 is None:
        f0, vf, _ = librosa.pyin(y16, fmin=65, fmax=400, sr=16000, frame_length=1024, hop_length=256)
    idx = np.where(vf & np.isfinite(f0))[0]
    if len(idx) < 12:
        return 0.0
    st = 12 * np.log2(f0[idx] / np.median(f0[idx]))
    st = st[np.abs(st) < 8]                           # drop octave slips (the tracker latching onto a final "s")
    if len(st) < 12:
        return 0.0
    tail = st[int(len(st) * 0.8):]
    body = st[int(len(st) * 0.3):int(len(st) * 0.75)]
    return float(np.median(tail) - np.median(body))


def declarative(text):
    return not plain(text).rstrip().endswith("?")


def lookup(key):
    for c in CACHES:
        if (c / f"{key}.wav").exists() and (c / f"{key}.json").exists():
            return c
    return None


class Engine:
    def __init__(self):
        import torch
        torch.set_num_threads(4)
        self.torch = torch
        from qwen_tts import Qwen3TTSModel
        self.m = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", dtype=torch.float32)
        ref_text = (ROOT / V["clone_ref_text"]).read_text().strip()
        self.prompt = self.m.create_voice_clone_prompt(ref_audio=str(ROOT / V["clone_ref_audio"]), ref_text=ref_text)

    def say(self, text, seed):
        self.torch.manual_seed(seed)
        wavs, sr = self.m.generate_voice_clone(text=text, language="English", voice_clone_prompt=self.prompt,
                                               do_sample=True, temperature=V.get("temperature", 0.9))
        return np.asarray(wavs[0], np.float32).reshape(-1), sr


def engine_tag():
    h = hashlib.sha1((ROOT / V["clone_ref_audio"]).read_bytes()).hexdigest()[:8]
    return f"qwenclone_{h}"


def main():
    dry = "--dry" in sys.argv
    tag = engine_tag()
    secs = parse(D / "narration.md")
    plan = []
    for si, s in enumerate(secs):
        for li, ln in enumerate(s["lines"]):
            text = spoken(ln["text"])
            key = hashlib.sha1(f"{tag}|{text}".encode()).hexdigest()[:16]
            plan.append((si, li, key, lookup(key)))
    n_new = sum(1 for p in plan if p[3] is None)
    print(f"{len(plan)} lines: {n_new} to narrate, {len(plan) - n_new} with a take already (draft 8 or 9)")
    if dry:
        for si, li, key, c in plan:
            src = "new" if c is None else ("draft 8" if "draft8" in str(c) else "draft 9")
            print(f"  {secs[si]['id']}.{li + 1:<2} {src:8} {plain(secs[si]['lines'][li]['text'])[:90]}")
        return
    eng = asr = None
    if n_new:
        import jiwer  # noqa: F401
        from faster_whisper import WhisperModel
        eng = Engine()
        asr = WhisperModel("small.en", device="cpu", compute_type="int8")
    import jiwer
    import librosa
    cache = CACHES[0]
    cache.mkdir(parents=True, exist_ok=True)
    report = ["# Voice report (draft 9)", "", f"Engine: {tag}. WER = share of words the speech check heard differently from the script. "
              "Pitch = spread of the reading's pitch in semitones (more = more expressive). Pace = words per second. "
              "End = pitch of the last words against the body of the line, in semitones (a full stop should not rise). "
              "Take = new for draft 9, or reused from draft 8.", "",
              "| Line | Takes | WER | Pitch | Pace | End | Take | Heard |", "|---|---|---|---|---|---|---|---|"]
    sr_out = None
    air = V.get("line_air_s", 0.15)
    pieces, timing = [], {"sections": [], "voice": tag, "air": air}
    t = V["lead_in"]
    for si, s in enumerate(secs):
        if si:
            pieces.append(("gap", V["gap_between_sections"]))
            t += V["gap_between_sections"]
        rec = {"id": s["id"], "title": s["title"], "tag": s["tag"], "start": round(t, 3), "lines": []}
        for li, ln in enumerate(s["lines"]):
            if li:
                pieces.append(("gap", V["gap_between_lines"]))
                t += V["gap_between_lines"]
            text = spoken(ln["text"])
            key = hashlib.sha1(f"{tag}|{text}".encode()).hexdigest()[:16]
            src = lookup(key)
            max_rise = V.get("max_end_rise", 2.5)
            if src is not None and src != cache:
                x, sr = sf.read(src / f"{key}.wav", dtype="float32")
                rise = end_rise(librosa.resample(x, orig_sr=sr, target_sr=16000))
                if declarative(text) and rise > max_rise:
                    print(f"  {s['id']}.{li + 1:<2} the draft 8 take rises {rise:+.1f} st at its end: narrating afresh", flush=True)
                    src = None
                    if eng is None:
                        from faster_whisper import WhisperModel
                        eng = Engine()
                        asr = WhisperModel("small.en", device="cpu", compute_type="int8")
                else:
                    shutil.copy2(src / f"{key}.wav", cache / f"{key}.wav")
                    info = json.loads((src / f"{key}.json").read_text())
                    info.update(source="draft 8", end=round(rise, 2))
                    (cache / f"{key}.json").write_text(json.dumps(info))
            if src is not None:
                x, sr = sf.read(cache / f"{key}.wav", dtype="float32")
                info = json.loads((cache / f"{key}.json").read_text())
            else:
                takes = []
                n_words = len(words(text))
                for take in range(V.get("max_takes", 4)):
                    x, sr = eng.say(text, V.get("seed", 8) + 1000 * take + 17 * (si * 50 + li) + 8000)
                    x = trim(x, sr)
                    y16 = librosa.resample(x, orig_sr=sr, target_sr=16000)
                    heard = " ".join(seg.text for seg in asr.transcribe(y16, language="en", beam_size=5)[0]).strip()
                    err = jiwer.wer(" ".join(words(text)), " ".join(words(heard)) or "x")
                    f0_all, vf_all, _ = librosa.pyin(y16, fmin=65, fmax=400, sr=16000, frame_length=1024, hop_length=256)
                    f0 = f0_all[vf_all & np.isfinite(f0_all)]
                    rise = end_rise(y16, f0_all, vf_all)
                    pitch = float(np.std(12 * np.log2(f0 / np.median(f0)))) if len(f0) > 20 else 0.0
                    wps = n_words / (len(x) / sr)
                    takes.append({"err": err, "x": x, "sr": sr, "heard": heard, "pitch": pitch, "wps": wps, "rise": rise})
                    print(f"      take {take + 1}: wer {err:.2f} pitch {pitch:.2f} st pace {wps:.2f} w/s end {rise:+.2f} st", flush=True)
                ok = [k for k in takes if k["err"] <= 0.06] or [min(takes, key=lambda k: k["err"])]
                if declarative(text):                         # a full stop must not sound like a question
                    ok = [k for k in ok if k["rise"] <= max_rise] or [min(ok, key=lambda k: k["rise"])]
                tw = V.get("target_wps", 2.75)
                best = max(ok, key=lambda k: k["pitch"] - 2.5 * abs(k["wps"] - tw) / tw - (0.8 * max(0.0, k["rise"]) if declarative(text) else 0.0))
                x, sr = best["x"], best["sr"]
                info = {"wer": round(best["err"], 3), "heard": best["heard"], "takes": len(takes), "pitch": round(best["pitch"], 2),
                        "wps": round(best["wps"], 2), "end": round(best["rise"], 2), "source": "draft 9"}
                sf.write(cache / f"{key}.wav", x, sr)
                (cache / f"{key}.json").write_text(json.dumps(info))
            x = finish(x, sr)
            sr_out = sr
            d = len(x) / sr
            rec["lines"].append({"index": li + 1, "text": ln["text"], "start": round(t, 3), "end": round(t + d, 3)})
            pieces.append(("audio", x))
            pieces.append(("gap", air))
            t += d + air
            extra = next((v for k, v in (V.get("pause_after") or {}).items() if plain(ln["text"]).startswith(straight(k))), 0)
            if extra and li < len(s["lines"]) - 1:
                pieces.append(("gap", extra))
                t += extra
            flag = " ⚠" if info["wer"] > 0.1 else ""
            report.append(f"| {s['id']}.{li + 1} | {info['takes']} | {info['wer']:.2f}{flag} | {info.get('pitch', 0):.2f} | {info.get('wps', 0):.2f} | "
                          f"{info.get('end', 0):+.1f} | {info.get('source', '')} | {info['heard'][:110]} |")
            print(f"  {s['id']}.{li + 1:<2} takes {info['takes']}  wer {info['wer']:.2f}{flag}  pitch {info.get('pitch', 0):.2f}  pace {info.get('wps', 0):.2f}"
                  f"  end {info.get('end', 0):+.2f}  ({info.get('source', '')})", flush=True)
        rec["end"] = round(t, 3)
        timing["sections"].append(rec)
        print(f"§{s['id']} {s['tag']:28} {rec['end'] - rec['start']:6.1f}s  starts {rec['start']:6.1f}", flush=True)
    t += V["tail"]
    timing["duration"] = round(t, 3)
    timing["sample_rate"] = sr_out
    audio = [np.zeros(int(round(V["lead_in"] * sr_out)), np.float32)]
    for kind, v in pieces:
        audio.append(np.zeros(int(round(v * sr_out)), np.float32) if kind == "gap" else v)
    audio.append(np.zeros(int(round(V["tail"] * sr_out)), np.float32))
    sf.write(D / "build" / "vo.wav", np.concatenate(audio), sr_out)
    (D / "build" / "timing.json").write_text(json.dumps(timing, indent=1, ensure_ascii=False), encoding="utf-8")
    (D / "build" / "voice_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    n, out = 1, []
    for s in timing["sections"]:
        for ln in s["lines"]:
            txt = re.sub(r"\*+", "", ln["text"])
            parts = re.split(r"(?<=[.?!:,])\s+", txt) if len(txt) > 70 else [txt]
            merged = []
            for p in parts:
                if merged and (len(p) < 24 or len(merged[-1]) < 24):
                    merged[-1] += " " + p
                else:
                    merged.append(p)
            tot = sum(len(p) for p in merged)
            a = ln["start"]
            for p in merged:
                b = a + (ln["end"] - ln["start"]) * len(p) / tot
                out.append(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{p}\n")
                n += 1
                a = b
    (D / "hero_infinite_faces_v9.srt").write_text("\n".join(out), encoding="utf-8")
    print(f"duration {t:.1f}s ({int(t // 60)}:{t % 60:04.1f})")


if __name__ == "__main__":
    sys.exit(main())
