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

## Sound effects

Read `tools/sounds/sounds.md` and place each planned sound at its moment.
A sound that lists a peak starts that long before its moment: subtract
the peak time from the moment's time to find its start, so the peak
lands on it. A sound that ends on the moment starts its length before
it. Every other sound starts on its moment, and a bed where the talking
starts. Do not start a sound before the reel; choose another sound if
needed.
By default, set each sound 10 dB below the voice and a bed 16 dB below,
so the voice stays clear, as the reel's check asks.
Measure the voice and sound levels: the voice's level is its integrated
loudness over the talking (`ebur128`, the `I:` in its summary), and each
sound's level is in the guide (its loudest 0.4 seconds, the highest `M:`).
Set the sound's gain to the voice level minus 10 (16 for a bed) minus
the sound's level. Never set a gain above 0 dB: every sound is already as
loud as it can be without clipping, so a quieter sound plays at 0 dB.
Without voice, set the sound to suit the reel. The creator can change
the level.

Palmier: `import_media` the sound, then `add_clips` at the planned start
frame with no trackId, on its own audio track. Use `set_clip_properties`
on the sound clip to set its volume. Inspect the timeline to check it.

HyperFrames: copy every used sound into the project's `assets/sounds/`.
Add an `<audio>` with a unique id, `class="clip"`, the copied file as
`src`, `data-start`, `data-duration`, and its own `data-track-index`.
Set `data-volume` to the measured gain as a linear value (1 is 0 dB).
Render and check the sound at the planned moment.

## Cutouts and graphics

The effects below use two tools, run from the Reels folder. Graphics
are full-frame 1080x1920 clips. Cutouts keep the clip's shape and enough
pixels for the piece's largest zoom, up to the source size. They take
the piece's transform and match its visible size and position.
Palmier gets `.mov` files and HyperFrames gets `.webm` files.

- `tools/effects/cutout.py` starts with the Mac's person mask on the
  first frame, then MatAnyone 2 refines it frame by frame. On an HDR
  clip, cut its `-sdr.mp4` copy. It answers `NO PERSON` when no one is
  in the shot: say so and drop the effect. It takes about 30 seconds per
  second of video: tell the creator the wait first, run it in the
  background with the longest timeout allowed, and wait for it to finish.
  Exit 4 means the cutout tool is not installed: offer a plain title
  and say `setup.sh` will try again. Setup shows it as LATER.
- `tools/effects/graphic.py` makes each graphic with its animation in
  it. `<plugin root>` is the HyperFrames plugin root. Pass the fonts and
  accent colour `design.md` names: `'font=<name>'`, and for a brand font
  file in `setup/brand` also `'font_file=<path>'`. Pass `color=` for
  title or cover-back, `accent=` for prompt. When the font in `design.md`
  is missing, say so. If it says the font is not installed, offer to
  install it as in "Every session" in `CLAUDE.md`, or pass its file
  with `font_file`. For a `.ttc` brand font, pass its installed name.
  Text comes from their words.
  Every graphic needs internet while it renders: templates load GSAP.
  If offline, tell the creator the graphic needs internet to render.
  If a render fails, read the error and inspect the kept work folder
  `<out stem>.graphic`, then delete that folder and try again. The tool
  refuses to run while that folder exists.

Put every `key=value` with creator text in single quotes. Write each
`'` inside that value as `'\''`. Single-quote paths too.

Cut a cutout from exactly the file the piece under it uses. In Palmier,
`--start` is its first source frame divided by that file's frame rate.
In HyperFrames, use exactly the file its video element plays and set
`--start` to that element's `data-media-start` plus any offset into the
piece. A time past the end or zero `--seconds` is a usage error (exit 2);
exit 3 means no person.

Pass `--zoom <z>` for the largest zoom over the cutout's span, relative
to the clip filling the reel. Use 1 for no zoom, 1.15 for a punch-in,
and include any crop, creator-requested zoom or motion that enlarges
the clip. A crop showing half the width or height needs at least 2.
When several changes combine, multiply their zoom factors. The cutout
never exceeds the source resolution; if the source lacks enough pixels
for the requested zoom, the editor must enlarge both layers equally.
Check their framing together when the cutout has different dimensions.

In Palmier, when a piece gets a title or cover cutout and its clip is
HDR, import and use its `-sdr.mp4` copy for that piece too.

In Palmier, `import_media` each file and place it with `add_clips` and
no trackId at the frame it starts: each call makes a new top track,
so add the layers bottom to top. A graphic keeps scale 1 and position
0. A cutout copies the piece under it: the same scale, position and
crop, and the same keyframe rows for a punch-in or a whip. At the
grade (step 6 of "Editing in Palmier Pro"), load the table of the clip
a cutout came from on that cutout too, with the same strength. For a
cover still and its cutout, follow the magazine cover steps below.
Match any film look on the source clip too.
Never grade a graphic.

In HyperFrames, cut from exactly the file the piece's video element plays.
Set `--start` to that element's `data-media-start` plus any offset into
the piece. This can be the joined talking track made from graded footage.
Copy every graphic `.webm`, cutout and still made in `work/` into the
project's `assets/` before use. Put a
cutout `.webm` in its own untimed full-frame wrapper above the title.
Make every `tl.set`, `tl.to` and `tl.fromTo` on the video wrapper on
the cutout wrapper too, with the same values and times, so both move
together. During a whip, when the cutout runs up to the cut, run the
whip's `media-treatment` on its video too, then set the same blur
variable on the cutout video as on the clip video at the same times.
Put a graphic `.webm` in its own full-frame wrapper. Set CSS `z-index`
on the wrappers, not the inner videos, for their bottom-to-top order;
`data-track-index` sets only the editing lane, not the paint order.
Each is a muted video with its own id, `data-start`, `data-duration`
and `data-media-start`, except a window with sound.

## Punch-in on jump cuts

For cuts inside one talking take, punch in on every other piece by
default. `Punch-in: no` in `design.md` turns this off.

Palmier: split the take with `split_clips` using trackId and frames.
Get the stable trackId from `get_timeline`.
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
node '<plugin root>/skills/hyperframes/scripts/plugin-cli.mjs' \
  media-treatment --selector '#<video id>' \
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
on top. `add_clips` with no trackId creates a new top
track. Make the white line image:

```sh
.tools/run ffmpeg -v error -f lavfi -i color=white:s=4x1920 \
  -frames:v 1 reels/<reel>/work/wipe-line.png
```

Import it and use `add_clips` with no trackId to put it on its own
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

## Text behind the head

Before offering, check memory with `sysctl -n hw.memsize`: the default
minimum is 16 GB (17179869184 bytes). If memory is below the chosen
minimum, offer a plain title and say the Mac has too little memory.
Otherwise measure three stills at the start, middle and last
frame of the title's span. Map each time to the source piece under it.
Run this for each still, with a different output name and source time:

```sh
.tools/run mkdir -p 'reels/<reel>/work'
.tools/run python tools/effects/cutout.py '<clip>' \
  'reels/<reel>/work/<name>-title-test-<k>.png' --at <t>
```

`<t>` is the still's own source second and `<k>` is 1, 2 or 3. These
plan-time stills measure `top`, `sharp` and `light`. Read all three
stills. By default, each must have `sharp` at least 400 and `light` at
least 40. If any measurement fails, is missing, or the tool exits 4,
offer a plain title. Say in one plain sentence whether the footage is
not sharp enough, too dark, the Mac has too little memory, or the
measurement or tool is unavailable. A creator can ask to change any of
these defaults or the memory minimum: save the chosen values in
`design.md` as `Text behind: <values>` and use them on later reels.
For each punched piece (scale 1.15, position -0.075), use
`1.15 * top - 0.075` as the on-screen top; otherwise use `top`. Offer
the title only when all three on-screen tops are between 0.12 and 0.6,
inclusive, and the highest and lowest differ by at most 0.08. If a
still has no person, or either check fails, offer a plain title. The
title is one line of one to three words from their words. Set `<y>` to
the second still's on-screen top minus 0.02, rounded to 3
decimals. Cut the span the title shows, then make the title:

```sh
.tools/run python tools/effects/cutout.py '<clip>' \
  'reels/<reel>/work/<name>-cutout.mov' --start <s> --seconds <n> --zoom <z>
.tools/run python tools/effects/graphic.py --hf '<plugin root>' title \
  'reels/<reel>/work/<name>-title.mov' 'line1=<line>' 'line2=' \
  font=Didot weight=400 size=260 y=<y> duration=<n>
```

`<s>` is the piece's source in-point in seconds, `<n>` how long the
title shows, and `<z>` its largest zoom as above. Use `.webm` for both
in HyperFrames.

Palmier: layers bottom to top: the clip, the title, the cutout, all
starting at the same timeline frame. HyperFrames: the clip's video, then
the title, then the cutout, all with the same `data-start`. Use separate
wrappers and CSS `z-index` for this order; mirror the video wrapper's
motion on the cutout wrapper as above. When the title spans a cut, make
one cutout per piece under it, using that piece's source in-point and
timeline start. Give each cutout the same motion as its piece: its
keyframe rows in Palmier, or its wrapper's tweens in HyperFrames.
Look at a frame in each piece: the top of the head must sit inside the
letters, covering part of them, with most letters over open background.
If Didot is missing, say so and offer a plain title.

## Magazine cover

For a big moment or a reel about the creator, before offering, check
memory with `sysctl -n hw.memsize`: the default minimum is 16 GB
(17179869184 bytes). If memory is below the chosen minimum, offer a
plain title and say the Mac has too little memory. Otherwise measure
one still at the chosen
source second. The cover stays on that frozen
frame. Make the work folder first with `mkdir -p 'reels/<reel>/work'`.
Read `top`, `sharp` and `light`. By default, `sharp` must be at least
400 and `light` at least 40. If any measurement fails, is missing, or the
tool exits 4, offer a plain title. Say in one plain sentence whether the
footage is not sharp enough, too dark, the Mac has too little memory, or
the measurement or tool is unavailable. A creator can ask to change any
of these defaults or the memory minimum: save the chosen values in
`design.md` as
`Text behind: <values>` and use them on later reels. On a punched piece,
use `1.15 * top - 0.075` as the
on-screen top; otherwise use `top`. Offer the cover only when the
on-screen top is between 0.12 and 0.6, inclusive. If the still has no
person, do not offer the cover. Set `<y>` to the on-screen top, so the
lower half of the masthead sits behind the head. The masthead is their
page or brand name;
the cover lines are two short lines from their words. Each part comes
in on a stressed word: use its time from the transcript, counted from
the cover's start.

```sh
.tools/run python tools/effects/cutout.py '<clip>' \
  'reels/<reel>/work/<name>-cover.png' --at <s> --zoom <z>
```

The plan-time still is for these measurements. At edit time, make
the cover still and cutout picture from the source clip at the chosen
second, using its `-sdr.mp4` copy when it is HDR. In Palmier, grade the
still in step 6 as a clip. When its source clip belongs to a scene that
shares a table, use that scene's table; otherwise make its own from its
before frame. Load that same table on the cutout picture.
If `top` is in range, make the graphics:

```sh
.tools/run python tools/effects/graphic.py --hf '<plugin root>' \
  cover-back 'reels/<reel>/work/<name>-masthead.mov' \
  'masthead=<brand>' y=<y> at=<t> duration=<n>
.tools/run python tools/effects/graphic.py --hf '<plugin root>' \
  cover-front 'reels/<reel>/work/<name>-cover-front.mov' \
  'left=<line>' 'right=<line>' 'barcode=<brand>' y=<y> frame_at=<t> \
  left_at=<t> right_at=<t> barcode_at=<t> duration=<n>
```

`<s>` is the source second of the cover frame. The edit-time cutout
command also writes `<name>-cover-still.png`, the same frame in full. Palmier:
layers bottom to top: the still, the masthead, the cutout picture,
the cover front, each lasting `<n>` seconds.
HyperFrames: the same order, the still and the cutout as images, with
CSS `z-index` setting the order.
Look at a frame: the masthead must sit behind the head.

## Wall of reels

Offer when the creator talks about their own reels or page and has at
least eight reels of their own. With fewer, ask whether to repeat tiles
or skip the wall. The other
eight tiles are their own reels: best reels, or links to their reels
saved with `tools/fetch-video.sh`. Another page's reels are footage the
kit's default leaves out (see "Defaults" in `CLAUDE.md`).

Palmier: split the talking piece where the wall starts and where it
ends. That piece is never punched in. `add_clips` each of the eight
reels at that span, one per new track. Set `includeAudio:false` in each
reel's `add_clips` entry. Then `apply_layout` with
`grid_3x3`, no motion, and
`clipIds`: the talking piece in `r2c2`, the reels in the other slots in
reading order. Run:

```sh
.tools/run python tools/effects/keyframes.py wall
```

Send each line with `set_keyframes`: `centre` is the talking piece,
`tile1` to `tile8` are the reels in `r1c1`, `r1c2`, `r1c3`, `r2c1`,
`r2c3`, `r3c1`, `r3c2`, `r3c3`. Remove the `clip` key before each call.

HyperFrames: nine untimed wrappers in a 3x3 grid of 360x640 cells. The
talking piece's wrapper starts full frame; let `wall` be its selector
and `start` and `end` the wall's start and end. The wall's talking
piece is never punched in:

```js
tl.fromTo(wall, {x: 0, y: 0, scale: 1}, {x: 360, y: 640,
  scale: 1 / 3, duration: 0.4, ease: "power2.out",
  transformOrigin: "0 0", immediateRender: false}, start);
tl.set(wall, {x: 0, y: 0, scale: 1,
  transformOrigin: "50% 50%"}, end);
```

Write the reset before the next piece's punch-in `tl.set` at the same
time, so the punch-in is set after the reset.

Cut each tile reel to the wall's span into the project's `assets/`.
Each tile video's `data-start` is the wall's start. Each reel's wrapper
`i` (1 to 8) starts hidden: `tl.set(tile,
{opacity: 1}, start + 0.4 + i / 30)`. Reels are muted. Set each
tile video's `data-duration` so its `data-start` plus duration is `end`.

## Pause and explain

Offer when the reel explains a clip: a screen recording, a reel of
theirs. The clip plays in a window, freezes with a click while the
creator talks, then grows back and plays on.

For either editor, grade the window clip only if it is the creator's
raw camera footage, as in "A grade without Palmier Pro" in `CLAUDE.md`.
For HDR, grade its `-sdr.mp4` copy. Cut raw footage from its
`-graded.mp4` copy. A screen recording or finished reel goes in as it is,
without grading. Cut the part that plays into the work folder:

```sh
.tools/run ffmpeg -y -ss <s> -t <n> -i '<clip>' \
  -c:v h264_videotoolbox -b:v 20M -c:a aac \
  'reels/<reel>/work/<name>-explain.mp4'
.tools/run python tools/effects/graphic.py --hf '<plugin root>' \
  window 'reels/<reel>/work/<name>-window.mov' \
  'video=reels/<reel>/work/<name>-explain.mp4' freeze=<f> \
  talk=<t> after=<a> tc_start=<s> sound=<on|off>
```

`<f>` is the second of the cut part it freezes at, `<t>` how long the
creator talks from the freeze until it grows back (from the
transcript), at least 0.8 seconds; `<a>` how long it plays after.
Use `sound=off` when the creator talks over the play parts, and `sound=on`
when the clip's sound is the point. The default is on; a silent clip stays
muted either way.
The cut length `<n>` must cover `<f>` plus `<a>`. Palmier: one new top track
over the talking footage, starting where the click should land minus
`<f>`. HyperFrames: the `.webm` over the talking video, not muted,
with `data-has-audio="true"`.

## Logo label

Offer when the creator names an app, product, brand or tool. The logo
is a file they give, or, on their yes, the icon from that brand's own
website (open the site in the browser and save its
`apple-touch-icon`, or the largest icon it links, with `curl` into
`reels/<reel>/work/`). Name the logo in its beat's Tool. Use a `.png`, `.jpg`,
`.jpeg`, `.webp` or `.svg`; if the only icon is `.ico` or another type,
convert it with `sips -s format png '<icon>' --out '<logo>.png'`.

```sh
.tools/run python tools/effects/graphic.py --hf '<plugin root>' \
  label 'reels/<reel>/work/<name>-label.mov' 'name=<app>' \
  'logo=<logo file>' duration=<n>
```

Start it at the timeline frame the name is said; `<n>` is 2 seconds
unless the plan says otherwise.

## Repo card

Offer when the creator names an open-source project on GitHub. Find
its `owner/name` on GitHub and check it in the plan.

```sh
.tools/run python tools/effects/graphic.py --hf '<plugin root>' \
  repo-card 'reels/<reel>/work/<name>-repo.mov' 'repo=<owner/name>' \
  duration=<n>
```

`REPO NOT FOUND` means the name is wrong: look again. `NO INTERNET` or
a GitHub limit: say so and leave the card out of this reel.

## Prompt bar

Offer when the creator shows or says a prompt they type. Use their
exact prompt. Over 140 characters, ask whether to raise the limit or shorten
it; pass `max_chars=<number>` for the chosen limit. If the bar says it
cannot fit the text in four lines, ask them to shorten it. Every prompt
in a reel uses the same bar.

```sh
.tools/run python tools/effects/graphic.py --hf '<plugin root>' \
  prompt 'reels/<reel>/work/<name>-prompt.mov' 'text=<prompt>' \
  duration=<n>
```

When it answers with a shortest duration, use that or a shorter prompt.

## Explainer figure

Offer when a number (a distance, a time, a weight, a score) or how
something works is the point of the reel, not a passing mention. The
figure is a drawn object whose moving part shows it: a gauge whose
needle reaches the number, a rule whose slider travels the distance, a
cutaway of a tool. Anatomy (`tools/anatomy`, MIT licence in its
`LICENSE`) draws it.

Read `tools/anatomy/SKILL.md`: "The one idea that matters", steps 1 to 8
and 10 of its workflow, and "Craft rules (short form)". Then read
`tools/anatomy/examples/dial-indicator/build.mjs`, the one example that
ships; the other examples `SKILL.md` names are not in the kit. Skip step
9's pointer, keyboard and idle tour, the React and print parts and
publishing: a figure in a reel moves only with time. From step 8 keep
the card and its readout; leave out the interaction hint, and keep keys
or a caption only at the text size below. Build at Figure size, never
Hero or Epic. It can take up to an hour: tell the creator the wait
first.

Numbers come from the creator: their words, their caption or what the
footage shows. When the reel has none to show, ask; never invent one.

Write `reels/<reel>/work/<name>-figure/build.mjs`, one folder per
figure. Import the kit from the absolute paths of
`tools/anatomy/kit/iso-kit.mjs` and
`tools/anatomy/scripts/inline-kit.mjs`, as the example does with its
relative ones, and write `figure.html` beside the script. Never write
into `tools/`. Everything the page uses is inside it: a picture goes in
as a `data:` address. Text uses
`font-family: var(--reels-font, sans-serif)`, and the render passes
the fonts `design.md` names as for the other graphics. Inline the kit
as `pageHtml` does: in a `<script
type="module">`, with every `</script` in it written `<\/script`. The
page is 1080x1920 with a see-through background and sets
`window.renderAt` to a function of the seconds that sets every moving
part, number and fade from that time alone: no timers, animation frames,
CSS transitions or pointer input. The example's `live` script runs on
animation frames, which the render refuses: write `window.renderAt` in
its place. Run `node build.mjs` and fix what its audit reports. For step
10's checks, when Chrome is in the home folder's Applications, set
`CHROME_PATH` to the Chrome program inside that app.

In a reel:

- Every word and number is at least 40 px tall on the 1080 wide page.
  Anatomy's small engraved labels are too small on a phone: make them
  larger or leave them out.
- A number that counts starts moving within its first second on screen
  and lands on its true value at the moment it belongs to.
- A path drawn over the footage (an arc, a line, an arrow) goes the way
  the thing moves in the footage. Look at that moment's frames first
  (`tools/cinematic/zoom.py`) and start the path where the thing starts.
- The card stays clear of the top 10%, the bottom 20% and the buttons on
  the right, and off faces.

Render it, `<n>` being the seconds it stays on screen:

```sh
.tools/run python tools/effects/graphic.py --hf '<plugin root>' \
  figure 'reels/<reel>/work/<name>-figure.mov' \
  'page=reels/<reel>/work/<name>-figure/figure.html' duration=<n>
```

It answers as the other graphics do. A page that never sets
`window.renderAt`, or one that loads a file from beside it, is a usage
error (exit 2). Look at stills of the render over the footage at its
start, while it moves and at its end, before placing it. Place and layer
it as "Cutouts and graphics" says. Never grade it.

## Moody look

Not offered. The grade stays as the grading tool makes it. When a
creator asks for a darker or more muted look, that is a change they
name: make it as step 6 of "Editing in Palmier Pro" in `CLAUDE.md` says,
one small step at a time, checked with `grade-check.py`.
