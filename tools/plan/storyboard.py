#!/usr/bin/env python3
"""Show an edit plan as a storyboard the creator can see and play.

.tools/run python tools/plan/storyboard.py reels/<reel>/plan.json

The plan (times in seconds of the clip; a photo has "seconds" instead of
"in" and "out"; "song" may be left out):

{"song": {"file": "<song file>", "start": 0},
 "beats": [{"clip": "<clip or photo>", "in": 3.2, "out": 4.6, "speed": 1,
            "label": "what its frames show", "words": "spoken words",
            "text": "on-screen text", "sound": "a sound and its moment",
            "tool": "the editor or Video tool, and any effect",
            "own_sound": false, "fit": "crop"}]}

"clip" is the original file where it is, also for an HDR clip: its frames
are converted here. "fit" is "crop" (fill the upright frame) or "whole"
(the whole picture, as with a blurred fill). "own_sound" plays the clip's
own sound under the song; it is on for a beat with "words", and for every
beat when there is no song. Writes reels/<reel>/storyboard/: index.html, one
card per beat with frames from its start, middle and end, and a
play-through that runs the beats in order in the browser; and
sheet-1.jpg, sheet-2.jpg and on: six beats a sheet, two a row, each beat's
start, middle and end frames side by side. Prints the page's path. Never changes
a clip.
"""
import html
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PHOTOS = ('.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp', '.avif')
HDR = ('arib-std-b67', 'smpte2084')
DOWNLOAD = {'yuv420p': 'nv12', 'nv12': 'nv12', 'yuv420p10le': 'p010le', 'p010le': 'p010le',
            'yuv422p10le': 'p210le', 'p210le': 'p210le', 'yuv444p10le': 'p410le',
            'p410le': 'p410le', 'yuv444p12le': 'p416le'}
TURN = {'-90': 'transpose=1,', '270': 'transpose=1,', '90': 'transpose=2,',
        '-270': 'transpose=2,', '180': 'hflip,vflip,', '-180': 'hflip,vflip,'}


def stop(message):
    sys.exit(message)


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors='replace')
    except OSError as error:
        stop(f'{cmd[0]} could not run ({error.strerror}): run bash setup.sh once, then try again.')


def probe(path):
    out = run(['ffprobe', '-v', 'error', '-select_streams', 'V:0', '-show_entries',
               'stream=pix_fmt,color_transfer,duration:stream_side_data=rotation:format=duration',
               '-of', 'json', str(path)])
    data = json.loads(out.stdout or '{}')
    stream = (data.get('streams') or [{}])[0]
    rotation = ''
    for side in stream.get('side_data_list', []):
        if 'rotation' in side:
            rotation = str(side['rotation'])
    # The picture's own length: a clip's sound can run on past its last frame.
    length = stream.get('duration') or data.get('format', {}).get('duration') or 0
    return (float(length), stream.get('color_transfer', ''),
            stream.get('pix_fmt', ''), rotation)


def tile(pics, layout, gap, colour, out, temp):
    listing = temp.with_suffix('.txt')
    listing.write_text(''.join(f"file '{p}'\n" for p in pics))
    made = run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i',
                str(listing), '-vf', f'tile={layout}:padding={gap}:color={colour}', '-frames:v', '1',
                str(out)])
    if made.returncode:
        stop(f'Could not make {out.name}: {made.stderr.strip()[-200:]}')
    return out


def strip(pics, temp):
    """A beat's start, middle and end frames side by side, each 240 x 426."""
    tiles = []
    for k, pic in enumerate(pics):
        one = temp.parent / f'{temp.name}_{k}.png'
        run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(pic), '-vf',
             'scale=240:426:force_original_aspect_ratio=decrease,'
             'pad=240:426:(ow-iw)/2:(oh-ih)/2,format=rgb24', str(one)])
        tiles.append(one)
    return tile(tiles, '3x1', 4, 'black', temp.with_suffix('.png'), temp)


def frame(clip, at, out, info):
    """One frame at <at> seconds, 360 wide; HDR shown in standard colour the
    way the kit converts it, so the frame has the colour the edit will have."""
    _, transfer, pix_fmt, rotation = info
    if transfer in HDR:
        if pix_fmt not in DOWNLOAD:
            stop(f'Could not read the picture of {clip}.')
        cmd = ['ffmpeg-vidstab', '-nostdin', '-v', 'error', '-y', '-display_rotation', '0',
               '-noautorotate', '-hwaccel', 'videotoolbox', '-hwaccel_output_format',
               'videotoolbox_vld', '-ss', f'{at:.3f}', '-i', str(clip), '-frames:v', '1', '-vf',
               'scale_vt=color_matrix=bt709:color_primaries=bt709:color_transfer=bt709,'
               f'hwdownload,format={DOWNLOAD[pix_fmt]},{TURN.get(rotation, "")}'
               'scale=360:-2,format=yuvj420p', str(out)]
    else:
        cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', f'{at:.3f}', '-i', str(clip),
               '-frames:v', '1', '-vf', 'scale=360:-2,format=yuvj420p', str(out)]
    done = run(cmd)
    if done.returncode or not out.exists():
        stop(f'Could not take a frame at {at:.2f} s from {clip}: {done.stderr.strip()[-200:]}')


def number(beat, key, n, default=None):
    value = beat.get(key, default)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        stop(f'Beat {n}: "{key}" must be a number of seconds.')
    return float(value)


def read_plan(path):
    try:
        plan = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        stop(f'Could not read the plan {path}: {error}')
    beats = plan.get('beats') if isinstance(plan, dict) else None
    if not beats or not isinstance(beats, list):
        stop(f'The plan {path} has no "beats" list.')
    song = plan.get('song')
    if song is not None:
        if not isinstance(song, dict) or not Path(str(song.get('file', ''))).is_file():
            stop('The song file in the plan was not found.')
        song = {'file': Path(song['file']).resolve(), 'start': number(song, 'start', 'song', 0)}
    return beats, song


def main():
    if len(sys.argv) != 2:
        stop('Give the plan: storyboard.py reels/<reel>/plan.json')
    plan_path = Path(sys.argv[1])
    beats, song = read_plan(plan_path)
    out = plan_path.resolve().parent / 'storyboard'
    shutil.rmtree(out / 'frames', ignore_errors=True)
    for old in out.glob('sheet*.jpg'):
        old.unlink()
    (out / 'frames').mkdir(parents=True, exist_ok=True)
    cards, play, reel_time = [], [], 0.0
    with tempfile.TemporaryDirectory() as temp:
        strips = []
        for n, beat in enumerate(beats, 1):
            if not isinstance(beat, dict):
                stop(f'Beat {n} is not a beat.')
            clip = Path(str(beat.get('clip', '')))
            if not clip.is_file():
                stop(f'Beat {n}: clip not found: {clip}')
            photo = clip.suffix.lower() in PHOTOS
            if photo:
                length = number(beat, 'seconds', n)
                times, info = [], None
            else:
                start, end = number(beat, 'in', n), number(beat, 'out', n)
                speed = number(beat, 'speed', n, 1)
                info = probe(clip)
                if not 0 <= start < end or speed <= 0:
                    stop(f'Beat {n}: "in" must be before "out", and "speed" above 0.')
                if info[0] and start > info[0] - 0.1:
                    stop(f'Beat {n}: "in" {start} is at the very end of {clip.name} ({info[0]:.2f} s).')
                if info[0] and end > info[0] + 0.01:
                    stop(f'Beat {n}: "out" {end} is past the end of {clip.name} ({info[0]:.2f} s).')
                length = (end - start) / speed
                edge = min(0.05, (end - start) / 4)
                last = max(start, (info[0] or end) - 0.1)  # a frame before the clip ends
                times = [min(t, last) for t in (start + edge, (start + end) / 2, end - edge)]
            if length <= 0:
                stop(f'Beat {n}: its length must be above 0.')
            pics = []
            for k, at in enumerate(times or [None]):
                pic = out / 'frames' / f'beat-{n:02d}-{"abc"[k]}.jpg'
                if photo:  # sips reads iPhone HEIC photos, which ffmpeg cannot scale
                    done = run(['/usr/bin/sips', '-s', 'format', 'jpeg', '-Z', '640', str(clip),
                                '--out', str(pic)])
                    if done.returncode or not pic.exists():
                        stop(f'Beat {n}: could not read the photo {clip}.')
                else:
                    frame(clip, at, pic, info)
                pics.append(pic)
            middle = pics[len(pics) // 2]
            strips.append(strip(pics * 3 if len(pics) == 1 else pics, Path(temp) / f'beat_{n:03d}'))
            fit = 'contain' if beat.get('fit') == 'whole' else 'cover'
            field = lambda key: html.escape(str(beat.get(key, '') or ''))
            where = (f'{html.escape(clip.name)}' if photo else
                     f'{html.escape(clip.name)}, {start:.1f} to {end:.1f} s'
                     + (f', speed {speed:g}' if speed != 1 else ''))
            small = ''.join(f'<img src="frames/{p.name}" style="object-fit:{fit}">'
                            for p in (pics if len(pics) > 1 else []))
            cards.append(
                f'<article id="b{n}" onclick="playFrom({n - 1})">'
                f'<div class="pic"><img src="frames/{middle.name}" style="object-fit:{fit}">'
                f'<span class="n">{n}</span></div><div class="strip">{small}</div>'
                f'<p class="time">{reel_time:.1f} to {reel_time + length:.1f} s</p>'
                f'<p class="label">{field("label")}</p>'
                + (f'<p><b>Words</b> {field("words")}</p>' if beat.get('words') else '')
                + (f'<p><b>On screen</b> {field("text")}</p>' if beat.get('text') else '')
                + (f'<p><b>Sound</b> {field("sound")}</p>' if beat.get('sound') else '')
                + (f'<p><b>Tool</b> {field("tool")}</p>' if beat.get('tool') else '')
                + f'<p class="where">{where}</p></article>')
            play.append({'src': clip.resolve().as_uri(), 'photo': photo, 'pic': f'frames/{middle.name}',
                         'in': 0 if photo else start, 'out': 0 if photo else end,
                         'speed': 1 if photo else speed, 'at': reel_time, 'length': length,
                         'fit': fit, 'own': bool(beat.get('own_sound', bool(beat.get('words')))) or not song,
                         'text': str(beat.get('text', '') or ''), 'words': str(beat.get('words', '') or '')})
            reel_time += length
        # Six beats a sheet, two a row: each frame stays large enough to
        # read after a picture reader scales the sheet down (about 185 px).
        for k in range(0, len(strips), 6):
            sheet = out / f'sheet-{k // 6 + 1}.jpg'
            group = strips[k:k + 6]
            tile(group, f'2x{math.ceil(len(group) / 2)}', 36, '0x555555', sheet, Path(temp) / 'sheet')
    data = json.dumps({'beats': play, 'song': {'src': song['file'].as_uri(), 'start': song['start']}
                       if song else None}).replace('<', '\\u003c')
    fill = {'CARDS': '\n'.join(cards), 'LENGTH': f'{reel_time:.1f}', 'DATA': data}
    # One pass, so text from the plan is never read as a placeholder.
    page = re.sub(r'\{\{(CARDS|LENGTH|DATA)\}\}', lambda m: fill[m.group(1)], PAGE)
    (out / 'index.html').write_text(page, encoding='utf-8')
    print(out / 'index.html')


PAGE = r'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Storyboard</title>
<style>
body { margin: 0; padding: 24px; background: #111; color: #eee;
  font: 15px/1.4 -apple-system, system-ui, sans-serif; }
h1 { font-size: 20px; margin: 0 0 4px; }
.top { display: flex; gap: 24px; align-items: flex-start; flex-wrap: wrap; margin-bottom: 24px; }
.player { position: relative; width: 270px; height: 480px; background: #000; overflow: hidden;
  border-radius: 10px; flex: none; }
.player video, .player img { position: absolute; inset: 0; width: 100%; height: 100%; }
.player .hidden { visibility: hidden; }
.overlay { position: absolute; left: 8%; right: 8%; text-align: center; font-weight: 700;
  text-shadow: 0 1px 4px #000; pointer-events: none; }
#text { top: 14%; font-size: 20px; }
#words { top: 66%; font-size: 15px; }
button { font: inherit; padding: 8px 16px; border-radius: 8px; border: 0; background: #fff;
  color: #000; cursor: pointer; margin-right: 8px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 16px; }
article { background: #1d1d1d; border-radius: 10px; padding: 8px; cursor: pointer; }
article.on { outline: 3px solid #fff; }
.pic { position: relative; aspect-ratio: 9 / 16; background: #000; border-radius: 6px; overflow: hidden; }
.pic img { width: 100%; height: 100%; display: block; }
.n { position: absolute; top: 6px; left: 6px; background: #000c; border-radius: 4px; padding: 0 6px; }
.strip { display: flex; gap: 4px; margin-top: 4px; }
.strip img { width: calc((100% - 8px) / 3); aspect-ratio: 9 / 16; background: #000; border-radius: 4px; }
article p { margin: 6px 0 0; }
.time { color: #aaa; font-size: 13px; }
.label { font-weight: 600; }
.where { color: #888; font-size: 12px; }
.note { color: #aaa; max-width: 520px; }
</style></head><body>
<div class="top">
  <div class="player"><video id="v0" playsinline preload="auto"></video>
    <video id="v1" class="hidden" playsinline preload="auto"></video>
    <img id="photo" class="hidden" alt="">
    <div id="text" class="overlay"></div><div id="words" class="overlay"></div></div>
  <div><h1>Storyboard</h1>
    <p class="note">{{LENGTH}} seconds. Each card is one moment of the reel, in order, with
    frames from its start, middle and end.
    Play runs the moments one after another, with the song when there is one, so you can
    picture the first edit. It is a sketch: the grade, effects and exact cut points come in
    the edit, and a short pause between moments is the browser loading the next clip.
    Click a card to play from there.</p>
    <p><button onclick="playFrom(0)">Play</button><button onclick="halt()">Stop</button></p></div>
</div>
<div class="grid">{{CARDS}}</div>
<audio id="song" preload="auto"></audio>
<script>
const plan = {{DATA}};
const vids = [document.getElementById('v0'), document.getElementById('v1')];
const photo = document.getElementById('photo'), song = document.getElementById('song');
const text = document.getElementById('text'), words = document.getElementById('words');
let i = 0, cur = 0, timer = null;
if (plan.song) song.src = plan.song.src;
photo.src = plan.beats[0].pic; photo.style.objectFit = plan.beats[0].fit; photo.classList.remove('hidden');
function srcOf(b) { return b.src + '#t=' + b.in + ',' + b.out; }
function prepare(el, b) { if (b && !b.photo && el.getAttribute('src') !== srcOf(b)) el.src = srcOf(b); }
function halt() {
  clearTimeout(timer); vids.forEach(v => v.pause()); song.pause();
  document.querySelectorAll('article.on').forEach(a => a.classList.remove('on'));
}
function playFrom(n) {
  halt(); i = n;
  if (plan.song) { song.currentTime = plan.song.start + plan.beats[n].at; song.play(); }
  prepare(vids[cur], plan.beats[n]); step();
}
function step() {
  document.querySelectorAll('article.on').forEach(a => a.classList.remove('on'));
  if (i >= plan.beats.length) { song.pause(); return; }
  const b = plan.beats[i], el = vids[cur], other = vids[1 - cur];
  document.getElementById('b' + (i + 1)).classList.add('on');
  text.textContent = b.text; words.textContent = b.words;
  vids.forEach(v => { v.pause(); v.classList.add('hidden'); });
  photo.classList.add('hidden');
  if (b.photo) {
    photo.src = b.pic; photo.style.objectFit = b.fit; photo.classList.remove('hidden');
  } else {
    prepare(el, b);
    el.style.objectFit = b.fit; el.muted = !b.own; el.classList.remove('hidden');
    try { el.currentTime = b.in; } catch (e) {}
    el.playbackRate = b.speed; el.play().catch(() => {});
  }
  prepare(other, plan.beats[i + 1]);
  timer = setTimeout(() => { i += 1; cur = 1 - cur; step(); }, b.length * 1000);
}
</script></body></html>
'''

if __name__ == '__main__':
    main()
