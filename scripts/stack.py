# /// script
# requires-python = "==3.11.*"
# dependencies = ["numpy<2", "soundfile", "pedalboard", "pyloudnorm", "scipy<1.14"]
# ///
"""Stack solo takes of the four lines into one close, wide quartet mix.

    uv run scripts/stack.py PLAN.json OUT_BASENAME

PLAN.json: {"seconds": length of the mix, "voices": [{"voice": "sop", "file": "...", "lag_s": 0.05, "pan": -0.3, "gain_db": 0}, ...]}
Optional plan fields: "wet" and "room" (the shared reverb), "rest_gate" {"render_dir", "db"} (turn each
voice down where its written line rests) and "phrase_shape" {"render_dir", "db"} (one swell per phrase
of the soprano line, applied to all voices together). See example/plan.json.
A voice may appear twice (a double): give the two takes opposite pans.
Each take is summed to mono, moved by its measured lag so the four share one clock, cleaned below
its range, levelled to the same loudness and placed by pan; then the stereo mix gets one shared
reverb and light compression. File paths in the plan are read from the working directory.
"""
import json, subprocess, sys
from pathlib import Path
import numpy as np, soundfile as sf, pyloudnorm as pyln
from pedalboard import Pedalboard, HighpassFilter, Compressor, Reverb, PeakFilter, HighShelfFilter

SR = 48000
plan = json.loads(Path(sys.argv[1]).read_text())
n = int(plan['seconds'] * SR)        # the length of the mix, with the last release and the fade
HP = {'sop': 170, 'alto': 140, 'tenor': 95, 'bass': 55}
meter = pyln.Meter(SR)
bus = np.zeros((2, n), dtype=np.float64)
for v in plan['voices']:
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', v['file'], '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32).astype(np.float32)
    shift = int(round(-v.get('lag_s', 0) * SR))          # a late take (positive lag) moves earlier
    x = np.concatenate([np.zeros(max(0, shift), np.float32), x[max(0, -shift):]])
    x = np.pad(x, (0, max(0, n - len(x))))[:n]
    if plan.get('rest_gate'):
        # turn the voice down where its written line rests, so breaths and mouth noise between phrases recede
        g = plan['rest_gate']; d = json.loads((Path(g['render_dir']) / f"{v['voice']}.json").read_text())
        env, t = np.full(n, 10 ** (-g.get('db', 18) / 20), np.float32), d['t0']
        for pitch, beats in d['notes']:
            dur = beats * 60 / d['bpm']
            if pitch > 0: env[max(0, int((t - 0.07) * SR)):int((t + dur + 0.14) * SR)] = 1.0
            t += dur
        k = int(0.04 * SR); env = np.convolve(env, np.ones(k, np.float32) / k, mode='same')
        x = x * env
    chain = [HighpassFilter(HP[v['voice']]), PeakFilter(300, gain_db=-1.5, q=1.0)]
    if v.get('shelf_db'): chain.append(HighShelfFilter(6500, gain_db=v['shelf_db']))
    x = Pedalboard(chain + [Compressor(threshold_db=-22, ratio=2.5, attack_ms=12, release_ms=140)])(x[None, :], SR)[0]
    loud = meter.integrated_loudness(x.astype(np.float64))
    if not np.isfinite(loud): raise SystemExit(f"{v['file']} is silent.")
    x = x * 10 ** ((-23 + v.get('gain_db', 0) - loud) / 20)
    th = (v.get('pan', 0) + 1) * np.pi / 4               # constant-power pan
    bus[0] += np.cos(th) * x; bus[1] += np.sin(th) * x
if plan.get('phrase_shape'):
    # the soprano's phrases set one gain curve for all voices: a swell toward the later middle, then a taper
    g = plan['phrase_shape']; d = json.loads((Path(g['render_dir']) / 'sop.json').read_text())
    spans, t, start, last = [], d['t0'], None, None
    for pitch, beats in d['notes']:
        dur = beats * 60 / d['bpm']
        if pitch > 0:
            if start is None: start = t
            last = t + dur
        elif dur >= 0.2 and start is not None:
            spans.append((start, last)); start = None
        t += dur
    if start is not None: spans.append((start, last))
    env = np.zeros(n)
    for a_, b_ in spans:
        i, j = int(a_ * SR), min(n, int(b_ * SR)); x_ = np.linspace(0, 1, max(2, j - i))
        peak = 0.6
        arc = np.where(x_ < peak, np.sin(0.5 * np.pi * x_ / peak), np.cos(0.5 * np.pi * (x_ - peak) / (1 - peak)) ** 0.7)
        env[i:j] = (arc[:j - i] - 1) * g.get('db', 2.0)
    k = int(0.15 * SR); env = np.convolve(env, np.ones(k) / k, mode='same')
    bus *= 10 ** (env / 20)
dry = bus.astype(np.float32)
wet = Pedalboard([Reverb(room_size=plan.get('room', 0.32), damping=0.55, wet_level=1.0, dry_level=0.0, width=1.0)])(dry, SR)
mix = dry + plan.get('wet', 0.16) * wet
mix = Pedalboard([HighShelfFilter(9000, gain_db=1.0), Compressor(threshold_db=-16, ratio=1.8, attack_ms=25, release_ms=220)])(mix, SR)
loud = meter.integrated_loudness(mix.T.astype(np.float64))
mix = mix * 10 ** ((-16 - loud) / 20)
mix = np.tanh(mix / 0.89) * 0.89
fade = int(0.4 * SR); mix[:, -fade:] *= np.linspace(1, 0, fade)
out = sys.argv[2]
Path(out).parent.mkdir(parents=True, exist_ok=True)
sf.write(out + '.wav', mix.T, SR, subtype='PCM_24')
subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', out + '.wav', '-c:a', 'libmp3lame', '-b:a', '192k', out + '.mp3'], check=True)
print('wrote', out + '.mp3', 'LUFS', round(meter.integrated_loudness(mix.T.astype(np.float64)), 1), 'peak', round(float(np.abs(mix).max()), 3))
