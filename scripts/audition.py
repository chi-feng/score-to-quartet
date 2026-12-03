# /// script
# requires-python = "==3.11.*"
# dependencies = ["librosa==0.10.2.post1", "numpy<2", "soundfile", "scipy<1.14"]
# ///
"""Measure aligned takes of one or more voices against the score. Per take: the share of scored notes
within 60 cents of the written pitch (`on_pitch`), the share that start within 80 ms of the take's own
typical start offset (`within_80ms`, with that offset as `start_median_ms`), the level in the rests,
the pitch variation inside a note (`vibrato_cents`) and the brightness. Only notes longer than 180 ms
are scored; `scored_notes` and `written_notes` say how many that is.

    uv run scripts/audition.py DIR OUT.jsonl VOICE=FILE ...

OUT.jsonl is written afresh on every run.
"""
import json, subprocess, sys
from pathlib import Path
import numpy as np, librosa
src, out = Path(sys.argv[1]), Path(sys.argv[2])
SR, HOP = 22050, 128
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("")
for spec in sys.argv[3:]:
    v, f = spec.split("=")
    d = json.loads((src / f"{v}.json").read_text()); notes, allnotes, t = [], [], d["t0"]
    for pitch, beats in d["notes"]:
        dur = beats * 60 / d["bpm"]
        if pitch > 0: allnotes.append((t, t + dur))
        if pitch > 0 and dur > 0.18: notes.append((t, t + dur, float(pitch)))
        t += dur
    if not notes: raise SystemExit(f"{v}: no pitched note longer than 180 ms can be scored.")
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(raw, dtype=np.float32)
    lo, hi = min(n[2] for n in notes) - 14, max(n[2] for n in notes) + 14
    f0, voiced, _ = librosa.pyin(y, fmin=librosa.midi_to_hz(lo), fmax=librosa.midi_to_hz(hi), sr=SR, hop_length=HOP, frame_length=2048)
    m = np.where(voiced, librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), np.nan); times = np.arange(len(m)) * HOP / SR
    on, ok, vib = [], 0, []
    for a, b, p in notes:
        idx = np.flatnonzero((times >= a - 0.3) & (times <= b + 0.3) & (np.abs(m - p) <= 0.6))
        body = m[(times >= a + 0.12) & (times <= b - 0.06)]; body = body[~np.isnan(body)]
        if len(body) >= 5 and abs(np.median(body) - p) <= 0.6:
            ok += 1; vib.append(np.std(body) * 100)
        if len(idx) >= 5: on.append((times[idx[0]] - a) * 1000)
    on = np.array(on, dtype=float); med = float(np.median(on)) if on.size else 0.0
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=HOP)[0]; rt = np.arange(len(rms)) * HOP / SR
    sing = np.zeros(len(rms), bool); rest = (rt > allnotes[0][0]) & (rt < allnotes[-1][1])
    for a, b in allnotes:
        sing |= (rt >= a + 0.05) & (rt <= b - 0.05); rest &= ~((rt >= a - 0.12) & (rt <= b + 0.25))
    rest_db = float(20 * np.log10((np.sqrt(np.mean(rms[rest] ** 2)) + 1e-9) / (np.sqrt(np.mean(rms[sing] ** 2)) + 1e-9))) if rest.sum() > 20 else None
    cen = librosa.feature.spectral_centroid(y=y, sr=SR, n_fft=2048, hop_length=HOP)[0]
    row = dict(take=Path(f).name, voice=v, on_pitch=round(ok / len(notes), 3), within_80ms=round(float(np.count_nonzero(np.abs(on - med) <= 80)) / len(notes), 3),
               start_median_ms=round(med) if on.size else None, rest_noise_db=None if rest_db is None else round(rest_db, 1), scored_notes=len(notes), written_notes=len(allnotes), vibrato_cents=round(float(np.median(vib))) if vib else None,
               brightness_hz=round(float(np.median(cen[sing[:len(cen)]]))), seconds=round(len(y) / SR, 1))
    with out.open("a") as fh: fh.write(json.dumps(row) + "\n")
    print(json.dumps(row), flush=True)
