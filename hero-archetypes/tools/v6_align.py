"""Word-level timings for the draft 6 narration, so visuals land on the spoken word.

    .tts/qwen/bin/python tools/v6_align.py      → draft6/build/words.json

Each narration line is transcribed on its own (faster-whisper, word timestamps) and its words are stored with absolute times.
scenes.yaml can then say  s1.3~epic fantasy  (the moment "epic fantasy" is spoken in section 1, line 3).
"""
import json
from pathlib import Path

import librosa
import numpy as np
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "draft6"


def main():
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
    print("wrote draft6/build/words.json")


if __name__ == "__main__":
    main()
