# /// script
# requires-python = "==3.11.*"
# dependencies = ["librosa==0.10.2.post1", "numpy<2", "soundfile", "scipy<1.14", "numba"]
# ///
"""Put a solo take on the score's clock. The script matches the take to the guide recording of the same
voice (dynamic time warping on pitch, voicing and loudness), finds where the singer arrives on each
written pitch, and has Rubber Band stretch the audio between those moments so that each detected
arrival falls 30 ms after the written start. Only timing changes. A note that had to move a long way
can warble, so listen to the result.

    uv run scripts/align.py DIR VOICE TAKE OUT.wav        (reads DIR/VOICE.json and DIR/stem-VOICE.wav)
"""
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np, librosa, soundfile as sf
from scipy.ndimage import gaussian_filter1d
src, voice, take, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
SR, HOP = 22050, 512
d = json.loads((src / f"{voice}.json").read_text())
ps = [p for p, b in d["notes"] if p > 0]; lo, hi = min(ps) - 14, max(ps) + 14
def feats(f):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(raw, dtype=np.float32)
    f0, voiced, _ = librosa.pyin(y, fmin=librosa.midi_to_hz(lo), fmax=librosa.midi_to_hz(hi), sr=SR, hop_length=HOP, frame_length=2048)
    p = np.where(voiced, librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), np.nan)
    e = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0][:len(p)]
    e = np.clip((20 * np.log10(e + 1e-6) - (20 * np.log10(np.percentile(e, 95) + 1e-6) - 45)) / 45, 0, 1)
    return p, e, len(y) / SR
p1, e1, dur1 = feats(take); p2, e2, dur2 = feats(str(src / f"stem-{voice}.wav"))
v1, v2 = ~np.isnan(p1), ~np.isnan(p2)
dp = np.abs(np.nan_to_num(p1)[:, None] - np.nan_to_num(p2)[None, :]); dp = np.minimum(dp, np.abs(dp - 12) + 0.6)   # an octave slip costs a little
both = v1[:, None] & v2[None, :]; neither = ~v1[:, None] & ~v2[None, :]
C = np.where(both, 1 - np.exp(-dp ** 2 / (2 * 0.8 ** 2)), np.where(neither, 0.2, 1.0)).astype(np.float32) + 0.3 * np.abs(e1[:, None] - e2[None, :])
if max(len(p1), len(p2)) > 2 * min(len(p1), len(p2)):
    raise SystemExit("The take and the guide differ too much in length to align. Check for long silence.")
D, wp = librosa.sequence.dtw(C=C, step_sizes_sigma=np.array([[1, 1], [1, 2], [2, 1]]), global_constraints=True, band_rad=0.08)
wp = wp[::-1]
src_of = np.full(len(p2), np.nan)
for j in np.unique(wp[:, 1]): src_of[j] = wp[wp[:, 1] == j, 0].mean()
ok = ~np.isnan(src_of); src_of = np.interp(np.arange(len(p2)), np.flatnonzero(ok), src_of[ok])
from scipy.signal import medfilt
med = np.maximum.accumulate(medfilt(src_of, 5))
# anchors only where the written line changes (a note or a rest begins), so each note is stretched evenly and vibrato is not chopped
bounds, t = [], d["t0"]
for pitch, beats in d["notes"]:
    bounds.append(t); t += beats * 60 / d["bpm"]
bounds.append(t)
OSR = 48000
Path(out).parent.mkdir(parents=True, exist_ok=True)
_tmp = tempfile.TemporaryDirectory(); tmp = _tmp.name; wav = f"{tmp}/in.wav"; tm = f"{tmp}/map.txt"
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", take, "-ac", "1", "-ar", str(OSR), wav], check=True)
n_in = sf.info(wav).frames; n_out = int(round(dur2 * OSR))
# refine: put the moment each note arrives on its pitch where the score wants it (30 ms after the written start, as the synth does)
FH = 128
raw1 = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", take, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
yf = np.frombuffer(raw1, dtype=np.float32)
ff, vf, _ = librosa.pyin(yf, fmin=librosa.midi_to_hz(lo), fmax=librosa.midi_to_hz(hi), sr=SR, hop_length=FH, frame_length=2048)
pf = np.where(vf, librosa.hz_to_midi(np.nan_to_num(ff, nan=1.0)), np.nan); tf = np.arange(len(pf)) * FH / SR
cand, t, prev, refined = [], d["t0"], 0.0, 0
for pitch, beats in d["notes"]:
    dur = beats * 60 / d["bpm"]
    if 0.2 < t < dur2 - 0.2:
        guess = float(np.interp(t * SR / HOP, np.arange(len(med)), med)) * HOP / SR
        srct, tgt, sure = guess, t, False
        if pitch > 0 and pitch != prev and dur > 0.15:
            w = np.flatnonzero((tf >= guess - 0.3) & (tf <= guess + 0.35))
            on = np.abs(pf[w] - pitch) <= 0.6
            for k in range(3, len(w) - 6):
                if on[k] and on[k:k + 6].sum() >= 4:
                    if on[k - 3:k].sum() == 0:                     # a real arrival: the pitch was elsewhere just before
                        srct, tgt, sure = float(tf[w[k]]), t + 0.03, True; refined += 1
                    break
        cand.append((srct, tgt, sure))
    prev = pitch; t += dur
# measured arrivals are trusted first; a guessed boundary is kept only where it fits between its trusted neighbours
keep = [(0.0, 0.0)]
for sa, ta, sure in cand:
    if not sure: continue
    ds, dt = sa - keep[-1][0], ta - keep[-1][1]
    if dt > 0.05 and ds > 0.02 and 0.3 <= ds / dt <= 3.3: keep.append((sa, ta))
for sa, ta, sure in cand:
    if sure: continue
    k = max(i_ for i_, a in enumerate(keep) if a[1] < ta) if any(a[1] < ta for a in keep) else None
    if k is None: continue
    left, right = keep[k], keep[k + 1] if k + 1 < len(keep) else None
    okl = ta - left[1] > 0.05 and sa - left[0] > 0.02 and 0.6 <= (sa - left[0]) / (ta - left[1]) <= 1.6
    okr = right is None or (right[1] - ta > 0.05 and right[0] - sa > 0.02 and 0.6 <= (right[0] - sa) / (right[1] - ta) <= 1.6)
    if okl and okr: keep.insert(k + 1, (sa, ta))
keep.append((min(dur1, keep[-1][0] + (dur2 - keep[-1][1])), dur2))      # after the last anchor the take plays at its own speed
keep = keep[1:]                                                        # Rubber Band starts from 0,0 itself
rows = [(min(int(round(sa * OSR)), n_in - 1), min(int(round(ta * OSR)), n_out - 1)) for sa, ta in keep]
rows = [r for k, r in enumerate(rows) if r[0] > 0 and r[1] > 0 and (k == 0 or (r[0] > rows[k - 1][0] and r[1] > rows[k - 1][1]))]
Path(tm).write_text("".join(f"{s} {t}\n" for s, t in rows))
subprocess.run(["rubberband", "-3", "-q", "--timemap", tm, "-D", f"{dur2:.4f}", wav, out], check=True)
ka = np.array([(0.0, 0.0), *keep]); ratio = np.diff(ka[:, 0]) / np.diff(ka[:, 1])
moved = np.abs((ka[:, 0] - np.median(ka[:, 0] - ka[:, 1])) - ka[:, 1])
print(json.dumps(dict(take=Path(take).name, voice=voice, in_s=round(dur1, 1), out_s=round(sf.info(out).duration, 1), anchors=len(rows),
      bounds=len(bounds), refined=refined, moved_median_ms=round(float(np.median(moved)) * 1000), moved_p90_ms=round(float(np.percentile(moved, 90)) * 1000), stretch_p5=round(float(np.percentile(ratio, 5)), 2), stretch_p95=round(float(np.percentile(ratio, 95)), 2))), flush=True)
