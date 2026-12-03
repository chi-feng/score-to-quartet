# /// script
# requires-python = "==3.11.*"
# dependencies = ["librosa==0.10.2.post1", "numpy<2", "soundfile", "scipy<1.14", "pyloudnorm"]
# ///
"""Make one line from several aligned takes of the same voice: stay on the most accurate take, and
where it misses notes in a phrase, take that phrase from the take that sings it best. Joins fall in
the rests between phrases. Run it only on takes that align.py has put on the score's clock.

    uv run scripts/comp.py DIR VOICE OUT.wav ALIGNED_TAKE.wav ...

Prints which take sings which phrase, the predicted share on pitch and the notes it expects to be
still wrong. Run audition.py on OUT.wav for the measured result.
"""
import json, subprocess, sys
from pathlib import Path
import numpy as np, librosa, soundfile as sf, pyloudnorm as pyln

src, voice, out, files = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4:]
d = json.loads((src / f"{voice}.json").read_text())
t, notes, cuts, phrase = d["t0"], [], [0.0], 0
for pitch, beats in d["notes"]:
    dur = beats * 60 / d["bpm"]
    if pitch > 0:
        if dur > 0.18: notes.append((t, t + dur, float(pitch), phrase))
    elif dur >= 0.08 and notes and notes[-1][3] == phrase:
        cuts.append(t + dur / 2); phrase += 1           # a rest ends the phrase; the join sits in its middle
    t += dur
if not notes: raise SystemExit("No pitched note longer than 180 ms can be scored.")
total = t + 2.5; cuts.append(total); n_phr = len(cuts) - 1
lo, hi = min(n[2] for n in notes) - 14, max(n[2] for n in notes) + 14
SR, HOP, OSR = 22050, 256, 48000
wrong, audio, meter = {}, {}, pyln.Meter(OSR)
for f in files:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(raw, dtype=np.float32)
    f0, vd, _ = librosa.pyin(y, fmin=librosa.midi_to_hz(lo), fmax=librosa.midi_to_hz(hi), sr=SR, hop_length=HOP, frame_length=2048)
    m = np.where(vd, librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), np.nan); tt = np.arange(len(m)) * HOP / SR
    bad = set()
    for i, (a, b, p, _) in enumerate(notes):
        x = m[(tt >= a + 0.1) & (tt <= b - 0.03)]; x = x[~np.isnan(x)]
        if len(x) < 3 or abs(np.median(x) - p) > 0.6: bad.add(i)
    wrong[f] = bad
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f, "-ac", "1", "-ar", str(OSR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
    x = np.pad(x, (0, max(0, int(total * OSR) - len(x))))[:int(total * OSR)]
    loud = meter.integrated_loudness(x)
    if not np.isfinite(loud): raise SystemExit(f"{f} is silent.")
    audio[f] = x * 10 ** ((-23 - loud) / 20)
primary = min(files, key=lambda f: len(wrong[f]))
in_phrase = [{i for i, n in enumerate(notes) if n[3] == p} for p in range(n_phr)]
choice = []
for p in range(n_phr):
    # fewest wrong notes first; then stay with the primary take, then with a singer already heard
    choice.append(min(files, key=lambda f: (len(wrong[f] & in_phrase[p]), f != primary, f not in choice, len(wrong[f]))))
y = np.zeros(int(total * OSR)); X = int(0.03 * OSR)
for p in range(n_phr):
    a, b = int(cuts[p] * OSR), int(cuts[p + 1] * OSR)
    w = np.zeros(len(y)); s, e = max(0, a - X // 2), min(len(y), b + X // 2)
    w[s:e] = 1.0
    if p > 0: w[s:s + X] = np.linspace(0, 1, X)
    if p < n_phr - 1: w[e - X:e] = np.linspace(1, 0, X)
    y += w * audio[choice[p]]
Path(out).parent.mkdir(parents=True, exist_ok=True)
sf.write(out, y, OSR, subtype="PCM_24")
left = sorted(i for p in range(n_phr) for i in (wrong[choice[p]] & in_phrase[p]))
print(json.dumps({"voice": voice, "phrases": n_phr, "takes_used": sorted({Path(c).name for c in choice}), "switches": sum(1 for i in range(1, n_phr) if choice[i] != choice[i - 1]),
                  "predicted_on_pitch": round(1 - len(left) / len(notes), 3),
                  "missed_notes": [{"start_s": round(notes[i][0], 2), "midi": notes[i][2]} for i in left], "single_take_on_pitch": {Path(f).name: round(1 - len(wrong[f]) / len(notes), 3) for f in files},
                  "plan": [Path(c).name for c in choice]}))
