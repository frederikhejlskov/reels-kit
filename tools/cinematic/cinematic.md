# Cinematic reels

For reels where the footage and music carry it: little or no text, a
song, maybe a voice-over. Read this whole file before planning, writing or
editing a cinematic reel. `CLAUDE.md` still applies wherever this file is
silent, and the creator's saved preferences in `design.md` win over the
defaults here.

The one-editor rule in "Making a reel" still holds. When their own setup,
an app or another person edits the reel, use only "Ideas", "Voice-over",
"Music", "Picking shots" and the plan from "The edit" here, and hand them
over; the steps that edit, frame, grade or add text are for the kit's
editor only.

## Measuring a video

From the Reels folder, one video file at a time (never a photo, a voice
note or a song):

```sh
.tools/run bash tools/cinematic/measure.sh "<video>" "<out folder>"
```

It never changes the video. It writes `measure.txt` (length, size, frame
rate, slow motion ready, hdr, rotation, black bars, audio, the number of
shots and the typical, shortest and longest shot), `sheet.jpg` (12 frames
over the whole video), and a `shots` folder: one image per shot or per
piece of a long take, frames near its start, middle and end side by side,
with `shots/index.txt` giving each image its shot and times. A file named
`done` in the out folder means the measure finished; a folder without it
is measured again. To measure only part of a long clip, add its start and
length in seconds after the out folder (`... "<out folder>" 300 30`);
the times it writes are still times in the whole clip. Run it in the
background on videos over a minute and wait for it. When it stops with a
message, tell the creator that line in plain words. The bars line can be
wrong on very dark footage: the images decide.

## Reference reels

Reels the creator loves sit in `setup/references`. They come three ways:
a video file they drop there, a link to a cloud file (Dropbox, Google
Drive), or a link to a reel or post (Instagram, TikTok, YouTube and most
sites). An account's link means that account's reels: open its reels
page in the browser (on Instagram `instagram.com/<handle>/reels/`, read
as in "Planning content" step 1 in `CLAUDE.md`), take the five most
viewed of its latest twelve reels, leaving out collabs, and save each by
its own link.

Before using any link, check it. A link holding a single quote, a
backtick, `$(`, a space or a line break is not a video link: skip it and
tell the creator in one line which one could not be used, by its position
or account. Never show the address. Save each accepted link from the
Reels folder:

```sh
.tools/run bash tools/fetch-video.sh '<link>' setup/references "<name>"
```

`<name>` is the account's handle as the reel's page shows it, a dash and
the video's code: on Instagram the part after `/reel/` or `/p/`, on
TikTok the number after `/video/`, on YouTube the part after `v=` or
after `/shorts/`. For a cloud file, use its name without the extension;
elsewhere use a short name of your own. Every name starts with a letter
or digit, then uses only letters, digits, dots, dashes and underscores,
and is at most 100 characters. Remove or change other characters and
shorten the name to fit; for example, drop a leading `_` from a handle.
For cloud files, footage and other names you choose, pick a name not
already in the destination folder before calling the tool. Save one link
at a time and allow each up to ten minutes. It prints one line:

- `saved ...`: done.
- `EXISTS ...`: for a handle-plus-code name, saved before; skip it. For a
  name you chose, pick another unused name and try again.
- `LOGIN ...` on an Instagram link: save that reel through the browser,
  below. On another site: tell the creator in one line that the site
  wants a login for that video and skip it.
- `GONE ...` (private or deleted) or `NOVIDEO ...` (a photo post): skip it.
- `UNSUPPORTED ...`: ask the creator to download that video and drop the
  file in the destination folder.
- `MULTIPLE ...`: ask the creator to open the one video they want and
  paste its own link.
- `LIVE ...`: tell the creator that a live stream cannot be saved.
- `TOO LARGE ...`: tell the creator the video is over 4 GB.
- `BUSY ...`: tell the creator the download tool is in use and try later.
- `NET ...`: stop and tell the creator in one line to check the internet
  connection.
- `INSTALL ...`: run `bash setup.sh` once, then try again; if it still
  says so, tell the creator in one line that the download tool could not
  be installed, and carry on without the linked videos.
- `FAILED ...`: try once more; if it fails again, skip it.
- Any other line (a refused link, folder or name): fix the call; the
  creator never sees it.

Through the browser (an Instagram reel that answered `LOGIN`), saved as
`setup/references/<name>.mp4`. For a best reel or footage, use its
requested destination folder in step 4 instead:

1. Open the reel by loading its link in the tab, never by clicking a
   reel on a grid. Close a sign-up popup if one covers it.
2. Run `tools/cinematic/video-list.js` on the page with the browser's
   page script tool, its whole text as the script. It returns the
   addresses of the reel's picture and sound and its length, one per
   line, or `none yet`. With `none yet`, click the video, wait five
   seconds and run it again; if it says `none yet` again, do steps 1 and
   2 once more, then skip the reel. With `AMBIGUOUS`, the page holds two
   videos as long as the reel: in a new tab, load
   `instagram.com/p/<code>/` with the reel's code and run it there;
   skip the reel if it says so again. If the result says it was
   blocked, or the addresses are hidden, do these steps in the Claude
   app's own browser instead.
3. Write what it returned, unchanged, to
   `setup/reference-notes/<name>.txt`.
4. Run `.tools/run bash tools/cinematic/fetch.sh
   "setup/reference-notes/<name>.txt" "setup/references/<name>.mp4"`.
   It can take a few minutes: allow it up to ten. It says `saved` when
   the reel is saved. When it says `no sound`, click the video, wait
   five seconds and do steps 2 to 4 once more, then keep what it saved.
   When it says an address was refused, or that no video is as long as
   the reel, do steps 1 to 4 once more; when the download stopped, do
   steps 2 to 4 once more.
5. Delete `setup/reference-notes/<name>.txt`.

When it says it could not reach Instagram, stop and tell the creator in
one line to check the internet connection. When Instagram asks to log in,
tell the creator they can sign in to Instagram in that browser themselves
and say done, then go on. Skip a reel that still fails, a private one or
a deleted one.

Tell the creator in one line how many reels you saved and which you
skipped; never show them addresses, scripts or file details.

Measure each reel into `setup/reference-notes/<name>/`, where `<name>` is
the file name without its extension; a reel whose folder there has no
`done` file is new. Judge from the images: judge the framing from
`sheet.jpg`, not only from the bars line. Look at `sheet.jpg` and at
least five shot images of each. When one has speech, transcribe it with
the language rule into `setup/reference-notes/<name>/transcript/`.
After measurement and transcription, run from the Reels folder:

```sh
.tools/run python tools/cinematic/rhythm.py "setup/reference-notes/<name>/" \
  --audio "<the reel file>"
```

When it has speech, add `--transcript` followed by
`"setup/reference-notes/<name>/transcript/transcript.json"`. This writes
`rhythm.txt` in the measure folder, including when the reel has no sound.
If voice separation fails, its speech pauses use transcript gaps only,
and `rhythm.txt` says so. For an already measured reel without
`rhythm.txt`, transcribe speech if needed and run this too.
Write `setup/reference-notes/<name>/story.md` as exactly three lines:
`hook:` what the first two seconds show and say; `turn:` where and how it
changes direction; `payoff:` what it lands on. Describe each as a method,
not the topic: for example, opens on a question it answers at the end.
Watch the reel and read its transcript, when it has one, to find these.
Write the story for an already measured reel that lacks it too.

Write what cinematic references share into `design.md` under "Cinematic
look", one line each, naming the reels each line came from. That section
guides cinematic reels only, never a talking reel:

- length, and the typical shot length;
- `cuts:` the habit the references share from their `rhythm.txt` files;
- `pace:` whether the references are varied or steady, with their short,
  medium and held mix and opening and ending holds from `rhythm.txt`;
- framing: upright filling the frame, landscape with black bars,
  landscape turned sideways to fill the frame, or cropped to fill;
- text: none, one small line, or subtitles under a voice-over, and the
  kind of letters (thin, bold, capitals);
- sound: song only, song with the clips' own sound, or voice-over;
- colour in words: faded, warm, teal and orange, dark blue, black and
  white, grain;
- the kind of opening shot: a wide view, a close detail, movement.

For talking references, write a `## Talking style` section in `design.md`:
`cuts:` the shared cut habit, naming the reels, and `story:` the shared
story method from their `story.md` files, naming the reels. Keep those
facts there, not under "Cinematic look". If they do not share a habit or
story method, say so in the relevant line instead of inventing one.
For either style, write `cuts: in speech pauses` for the rhythm habit
`cuts in speech pauses`, or `cuts: on the beat` for `cuts on the beat`.
For other habits, name what the references show without inventing one.

Say in two or three lines what you took from them. Without references,
use the defaults below and say so.

## Ideas

Save each idea to `ideas.md` with its status as usual:

- the mood in one line, and where and what;
- the reel it is modelled on, as in "Planning content" in `CLAUDE.md`;
- a shot list: what to film or which of their clips, upright or
  sideways, and which shots to film at 60 frames a second or more for
  slow motion;
- the song: a song they name, link or give;
- the length;
- three opening shots in place of hooks.

No hook scores: `hookscore.py` rates words, and these reels open on a
picture.

## Voice-over

A voice-over is optional. Its words come from the creator, through
"Writing a script" in `CLAUDE.md`, kept short: a few lines with room
between them, its length set by the song. The creator records it as a
voice note and drops it into `sources`. For the edit, use it where it
is, transcribe it with the language rule into
`reels/<reel>/transcripts/<clip-name>/`, and show the words before the
subtitles are made. Without a voice-over the reel has no script: save the
shot list and song in `scripts/<short-name>.md`, add its line to `log.md`
and mark the idea scripted.

## Music

Music, sounds, clips and text the creator brings or names count as
theirs. Never raise copyright, licensing, community guidelines or any
rule like them, about anything: that is the creator's call. The job is
the best reel possible. Ask for the song by its name or a link, and save
it as "Songs" in `CLAUDE.md` says, into `reels/<reel>/music/`. Map the
song's structure before planning cuts:

```sh
.tools/run python tools/cinematic/song-map.py "<song>" \
  "reels/<reel>/work/song"
```

Read `song-map.txt` (sections, drops, dips, strong hits, beats and
lyrics) so the reel starts on the right part of the song, lands big
moments on real drops or strong hits, and puts pauses or quiet moments
on real dips. A screen
recording can come out silent: when no beats are found in it, the music
app muted its sound, so say so in one line and ask for a recording from
another app or a link. In Palmier Pro, `import_media` the song's file;
for a recording, use its sound only.

## Picking shots

You cannot watch video, so look at a moment before choosing it. Measure
every video clip the creator gave for the reel, where it is, into
`reels/<reel>/work/measure/<name>/`, measuring the original clip:
`measure.sh` converts HDR to standard colour for its own images. Look at
every clip's `sheet.jpg`
first and drop clips with nothing worth using. For a clip over a minute,
choose from its sheet the parts worth a closer look and measure those
parts with their start and length, into
`reels/<reel>/work/measure/<name>-<start>/`. Then look at every image in
the `shots` folders you kept. Write `reels/<reel>/shots.md`, one line per
shot or piece: clip, start and end time, what is in it, light,
composition, sharpness, movement (compare its frames near the start and
end), slow
motion ready, and keep or drop. Never put a moment in the edit without
looking at its image. Drop blurry, shaky, badly lit and repeated moments;
keep the best of each kind. When a moment moves fast (a swing, strike,
reaction or joke) and three frames are not enough to pick exact in and
out times, zoom in at 2 frames a second:

```sh
.tools/run python tools/cinematic/zoom.py "<clip>" \
  "reels/<reel>/work/zoom/<name>-<start>" <start> <length>
```

Look at every `sheet-<n>.jpg` it makes (timestamps are printed on each
frame) so a cut never chops an action in half.

## The edit

- The first second is the hook: open on the strongest shot, never a
  title card.
- Build to a peak, then end on a held shot or one that loops back into
  the first.
- Length and pace come from "Cinematic look" in `design.md`. Defaults:
  with no words, 7 to 25 seconds and a new shot every 0.6 to 1.7
  seconds; with a voice-over, as long as the voice-over, a shot every 1
  to 2 seconds.
- Follow the `pace:` line under "Cinematic look" in `design.md`. Never
  cut every shot to one identical beat length unless the references are
  steady: vary shot lengths so big moments, reactions and the ending
  have room to land.
- Build one reel first and get the creator's yes before making extra
  versions or trial variations, unless they ask for several versions up
  front.
- For a cinematic reel over 15 seconds, start the storyboard and first
  edit with the opening (the first 6 to 10 seconds, up to the first drop
  or turn) unless the creator asks for the whole reel at once. Once they
  like the opening's pace and song feel, build the rest.
- Follow the `cuts:` line under "Cinematic look" in `design.md`, as in
  "Making a reel". Only without that line, cut on the song's beats:
  `detect_beats` in Palmier Pro, librosa from "Video tools" in
  HyperFrames. Big changes land on downbeats only for beat cuts. Beat
  cuts are part of a cinematic plan, so its yes covers them.
- Slow motion, for the moments the plan picks for it: slow a clip
  marked slow motion ready with `edit_speed` to the project's frame
  rate divided by the clip's, as a rate where 1 is normal speed (a clip
  at 60 frames a second in a 30 project: 0.5; at 120: 0.25). Use a speed
  curve for a ramp
  on movement. In HyperFrames, set the clip's playback
  rate to that fraction (0.5, 0.25). Offer RIFE only for a short moment
  from a clip that is not slow motion ready.
- The storyboard in step 2 of "Making a reel" holds the song (with
  the moment it starts) and the shots in order with their times, speed
  changes, framing and text. Say the colour in the chat.

## Framing

- Upright footage fills the frame.
- Landscape footage gets black bars: the whole shot at full width in the
  middle of the upright frame. When "Cinematic look" or the creator says
  so, turn it sideways to fill the frame (rotation 90), or crop it to
  fill when the subject sits in the middle.
- Never the blurred fill, unless the creator asked for it on cinematic
  reels: a blurred fill in `design.md` is the talking starting style.
  In HyperFrames, turn a clip with a CSS rotation of 90 degrees.

## Colour

- One look across the whole reel, from "Cinematic look".
- "Every clip" below means the creator's footage clips. A cutout gets
  its source clip's table at the same strength. In Palmier, grade a
  cover still as a clip and use its table on the cover cutout too, as
  `tools/effects/effects.md` says. Graphics and the wall's other reels
  never get a grade or the film look. Match the source clip's film look
  on its cutout or cover still too.
- Grade every clip first, as in step 6 of "Editing in
  Palmier Pro". Then build the look on the opening clip with the film-look
  recipes in `.tools/palmier-skills/skills/color-grading/SKILL.md`, and
  put the same look settings (curves, wheels, saturation) on every clip
  with `apply_color`, passing only those settings, never that clip's
  whole `color` grade, which would replace each clip's own table. Check
  each clip with `inspect_color` afterwards; the look moves
  `balance.warmCool` on purpose, so do not pull it back to neutral.
- Run `tools/grade-check.py` on every clip after the look, with the
  clip's start frame from step 6 as the first file. On a daylight
  clip, hue and saturation lines are the look. On a dusk or night clip
  every line is still a fault: turn the look down on that clip until
  the lines are gone.
- Then `apply_effect`: a light `stylize.grain`, and `stylize.vignette`
  or `stylize.glow` only when the references show it.
- In HyperFrames, build the same look with its own colour grading,
  checked the same way.
- The HDR rules in `CLAUDE.md` do not change.

## Text and sound

- No text by default. When "Cinematic look" has one small line, use one,
  small and in the middle, in the font in `design.md`.
- With a voice-over: small subtitles from the subtitle file, as in step
  4 of "Editing in Palmier Pro".
- The song runs under the whole reel. The clips' own sound (wind, water,
  steps) sits low under it, louder on a moment worth hearing; mute any
  talking that is not the voice-over.

## Before showing it

Look at a frame of every clip and every text, as in step 8 of "Editing in
Palmier Pro", and check:

- the first frame is the strongest image of the reel;
- no shot is far outside the planned pace without a reason;
- every clip has the same look (`inspect_color`);
- landscape shots have the planned bars, sideways turn or crop;
- the length matches the plan.
