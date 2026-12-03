"""Retime an animation that was recorded from the guide, so that it follows a new recording of the
same music. unison.py lists each voice's note arrivals and releases in the guide and in the new
recording; this pairs them up as [time in the new recording, time in the guide]. A player shows, at
each moment of the new audio, the guide's animation frame for the paired guide time.

    python3 scripts/clock.py GUIDE_UNISON.json NEW_UNISON.json SHOW.json SECONDS [FIELD]

SHOW.json must exist and hold {"voices": [...]} with four objects in the order soprano, alto, tenor,
bass. Each gets FIELD (default "clock"). SECONDS is the length both recordings share.
"""
import json, sys
from pathlib import Path
guide = json.loads(Path(sys.argv[1]).read_text())["arrivals"]; new = json.loads(Path(sys.argv[2]).read_text())["arrivals"]
show_path = Path(sys.argv[3]); show = json.loads(show_path.read_text()); end = float(sys.argv[4])
FIELD = sys.argv[5] if len(sys.argv) > 5 else "clock"
ORDER = ["sop", "alto", "tenor", "bass"]
for i, v in enumerate(ORDER):
    pairs = []
    for g, n in zip(guide[v], new[v], strict=True):
        if abs(g["t"] - n["t"]) > 1e-6: raise SystemExit(f"The two files list different notes for {v}.")
        for key in ("arrive", "release"):
            if g.get(key) is not None and n.get(key) is not None and abs(g[key] - n[key]) < 0.6: pairs.append((n[key], g[key]))
    pairs.sort()
    keep = [(0.0, 0.0)]
    for a, b in pairs:                       # both clocks must keep moving forward
        if a - keep[-1][0] >= 0.04 and b - keep[-1][1] >= 0.04: keep.append((a, b))
    keep = [k for k in keep if k[0] < end - 0.5 and k[1] < end - 0.5] + [(end, end)]
    show["voices"][i][FIELD] = [[round(a, 3), round(b, 3)] for a, b in keep]
    off = sorted(abs(a - b) * 1000 for a, b in keep[1:-1])
    print(v, "pairs", len(off), "| the animation was off by a median of", round(off[len(off) // 2]) if off else "n/a", "ms, at worst", round(off[-1]) if off else "n/a", "ms")
show_path.write_text(json.dumps(show))
