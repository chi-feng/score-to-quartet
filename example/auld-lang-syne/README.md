# Example: Auld Lang Syne

The four notes files (`sop.json`, `alto.json`, `tenor.json`, `bass.json`) and the words each voice sings (`lyrics.json`) for the quartet on the demo page. The arrangement follows Will Rowsell's lead sheet. The pitches carry small tuning offsets from the synth that sang the demo's guide; the scripts allow 60 cents either way.

To start from these files:

```sh
mkdir -p work/takes work/aligned
cp example/auld-lang-syne/*.json work/
for voice in sop alto tenor bass; do
  uv run scripts/guide_from_notes.py work "$voice"
done
```
