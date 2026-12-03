# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "soundfile"]
# ///
"""Render a plain guide recording of one voice from its notes file: a soft, vowel-like tone that
holds each note for its written length. It is a timing and pitch reference, not a performance.
Any synth or a hummed recording can stand in for it, as long as it follows the notes file exactly.

    uv run scripts/guide_from_notes.py DIR VOICE        (reads DIR/VOICE.json, writes DIR/stem-VOICE.wav)
"""
import json, sys
from pathlib import Path
import numpy as np, soundfile as sf

d = json.loads((Path(sys.argv[1]) / f"{sys.argv[2]}.json").read_text())
SR = 44100
total = d["t0"] + sum(b for _, b in d["notes"]) * 60 / d["bpm"] + 1.0
y, t = np.zeros(int(total * SR)), d["t0"]
for pitch, beats in d["notes"]:
    dur = beats * 60 / d["bpm"]
    if pitch > 0:
        n = int(dur * SR); x = np.arange(n) / SR
        f = 440 * 2 ** ((pitch - 69) / 12)
        tone = sum(a * np.sin(2 * np.pi * f * k * x) for k, a in ((1, 1.0), (2, 0.5), (3, 0.28), (4, 0.12), (5, 0.06)))
        edge = min(int(0.03 * SR), n // 2)
        env = np.ones(n)
        if edge: env[:edge] = np.linspace(0, 1, edge); env[-edge:] = np.linspace(1, 0, edge)
        i = int(t * SR); y[i:i + n] += 0.25 * tone * env
    t += dur
sf.write(Path(sys.argv[1]) / f"stem-{sys.argv[2]}.wav", y.astype(np.float32), SR)
print("wrote", Path(sys.argv[1]) / f"stem-{sys.argv[2]}.wav", round(total, 1), "s")
