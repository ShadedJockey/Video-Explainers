"""Draft 8 narration in your cloned voice (Qwen3-TTS Base, voice cloning), one line at a time, with a speech check.

    .tts/qwen/bin/python tools/v8_voice.py          (./render.sh v8-voice)
    .tts/qwen/bin/python tools/v8_voice.py --dry    (list which lines are new and which are already narrated)

Reads draft8/narration.md and the `voice:` section of draft8/config.yaml. Every line is generated `max_takes` times
and each take is transcribed with faster-whisper and compared with the script. Of the word-perfect takes, the one with
the most expressive reading is kept: the widest pitch movement, at a pace close to `target_wps` (a slightly unhurried,
more lyrical delivery than draft 7). Every line ends with a short fade and a little air, so no ending sounds clipped.

Writes draft8/build/vo.wav, draft8/build/timing.json, draft8/build/voice_report.md and draft8/hero_infinite_faces_v8.srt.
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
D = ROOT / "draft8"
CFG = yaml.safe_load((D / "config.yaml").read_text())
V = CFG["voice"]
CACHES = [D / "build" / "vo_lines"]                 # every line is narrated afresh for draft 8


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
    print(f"{len(plan)} lines: {n_new} to narrate, {len(plan) - n_new} already narrated for draft 8")
    if dry:
        for si, li, key, c in plan:
            src = "new" if c is None else "draft 8"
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
    report = ["# Voice report (draft 8)", "", f"Engine: {tag}. WER = share of words the speech check heard differently from the script. "
              "Pitch = spread of the reading's pitch in semitones (more = more expressive). Pace = words per second.", "",
              "| Line | Takes | WER | Pitch | Pace | Heard |", "|---|---|---|---|---|---|"]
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
            if src is not None:
                if src != cache:
                    shutil.copy2(src / f"{key}.wav", cache / f"{key}.wav")
                    shutil.copy2(src / f"{key}.json", cache / f"{key}.json")
                    info = json.loads((src / f"{key}.json").read_text())
                    info["source"] = "draft 6"
                    (cache / f"{key}.json").write_text(json.dumps(info))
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
                    f0, vf, _ = librosa.pyin(y16, fmin=65, fmax=400, sr=16000, frame_length=1024, hop_length=256)
                    f0 = f0[vf & np.isfinite(f0)]
                    pitch = float(np.std(12 * np.log2(f0 / np.median(f0)))) if len(f0) > 20 else 0.0
                    wps = n_words / (len(x) / sr)
                    takes.append({"err": err, "x": x, "sr": sr, "heard": heard, "pitch": pitch, "wps": wps})
                    print(f"      take {take + 1}: wer {err:.2f} pitch {pitch:.2f} st pace {wps:.2f} w/s", flush=True)
                ok = [k for k in takes if k["err"] <= 0.06] or [min(takes, key=lambda k: k["err"])]
                tw = V.get("target_wps", 2.75)
                best = max(ok, key=lambda k: k["pitch"] - 2.5 * abs(k["wps"] - tw) / tw)
                x, sr = best["x"], best["sr"]
                info = {"wer": round(best["err"], 3), "heard": best["heard"], "takes": len(takes), "pitch": round(best["pitch"], 2),
                        "wps": round(best["wps"], 2), "source": "draft 8"}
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
            report.append(f"| {s['id']}.{li + 1} | {info['takes']} | {info['wer']:.2f}{flag} | {info.get('pitch', 0):.2f} | {info.get('wps', 0):.2f} | {info['heard'][:110]} |")
            print(f"  {s['id']}.{li + 1:<2} takes {info['takes']}  wer {info['wer']:.2f}{flag}  pitch {info.get('pitch', 0):.2f}  pace {info.get('wps', 0):.2f}", flush=True)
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
    (D / "hero_infinite_faces_v8.srt").write_text("\n".join(out), encoding="utf-8")
    print(f"duration {t:.1f}s ({int(t // 60)}:{t % 60:04.1f})")


if __name__ == "__main__":
    sys.exit(main())
