# /// script
# requires-python = ">=3.11"
# dependencies = ["mido"]
# ///
"""Turn one voice of a MIDI file into the notes file the other scripts read.

    uv run scripts/notes_from_midi.py SCORE.mid work/VOICE.json [TRACK_INDEX]

A file with one pitched track needs no index. For a file with several, give the zero-based index
of the track that holds this voice; run the script without an index to see which tracks have notes.

The notes file is {"t0": 0.0, "bpm": 60, "notes": [[midi pitch, seconds], ...]}: `t0` is the time
before the sequence begins, a pitch of 0 is a rest, and with bpm 60 a beat is a second, so the times
are the MIDI file's own clock. The line must be one voice: two notes may not sound at once.
"""
import json, sys
from pathlib import Path
import mido

mid = mido.MidiFile(sys.argv[1])
pitched = [i for i, tr in enumerate(mid.tracks) if any(m.type == "note_on" and m.velocity > 0 for m in tr)]
if len(sys.argv) > 3:
    chosen = int(sys.argv[3])
elif len(pitched) == 1:
    chosen = pitched[0]
else:
    raise SystemExit(f"This file has notes on tracks {pitched}. Give the track index of this voice as the last argument.")
if chosen not in pitched:
    raise SystemExit(f"Track {chosen} has no notes. Tracks with notes: {pitched}")
for i, tr in enumerate(mid.tracks):                 # keep every track's tempo changes, only this track's notes
    if i != chosen:
        for j, m in enumerate(tr):
            if m.type in ("note_on", "note_off"): tr[j] = mido.MetaMessage("marker", time=m.time)
t, on, spans = 0.0, {}, []
for msg in mid:                                     # iterating a MidiFile yields delta times in seconds
    t += msg.time
    if msg.type == "note_on" and msg.velocity > 0:
        if on: raise SystemExit(f"Two notes sound at once at {t:.2f} s. A voice must be a single line.")
        on[msg.note] = t
    elif msg.type in ("note_off", "note_on") and msg.note in on:
        spans.append((on.pop(msg.note), t, msg.note))
if on or not spans:
    raise SystemExit("The track must hold complete notes (each note-on with its note-off).")
notes, clock = [], 0.0
for a, b, pitch in spans:
    if a - clock > 1e-4: notes.append([0, round(a - clock, 4)])
    notes.append([pitch, round(b - a, 4)])
    clock = b
if t - clock > 1e-4: notes.append([0, round(t - clock, 4)])
out = Path(sys.argv[2]); out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"t0": 0.0, "bpm": 60, "notes": notes}))
print(out, "track", chosen, "notes", len(spans), "seconds", round(t, 2))
