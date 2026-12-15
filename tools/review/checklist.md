# Reel checklist

The reviewer marks each item PASS or FAIL. Unsure is FAIL: say what could
not be seen and how to make it visible. Every item is a default. When
`design.md` or `profile.md` says otherwise for an item, or the creator
asked for it in plain words, follow that and name the line followed.

Evidence is in the review folder: `report.txt`, the contact sheets, the
full-size stills or frames, and `speech-diff.txt` when there are captions.
Judge text as it reads on a phone: a still shown at a third of its size.

Frames from Palmier Pro, before export: judge only what pictures show
(items 1, 2, 3, 7, the picture part of 6, and opening flow in 8). Sound,
speech, black or frozen picture, measured cut pacing and the colour tag
are measured on the exported file later: mark items 4 and 5 PASS for that
reason. Palmier may draw a grid and a frame number (such as f157) on its
frames: they are not in the reel, so ignore them.

1. Hook. In the first 2 seconds (hook stills at 0.5 s and 1.5 s) and across
   the opening 10 seconds (`hook_sheet.png`, every 0.5 s, or the opening
   frames in Palmier) the hook text is on screen and easy to read at phone
   size, or, with no hook text, the opening shot is clear, sharp and lands
   its action cleanly. A cinematic reel's hook is its opening shot.
2. Faces. No caption, title or card covers a face (eyes, nose or mouth),
   on any still, frame or contact sheet tile.
3. Safe zone. Captions, titles and cards sit between the two red lines
   (clear of the top 10% and the bottom 20%) and out of the red box on
   the right, where Instagram's buttons sit.
4. Caption words. The burned-in captions say what is spoken.
   `speech-diff.txt` lists where they differ from the words heard in the
   reel. A difference is a fault when the captions show words the reel no
   longer says, leave out words it says, or differ from the reel's own
   transcript in `reels/<reel>/transcripts/`. A word that sounds like the
   caption word and matches that transcript is the check mishearing: not
   a fault. Under 80% of caption words heard is a FAIL.
5. Voice over music. With talking and music or sounds under it, the voice
   is at least 10 LU louder than the music over the whole reel and at
   least 6 LU louder in every second it speaks (the numbers in
   `report.txt`). No line may show a true peak above -1.0 dBTP: above
   that it clips. On any reel with sound, an unplanned silent gap of 0.4 s
   or longer (`silent gaps` in `report.txt`) is a FAIL.
6. Clean picture. No black frames and no frozen picture the plan did not
   ask for (a held photo is planned; a stuck clip is not), no clip that
   looks grey or washed out, and colour transfer standard, never
   `arib-std-b67` or `smpte2084`. No cut in the middle of a word: a
   clipped word in `speech-diff.txt`, or a caption word cut short.
7. Design. Fonts, colours and caption style match `design.md`: the font
   named there is the one on screen (another font in its place is a
   fault), and with `Captions: active word` each caption on the stills
   shows one word on its box. No rule the creator changed in `design.md`
   or `profile.md` is broken.
8. Pacing and flow. Check `hook_sheet.png` (or the opening frames in
   Palmier), contact sheets, and the `shots`, `pacing`, `flash cuts` and
   `plan length` lines in `report.txt`. Any accidental flash cut under
   0.25 s, any shot clearly chopped mid-action in the opening, a length
   more than 1 s off the plan, or `steady (possible metronome...)` pacing
   when `design.md` and the plan did not ask for steady cuts is a FAIL.

A fix names the exact change: which caption, title or clip, at which
time, and what it becomes (move up to 65% of the height, cut 0.2 s later,
music 4 dB lower, the font from `design.md`).
