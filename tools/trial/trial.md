# Trial reels and posting

Use `tools/trial/trial.md` after export, at the start of a session with
`posting.md`, and when insights arrive. `versions.sh` makes only the zoom.
Trial reels are shared with non-followers first.

## Make versions

Offer five versions by default, or fewer if requested: A is the finished reel,
B is a 1.05x centre zoom, and C, D and E use the other hooks already written.
Before zooming, inspect the captions in the finished reel. If any are within
5% of an edge, say the zoom may cut them and offer hook versions only. Ask
whether to skip the zoom. Otherwise make the defaults. A personal account
has no Trial switch: say so and
offer feed posting instead. Never say a version exists before it is exported.

For B, make the trial folder and run, using the actual paths:

```
.tools/run bash tools/trial/versions.sh zoom \
  'reels/<reel>/<reel>.mp4' 'reels/<reel>/trial/<reel>-zoom.mp4'
```

For each hook version, copy the same editor project or timeline, change only
the on-screen hook in the first two seconds, and export into the trial folder
as `<reel>-hook2.mp4`, `<reel>-hook3.mp4`, and `<reel>-hook4.mp4`. Keep the
footage and rest of the edit the same. Use the existing editor's workflow.
Check every file exists before adding it to the plan. If an editor project is
missing or a version fails, tell the creator and do not list a missing file.

## Posting plan

Create `posting.md` in the Reels folder if absent. Keep existing sections and
add one section per reel. Use this table and its separator, one row for each
actual version. Paths are relative to the Reels folder. Leave Posted on,
Media id and Result blank until known. Put the date versions are made in
Post on for step 1, three days later for step 2. Step 3 has a provisional date
90 days after step 2's planned date, and changes to 90 days after step 2's
actual Posted on date once the creator confirms it. If step 2 is not posted,
do not treat step 3 as due. Save requested changes to these defaults under
Changed defaults in `profile.md` and use them on future plans.

```
## <reel name>
| Step | Version | File | Post on | Posted on | Trial | Media id | Result |
|---|---|---|---|---|---|---|---|
| 1 | A | reels/<reel>/<reel>.mp4 | <today> | | yes | | |
| 1 | B zoom 1.05x | reels/<reel>/trial/<reel>-zoom.mp4 | <today> | | yes | | |
| 1 | C hook 2 | reels/<reel>/trial/<reel>-hook2.mp4 | <today> | | yes | | |
| 2 | best of 1 | (picked after results) | <today + 3 days> | | no | | |
| 3 | best again | (same file) | <step 2 + 90 days> | | no | | |
```

If the creator declines trial versions, add a section with just one step 2
row for the finished reel, its actual file, today's date and Trial `no`.
Use the same posting steps below for that row. Do not add trial or repeat
rows unless the creator asks for them.

When `profile.md` says `posting: api`, run this once at the start of each
posting session and stop if it reports a problem:

```
.tools/run python tools/instagram/ig.py check
```

For each due row, first resolve the file and, if the row picks a winner, the
winner. If either needed value is unknown, get the results needed instead of
posting a placeholder. A single feed row uses its finished reel directly.
Show the file and caption, ask for a yes for that post, and wait. After yes,
save the caption to a file in the reel folder and run this with the longest
command time your tool allows (10 minutes):

```
.tools/run python tools/instagram/ig.py post '<file>' \
  --caption-file '<caption>' --trial
```

Leave `--trial` off for a feed post. Record the returned media id and actual
posting date in that row, mark its idea posted in `ideas.md`, then run
`ig.py clear-pending`. If the result is uncertain, run `ig.py reconcile`.
If it says not posted, clear the state before trying again. If it returns a
media id, record it and the date and mark the idea posted before clearing. If
it remains uncertain or cannot find the media id, check Instagram and do not
clear or try again until the creator confirms whether it posted. If confirmed,
run `ig.py reconcile` again to find the media id. If it returns an id,
record its media id and date and mark its idea posted before clearing. If the
id is still unavailable, record the date, mark its idea posted and clear the
state. After 72 hours, ask for its insights screenshot and use it for that row.
If they say it did not post, clear the state before trying again. If only the
posting date is known, ask whether 72 hours have passed. For a trial with a
media id after 72 hours, run:

```
.tools/run python tools/instagram/ig.py insights '<media id>'
```

Record the returned values in the matching row. Do not invent missing values.

For posting by hand, at every session, read `posting.md`. For each unposted
row due today or before, say in one line which file to post and how. For a
trial, explain the Trial switch when sharing a reel in the Instagram app. For
a feed post, say
share to the feed. If a winner or file is not yet known, ask for the needed
insights instead of telling them to post a placeholder. Record the actual
Posted on date when the creator says a version was posted, never the planned
date by assumption, and mark its idea posted in `ideas.md`. For every trial
posted 72 hours ago or more with no result, ask for that version's insights
screenshot: open the reel in the
Instagram app and tap View insights. If only a date is known, ask whether
72 hours have passed before treating it as ready. Update the step 3 date when
step 2 is actually posted.

## Results and learning

Read each insights screenshot and match it to its version, asking if unclear.
For API posting, use returned results or the screenshot for a row with no id.
Record views, skip rate or viewers past 3 seconds, average watch time, and
watched to the end when shown in that row's Result. Do not invent unavailable
numbers.
Compare the versions after 72 hours using viewers past 3 seconds, watched to
the end and views. Skip rate can be converted to viewers past 3 seconds as
100% minus skip rate. If data is incomplete or a screenshot covers only one
version, record what is known and mark the winner provisional until there is
enough to compare. For hand posting, ask for missing insights. For API posting,
compare the available results and say when a metric was unavailable. Set the
step 2 and 3 files to the winner when known. Explain the winner using the
available hook, length and pace evidence, distinguishing observations from
guesses.

Write `reports/<reel>.md` with results, winner and why, and a plan for the
next five reels. Add those five ideas to `ideas.md` with status idea. Compare
with the page's usual numbers on the same metric and time basis; if a version
is at least 50% higher, suggest running it as an ad. If the baseline is
missing, ask for it instead of guessing. Add one line per supported finding
to `audit.md` under What works on their page, so later planning uses it.
