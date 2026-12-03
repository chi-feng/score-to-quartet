# score-to-quartet

This workflow asks Suno for a solo cover of each part of a written four-part vocal score, moves each take onto the score's clock, and mixes the chosen voices. Its checks report which parts followed the score.

Demo: [Auld Lang Syne Quartet](https://claude.ai/artifact/8icEzUrSB9VYxwyCr4ynfK), four 3D heads that sing an arrangement after Will Rowsell's lead sheet. Its "Method" tab tells the short version of this page.

## Point your agent here

Give your coding agent this repository and one sentence:

> Read AGENTS.md in this repository and make a quartet recording from my score at `path/to/score.mid`, using Suno through its MCP server.

`AGENTS.md` holds the steps, the Suno settings, the thresholds for keeping a take, and what to do when a take fails. A person can follow the same steps by hand with Suno's cover feature.

## How it works

1. **Notes.** Each voice's line becomes a small notes file.
2. **Guide.** Each line is rendered as a plain recording that follows the notes exactly.
3. **Takes.** Suno covers each guide as an unaccompanied solo voice, a few takes per part.
4. **Align.** `align.py` matches a take to its guide, finds where the singer arrives on each written pitch, and stretches time between those moments so that each detected arrival falls 30 ms after the written start. Only timing changes.
5. **Audition.** `audition.py` counts the notes on the written pitch and the notes that start in time. `comp.py` can pick each phrase from the take that sings it best.
6. **Ensemble.** `unison.py` measures the gap between the first and the last voice wherever voices start a note together.
7. **Mix.** `stack.py` sets each voice's level and place, with the bass loudest, and puts all four in one reverb.

`clock.py` is for a project like the demo, where an animation recorded from the guide has to follow the new voices.

## Why the timing is fixed afterwards

A singer who is pushed hard to follow the notes sounds like a keyboard. On the demo, pitch variation inside a note fell from 44 cents on a free take to 4 or 5 cents on the most tightly controlled takes, and those singers held their sound through the rests. The takes that sound human are loose in time, so this workflow keeps them and moves their notes onto the score afterwards.

On the demo's four voices, `unison.py` measured a median gap of 77 ms between the first and the last voice at a shared note start before alignment, with 48% of the gaps over 80 ms. After alignment the median was 17 ms and 3% were over 80 ms.

## What the cover step gave

I measured the cover step on the example score after alignment. Audio influence was 0.85, except for four of the plain-guide tenor takes, which used 1.0. A note counts when it is longer than 180 ms; it is on pitch when the middle of the sung note is within 60 cents of the written pitch.

| Part | Guide | Notes on pitch, each take |
|---|---|---|
| Soprano | plain tone | 97%, 98% |
| Soprano | vocal synth | 81%, 95%, 100%, 100% |
| Alto | vocal synth | 52%, 72%, 98%, 98% |
| Bass | plain tone | 70%, 89%, 94%, 97% |
| Bass | vocal synth | 67%, 68%, 73%, 75%, 75%, 76%, 78%, 82% |
| Tenor | plain tone | 54%, 54%, 54%, 60%, 63%, 63%, 69%, 74% |
| Tenor | vocal synth | 22%, 23%, 26%, 29%, 31%, 37%, 38%, 42%, 51%, 54% |

In these runs at least one soprano, one alto and one bass take reached 95%. No tenor take did. On the two tenor takes I checked for it, about 45% of the notes were on pitch and another 45% were exactly an octave too high. Picking the best phrases from all 18 tenor takes gave a predicted 86%. Expect a low inner voice to need many takes, or to stay imperfect.

The plain-tone guide from `guide_from_notes.py` did better than the vocal synth for the two low parts, so `AGENTS.md` uses it. The alto was not tried with the plain guide. This is one song, so treat the table as a first measurement.

The demo page's own voices were not made by this cover step. Their alignment, mix and animation timing were made with these scripts.

## Requirements

Install `uv`, `ffmpeg` and the `rubberband` command, and run the commands in `AGENTS.md` from the repository root. `uv` installs the Python packages each script needs.

## Credits

The guide voices and the heads on the demo come from [CHIMERA](https://github.com/jamesondh/chimera-vocal-synth), Jameson Hodge's open-source vocal synth. Time stretching is by [Rubber Band](https://breakfastquay.com/rubberband/). The example arrangement follows Will Rowsell's lead sheet of "Auld Lang Syne".

## Licence

MIT. See `LICENSE`.
