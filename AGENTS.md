# Instructions for an agent

You are helping someone turn a written four-part vocal score into a recording in which Suno sings each part as a solo voice and the four voices start their notes together. Read this file to the end before you start. Run every command from the repository root.

## What you need

- `uv`, `ffmpeg` and the `rubberband` command on the machine.
- Suno with four abilities: upload audio, make a cover of an uploaded clip, wait for a clip, and download it. Suno's MCP server and its HTTP API both have them.
- From the person: the score as MIDI (one file per voice, or one file with a track per voice), the words each voice sings, and whether each voice is female or male.

## Agree on the spend first

Four takes for each of four voices is 16 generations. Tell the person that number, and ask for the most takes they will pay for per voice. Do not order a take beyond what they approved. Twelve takes for one voice is the limit of this workflow.

## The working folder

```sh
mkdir -p work/takes work/aligned
```

The scripts name the voices `sop`, `alto`, `tenor` and `bass`. For each voice the folder holds:

- `work/VOICE.json`, the notes file: `{"t0": 0.0, "bpm": 60, "notes": [[midi pitch, beats], ...]}`. `t0` is the time before the sequence begins, and a pitch of 0 is a rest.
- `work/stem-VOICE.wav`, the guide: a recording of that voice alone that follows the notes file exactly.

## Steps

1. **Notes.** `uv run scripts/notes_from_midi.py SCORE.mid work/VOICE.json [TRACK_INDEX]`. For a file with several tracks, give the zero-based index of this voice's track; the script lists the tracks that have notes when you leave the index out. A line must be one voice with no chords. Check that each file's note count matches the part.
2. **Guides.** `uv run scripts/guide_from_notes.py work VOICE` renders a plain guide. Use it unless the person brings guide recordings that match the notes files' timing exactly. For a score longer than about three minutes, align a guide against itself first; if the machine runs out of memory, cut all four parts at the same score times.
3. **Takes.** Make a small upload file, `ffmpeg -i work/stem-sop.wav -ac 1 -b:a 48k work/guide-sop.mp3`, upload it, and ask Suno for covers of it with these settings:
   - style: `a cappella, solo voice, solo <female or male> vocal, <soprano, alto, tenor or bass>, unaccompanied voice`, with the two bracketed terms filled in for this part
   - styles to avoid: `choir, backing vocals`
   - lyrics: that voice's words
   - audio influence: 0.85
   - duration: the guide's length in seconds

   Keep the style to words that describe one voice. Wait for each cover to finish and download it as `work/takes/VOICE-N.mp3`.
4. **Align.** `uv run scripts/align.py work VOICE work/takes/VOICE-N.mp3 work/aligned/VOICE-N.wav`. A cover starts and breathes at its own times, so a take always measures badly before this step. Never judge a take before you align it.
5. **Audition.** `uv run scripts/audition.py work work/audition-VOICE-1.jsonl VOICE=work/aligned/VOICE-1.wav VOICE=work/aligned/VOICE-2.wav ...`. Use a new output file for each round. Per take it prints the share of scored notes on the written pitch (`on_pitch`), the share that start within 80 ms of the take's typical start offset (`within_80ms`), and how many notes were scored out of how many are written.
   - Keep a single take with `on_pitch` of 0.95 or more: copy it to `work/aligned/VOICE.wav`.
   - Otherwise run `uv run scripts/comp.py work VOICE work/aligned/VOICE.wav work/aligned/VOICE-*.wav`. It picks each phrase from the take that sings it best, joins them in the rests, and lists the notes it expects to be still wrong. Audition `work/aligned/VOICE.wav` and use that measured score.
   - Treat 0.90 as the floor for a joined line. Below it, tell the person which notes fail and what another round of takes costs, and order more only if they agree.
   - A tenor or other low inner voice often fails this step: the cover sings the right note names an octave too high. The README's table shows what was measured. Tell the person as soon as you see it, and let them decide whether to keep going.
6. **Check the ensemble.** `uv run scripts/unison.py work work/unison.json sop=work/aligned/sop.wav alto=work/aligned/alto.wav tenor=work/aligned/tenor.wav bass=work/aligned/bass.wav`. It reports the gap between the first and the last voice at each moment where voices start a note together, and how many of those moments it could measure. As working targets, use a median gap under 30 ms and fewer than one gap in ten over 80 ms. If many shared starts were not measured, say which voices were missing.
7. **Mix.** Copy `example/plan.json`, set `seconds` to the length of this score with room for the last release, and run `uv run scripts/stack.py work/plan.json work/quartet`. It writes `work/quartet.wav` and `work/quartet.mp3`.
8. **Report.** Give the person the measured pitch, timing and note counts, and the mix. Ask them to listen and to judge the words, the tone and the blend, which the numbers do not cover.

## If the person also has an animation timed to the guide

Run `unison.py` once on the four guides (`work/guide-unison.json`) and once on the four chosen voices (`work/unison.json`). Then `python3 scripts/clock.py work/guide-unison.json work/unison.json show.json SECONDS` adds a clock to each voice in an existing `show.json`, whose `voices` array holds four objects in the order soprano, alto, tenor, bass. `SECONDS` is the length both recordings share.

## What goes wrong

- **A take that sounds like a keyboard.** In the measurements behind this workflow, the more tightly a singer was made to follow the notes, the flatter the singing got. Prefer a freer take and let `align.py` fix the timing.
- **A part that jumps octaves.** Low parts do this in covers. More takes and `comp.py` help a little. Do not shift a take by an octave to repair it.
- **Instruments or extra singers in a take.** Check the style for a word that is not about one voice, and listen to every take you keep.
- **A warble on one note.** `align.py` stretched that note a long way. Compare with the original take, and pick that phrase from another take with `comp.py`.
