# Effects

Read this whole file when the edit plan offers an effect, and again
before making one. `CLAUDE.md` still applies where this file is silent;
the creator's saved preferences in `design.md` win over the defaults
here. Each effect says how to make it in Palmier Pro and in HyperFrames.

Palmier keyframe rows count from the clip's own start, not the timeline.
Motion keyframes override static transforms. `inspect_timeline` frames
have a 0-1 grid. Check the pictures as well as the numbers. Always run
`keyframes.py` and send its rows as printed; never type or edit keyframe
rows. For wipes, remove only the `clip` routing key before the call.

HyperFrames: each video needs a unique id and its own `data-start`,
`data-duration` and `data-media-start`. Put it in an untimed wrapper
(position absolute, inset 0), with no `data-start` on the wrapper.
Move and scale the wrapper, never its video; only the whip's blur
variable is set on the video. Use no timers or onUpdate callbacks.
Run `lint` and fix every error before rendering. Look at the
render and use `snapshot --at <times>` to inspect effect frames.

## Punch-in on jump cuts

For cuts inside one talking take, punch in on every other piece by
default. `Punch-in: no` in `design.md` turns this off.

Palmier: split the take with `split_clips` using trackIndex and frames.
On each punched piece, make two `set_keyframes` calls, adding projectId,
timelineId and clipId to each:

```json
{"property":"scale","keyframes":[[0,1.15,1.15,"hold"]]}
{"property":"position","keyframes":[[0,-0.075,-0.075,"hold"]]}
```

HyperFrames: use `tl.set("#<wrapper>", {scale: 1.15}, <cut time>)`
on the untimed wrapper for each punched piece.
Inspect a frame: it must fill the frame, without stretch or empty edges.

## Whip pan

Offer between shots of different places or moments.

Palmier: run these from the Reels folder. Replace `<clip-frames>`
with the number of frames clip A lasts on the timeline:

```sh
.tools/run python tools/effects/keyframes.py whip-out <clip-frames>
.tools/run python tools/effects/keyframes.py whip-in
```

When the outgoing piece is punched in, pass its scale:
`whip-out <frames> 1.15`; its rows replace the punch-in rows.
When the incoming piece is punched in, pass its scale: `whip-in 1.15`.
Its rows replace that piece's punch-in rows.
A piece that a whip enters and another whip leaves: run
`whip-through <frames> [scale]`. Use its rows for that piece.

For each JSON line make one `set_keyframes` call, adding projectId,
timelineId and clipId. Use clip A for whip-out and clip B for whip-in.

HyperFrames: in the project folder, run `media-treatment` only on the
two videos of the whip, the one before the cut and the one after.
Run it once for each, replacing the selector with its video id. Never
run it on other videos:

```sh
node "<plugin root>/skills/hyperframes/scripts/plugin-cli.mjs" \
  media-treatment --selector "#<video id>" \
  --grading '{"effects":{"blur":0.45}}' --apply --json
```

Set each video's inline blur start value. On the outgoing video set
`--hf-color-grading-blur: 0`; on the incoming video set it to 1. Let `out`
and `incoming` be the wrapper selectors, `outVideo` and `inVideo` the video
selectors, `cut` the cut time, `outScale` the outgoing wrapper's scale
before the move, and `inScale` the incoming wrapper's base scale (1.15
for a punched-in piece, otherwise 1):

```js
tl.to(out, {x: "-8%", scale: outScale * 1.16, duration: 0.2,
  ease: "power2.in"}, cut - 0.2);
tl.to(outVideo, {"--hf-color-grading-blur": 1, duration: 0.2,
  ease: "power2.in"}, cut - 0.2);
tl.fromTo(incoming, {x: "8%", scale: inScale * 1.16},
  {x: "0%", scale: inScale, duration: 0.2, ease: "power2.out",
   immediateRender: false}, cut);
tl.to(inVideo, {"--hf-color-grading-blur": 0, duration: 0.2,
  ease: "power2.out"}, cut);
```

The extra scale keeps the canvas covered. Inspect frames around the cut.
Check a frame of each whip video well away from the cut: it must be sharp.

## Active-word captions

Use when `design.md` says `Captions: active word`. Show up to three
words, with the spoken word on a rounded box in the saved accent colour
or `#D97757` when none is saved. Use real word times, never even pacing.

Palmier: use the word list in each talking clip's existing
`reels/<reel>/transcripts/<clip-name>/transcript.json` from step 1.
Do not transcribe again. For each kept piece, keep only words inside
its source span. Timeline second = the piece's timeline start + (word
time - the piece's source start). Set the text to the words of the
lines the creator confirmed: fix corrected spelling and drop cut words.
Save that JSON list to `reels/<reel>/work/words.json`, then run from
the Reels folder:

```sh
.tools/run python tools/effects/word-captions.py \
  reels/<reel>/work/words.json reels/<reel>/captions-words.srt
```

The printed indices correspond to cues in order. Import the SRT with
`import_media`, then `add_captions` with `subtitleMediaRef` only. Call
`get_timeline` with `captionDetail:true`; pair its caption clips in time
order with the printed indices. For each index 0, 1 and 2 that occurs,
make one `update_text` call with all matching clip IDs. Add projectId
and timelineId to this shape, replacing the IDs, index and colour:

```json
{"clipIds":["clip-id"],"words":[0],"style":{"background":{
"enabled":true,"color":"#D97757","opacity":1,"cornerRadius":12,
"padding":{"x":10,"y":4}}}}
```

HyperFrames: make the same `words.json` as above, with confirmed text
and timeline seconds, even when editing only in HyperFrames. Build
captions in the reel's composition using the
`caption-highlight` pattern, not its fixed landscape sample. Make one
group div per up-to-three words. Show it from the first word's start to
the smaller of the last word's end plus 0.5 seconds and the next group's
start. Groups start hidden, with opacity 0 and visibility hidden. Put
the caption layer above every video layer and the wipe line, using a
higher z-index. For each word, wrap its box span and text
span in a word span; set `isolation: isolate` on that word span and
z-index -1 on the box. The box starts at opacity 0 and scaleX(0), with
transform-origin on the left. Tween the box to opacity 1 and scaleX 1
at the word's start, then opacity 0 at its end. Use the `design.md`
accent colour or `#D97757`. If copying
component code, retain its Apache 2.0 licence notice. Inspect word starts.

## Before and after wipe

Offer for a grade, a room, a look, or another before and after.

Palmier: put the after clip on a lower track and the same span of before
on top. `add_clips` with no trackIndex creates a new top
track. Make the white line image:

```sh
.tools/run ffmpeg -v error -f lavfi -i color=white:s=4x1920 \
  -frames:v 1 reels/<reel>/work/wipe-line.png
```

Import it and use `add_clips` with no trackIndex to put it on its own
new top track at the wipe's timeline frame, with endFrame equal to
start plus 31. Palmier sizes the line; no scale row is
needed. Run `keyframes.py wipe <start>` with the wipe start relative to
the top clip. The JSON lines identify `clip` as `top` or `line`. Remove
that key and add projectId, timelineId and the matching clipId before
one `set_keyframes` call per line. The line rows start at its frame 0.

HyperFrames: put the before video on top of the after video, each in an
untimed wrapper. Use a timed white
div for the line: 4 px wide, 1920 px high, z-index above both videos,
and CSS `transform: translateX(1078px)`. Let `top`, `line` and `start`
be the top wrapper selector, line selector and wipe start:

```js
tl.fromTo(top, {clipPath: "inset(0 0% 0 0)"},
  {clipPath: "inset(0 100% 0 0)", duration: 1,
   ease: "power2.inOut", immediateRender: false}, start);
tl.fromTo(line, {x: 1078}, {x: -2, duration: 1,
  ease: "power2.inOut", immediateRender: false}, start);
```

The after video appears from the right, with the line moving right to
left. Inspect the start, middle and end frames, including the seam.

## Moody look

Not offered. The grade stays as the grading tool makes it. When a
creator asks for a darker or more muted look, that is a change they
name: make it as step 6 of "Editing in Palmier Pro" in `CLAUDE.md` says,
one small step at a time, checked with `grade-check.py`.
