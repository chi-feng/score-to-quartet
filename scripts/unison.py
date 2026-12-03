# /// script
# requires-python = "==3.11.*"
# dependencies = ["librosa==0.10.2.post1", "numpy<2", "soundfile", "scipy<1.14"]
# ///
"""Do the voices start their notes together? For every written moment where two or more voices begin
a note (within 10 ms of each other in the score), the script finds when each voice arrives on its
pitch and reports the gap between the first and the last. It also writes every arrival and release,
which clock.py uses to retime an animation.

    uv run scripts/unison.py DIR OUT.json VOICE=FILE[@LAG_S] ...

Only notes longer than 150 ms that change pitch are measured. `shared_starts` counts the moments in
the score, `measured` the ones where at least two voices were detected, and `complete` the ones
where every voice that starts there was detected.
"""
import json, subprocess, sys
from pathlib import Path
import numpy as np, librosa
src, out = Path(sys.argv[1]), Path(sys.argv[2])
SR, HOP = 22050, 128
def arrivals(voice, f, lag):
    d = json.loads((src / f"{voice}.json").read_text())
    ps = [p for p, b in d["notes"] if p > 0]; lo, hi = min(ps) - 14, max(ps) + 14
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(raw, dtype=np.float32)
    f0, vd, _ = librosa.pyin(y, fmin=librosa.midi_to_hz(lo), fmax=librosa.midi_to_hz(hi), sr=SR, hop_length=HOP, frame_length=2048)
    p = np.where(vd, librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), np.nan); tt = np.arange(len(p)) * HOP / SR - lag
    rows, t, prev = [], d["t0"], 0.0
    seq = d["notes"]
    for n_i, (pitch, beats) in enumerate(seq):
        dur = beats * 60 / d["bpm"]
        if pitch > 0 and dur > 0.15:
            got = None
            if pitch != prev:
                w = np.flatnonzero((tt >= t - 0.25) & (tt <= t + 0.32)); on = np.abs(p[w] - pitch) <= 0.6
                for k in range(len(w) - 6):
                    if on[k] and on[k:k + 6].sum() >= 4:
                        if k >= 3 and on[k - 3:k].sum() == 0: got = float(tt[w[k]])   # a real arrival: the pitch was elsewhere just before
                        break
            rel = None
            nxt = seq[n_i + 1] if n_i + 1 < len(seq) else (0, 9)
            if nxt[0] <= 0 and nxt[1] * 60 / d["bpm"] >= 0.15:                 # a rest follows: when does the voice let go?
                w = np.flatnonzero((tt >= t + dur - 0.5) & (tt <= t + dur + min(0.9, nxt[1] * 60 / d["bpm"]))); on = np.abs(p[w] - pitch) <= 0.6
                ks = [k for k in range(5, len(w)) if on[k] and on[k - 5:k + 1].sum() >= 4]
                if ks: rel = float(tt[w[ks[-1]]])
            rows.append(dict(t=round(t, 4), end=round(t + dur, 4), pitch=pitch, arrive=None if got is None else round(got, 4), release=None if rel is None else round(rel, 4)))
        prev = pitch; t += dur
    return rows
res = {}
for spec in sys.argv[3:]:
    v, f = spec.split("="); lag = 0.0
    if "@" in f: f, lag = f.rsplit("@", 1); lag = float(lag)
    res[v] = arrivals(v, f, lag)
events = sorted((r["t"], v, r["arrive"]) for v, rows in res.items() for r in rows)
groups = []                                              # [score time, {voice: arrival offset or None}]
for t, v, arrive in events:
    if not groups or t - groups[-1][0] > 0.010 or v in groups[-1][1]: groups.append([t, {}])
    groups[-1][1][v] = None if arrive is None else arrive - groups[-1][0]
shared = [(t, g) for t, g in groups if len(g) >= 2]
chords = [(t, {v: o for v, o in g.items() if o is not None}) for t, g in shared]
chords = [(t, g) for t, g in chords if len(g) >= 2]
gaps = np.array([(max(g.values()) - min(g.values())) * 1000 for t, g in chords])
def med(xs): return round(float(np.median(xs))) if len(xs) else None
summary = dict(shared_starts=len(shared), measured=len(chords), complete=sum(1 for t, g in shared if all(o is not None for o in g.values())),
               median_ms=med(gaps), p90_ms=round(float(np.percentile(gaps, 90))) if len(gaps) else None, over_80ms=round(float(np.mean(gaps > 80)), 2) if len(gaps) else None,
               per_voice={v: dict(found=sum(r["arrive"] is not None for r in rows), notes=len(rows), median_ms=med([(r["arrive"] - r["t"]) * 1000 for r in rows if r["arrive"] is not None])) for v, rows in res.items()},
               worst=[dict(t=round(t, 2), gap_ms=round((max(g.values()) - min(g.values())) * 1000), offsets_ms={v: round(o * 1000) for v, o in g.items()}) for t, g in sorted(chords, key=lambda c: -(max(c[1].values()) - min(c[1].values())))[:8]])
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(dict(summary=summary, arrivals=res), indent=1))
print(json.dumps(summary, indent=1))
