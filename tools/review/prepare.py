#!/usr/bin/env python3
"""Make what the video reviewer reads before a reel is shown.

.tools/run python tools/review/prepare.py <reel.mp4 | frames folder> <review folder>
    [--captions <captions.srt or transcript.json>] [--plan <plan.json>]
    [--language <iso>] [--voice <file>] [--music <file>] [--split]

Writes contact sheets, full-size stills with the safe zone drawn on them,
measured numbers and report.txt into the review folder. It deletes the
folder's old verdict.txt and evidence first, so a verdict always belongs
to this evidence. A frames folder is the frames Palmier Pro saved with
inspect_timeline. --split separates the voice from the music in the
reel's own sound with Demucs, to measure one against the other.
"""
import argparse
import datetime
import difflib
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SHEET_EVERY = 2          # seconds between contact sheet tiles
SHEET_TILES = 20         # 5 x 4
HOOK_TIMES = (0.5, 1.5)
HOOK_STRIP_MAX = 10.0    # dense 2 fps opening microscope window (seconds)
HOOK_STRIP_FPS = 2
MAX_TEXT_STILLS = 12
DIFF_LINES = 40
SPEAKING = -40           # LUFS short-term: the voice is speaking above this
IMAGES = ('.png', '.jpg', '.jpeg')
# The Reels safe zone, drawn on full-size stills: a line at 10% from the
# top, a line at 20% from the bottom, and a box where the buttons sit on
# the right of the lower half.
ZONES = ('drawbox=x=0:y=ih*0.10:w=iw:h=3:color=red@0.9:t=fill,'
         'drawbox=x=0:y=ih*0.80:w=iw:h=3:color=red@0.9:t=fill,'
         'drawbox=x=iw*0.88:y=ih*0.50:w=iw*0.12:h=ih*0.30:color=red@0.9:t=3')
SHEET_SCALE = 'scale=480:-1'
FRAME_SCALE = ('scale=480:854:force_original_aspect_ratio=decrease,'
               'pad=480:854:(ow-iw)/2:(oh-ih)/2,format=rgb24')


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors='replace')
    except OSError as error:  # the tool is not on this Mac
        return subprocess.CompletedProcess(cmd, 127, '', f'{cmd[0]}: {error.strerror}')


def ffmpeg(*args):
    return run(['ffmpeg', '-nostdin', '-hide_banner', '-y', *args])


def probe(path):
    out = run(['ffprobe', '-v', 'error', '-show_entries',
               'format=duration:stream=codec_type,width,height,color_transfer',
               '-of', 'json', str(path)])
    if out.returncode == 127:
        sys.exit(f'{out.stderr}: run bash setup.sh once, then make the evidence again.')
    data = json.loads(out.stdout or '{}')
    streams = data.get('streams', [])
    video = next((s for s in streams if s.get('codec_type') == 'video'), None)
    audio = any(s.get('codec_type') == 'audio' for s in streams)
    duration = float(data.get('format', {}).get('duration') or 0)
    return video, audio, duration


def secs(value):
    return f'{value:.1f} s'


# ---- pictures -------------------------------------------------------------

def still(src, at, out):
    done = ffmpeg('-v', 'error', '-ss', f'{at:.3f}', '-i', str(src),
                  '-frames:v', '1', '-vf', ZONES, str(out))
    return done.returncode == 0 and out.exists()


def text_times(cues, duration):
    """Moments right after the on-screen text changes, at most MAX_TEXT_STILLS."""
    times, last = [], -10.0
    for start, _ in cues:
        at = start + 0.15
        if at - last >= 1.0 and at < duration:
            times.append(at)
            last = at
    if len(times) > MAX_TEXT_STILLS:
        step = (len(times) - 1) / (MAX_TEXT_STILLS - 1)
        times = [times[round(i * step)] for i in range(MAX_TEXT_STILLS)]
    return times


def frame_order(path):
    number = re.match(r'(\d+(?:\.\d+)?)', path.stem)
    return (float(number.group(1)) if number else float('inf'), path.name)


# ---- measurements ---------------------------------------------------------

def video_faults(src):
    log = ffmpeg('-nostats', '-i', str(src), '-map', '0:v:0', '-vf',
                 'blackdetect=d=0.1:pix_th=0.10,freezedetect=n=-60dB:d=0.5',
                 '-f', 'null', '-').stderr
    black = [(float(a), float(b)) for a, b in
             re.findall(r'black_start:\s*([\d.]+)\s+black_end:\s*([\d.]+)', log)]
    starts = [float(x) for x in re.findall(r'freeze_start:\s*([\d.]+)', log)]
    ends = [float(x) for x in re.findall(r'freeze_end:\s*([\d.]+)', log)]
    return black, starts, ends


def audio_silence(src, duration):
    """Detect silent gaps of 0.4 s or longer in the audio track."""
    log = ffmpeg('-nostats', '-i', str(src), '-map', '0:a:0', '-af',
                 'silencedetect=n=-45dB:d=0.4', '-f', 'null', '-').stderr
    gaps, cur = [], None
    for line in log.splitlines():
        ms = re.search(r'silence_start:\s*(-?[\d.]+)', line)
        if ms:
            cur = max(0.0, float(ms.group(1)))
            continue
        me = re.search(r'silence_end:\s*(-?[\d.]+)', line)
        if me and cur is not None:
            gaps.append((cur, max(cur, float(me.group(1)))))
            cur = None
    if cur is not None:
        gaps.append((cur, max(cur, duration)))
    return gaps


def video_pacing(src, duration, temp):
    """Measure rendered shots, flash cuts (<0.25 s) and metronome pacing."""
    link = temp / f'pace{src.suffix or ".mp4"}'
    try:
        link.symlink_to(src.resolve())
    except OSError:
        link = src
    done = run(['scenedetect', '-q', '-i', str(link), '-m', '0.1s', '-o', str(temp),
                'detect-adaptive', 'list-scenes', '-f', 'shots.csv'])
    csv_path = temp / 'shots.csv'
    if done.returncode == 127:
        return None, 'scenedetect unavailable'
    if done.returncode or not csv_path.exists():
        return None, 'scenedetect stopped'
    shots = []
    lines = csv_path.read_text(encoding='utf-8', errors='replace').splitlines()
    if len(lines) >= 2:
        headers = [h.strip() for h in lines[1].split(',')]
        if 'Start Time (seconds)' in headers and 'End Time (seconds)' in headers:
            si = headers.index('Start Time (seconds)')
            ei = headers.index('End Time (seconds)')
            for row in lines[2:]:
                cols = row.split(',')
                if len(cols) > max(si, ei):
                    try:
                        s, e = float(cols[si]), float(cols[ei])
                        if e > s:
                            shots.append((s, e))
                    except ValueError:
                        pass
    if not shots:
        shots = [(0.0, duration)] if duration > 0 else []
    durs = [e - s for s, e in shots]
    if not durs:
        return None, 'no shots found'
    ordered = sorted(durs)
    n = len(ordered)
    mid = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2
    lo, hi = ordered[0], ordered[-1]
    flashes = [(s, e) for s, e in shots if (e - s) < 0.25]
    if n == 1:
        pace = 'one take'
    else:
        mean = sum(durs) / n
        cv = ((sum((d - mean) ** 2 for d in durs) / n) ** 0.5) / mean if mean > 0 else 0.0
        is_steady = n >= 6 and (cv < 0.15 or (hi - lo) <= 0.35)
        if is_steady and mid <= 1.2:
            pace = 'steady (possible metronome: almost every shot is the same length)'
        elif is_steady:
            pace = 'steady'
        else:
            pace = 'varied'
    return {'n': n, 'mid': mid, 'lo': lo, 'hi': hi, 'flashes': flashes, 'pace': pace}, None


def _finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def plan_duration(path):
    """Total planned length in seconds from a reels/<reel>/plan.json file."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    beats = data.get('beats') if isinstance(data, dict) else None
    if not isinstance(beats, list) or not beats:
        return None
    total = 0.0
    for b in beats:
        if not isinstance(b, dict):
            return None
        if 'seconds' in b:
            sec = _finite_number(b['seconds'])
            if sec is None or sec <= 0:
                return None
            total += sec
        else:
            start = _finite_number(b.get('in'))
            end = _finite_number(b.get('out'))
            speed = _finite_number(b.get('speed', 1))
            if start is None or end is None or speed is None:
                return None
            if start < 0 or end <= start or speed <= 0:
                return None
            total += (end - start) / speed
    return total if total > 0 else None


def loudness(path):
    """Integrated loudness, true peak and short-term loudness per second."""
    log = ffmpeg('-nostats', '-i', str(path), '-map', '0:a:0',
                 '-af', 'ebur128=peak=true', '-f', 'null', '-').stderr
    if 'Summary:' not in log:
        return None
    body, summary = log.rsplit('Summary:', 1)
    short = {}
    for t, s in re.findall(r't:\s*([\d.]+)\s.*?S:\s*(-?[\d.]+|-inf)', body):
        second = int(float(t))
        if float(t) - second < 0.1 and s != '-inf':
            short[second] = float(s)
    level = re.search(r'I:\s*(-?[\d.]+) LUFS', summary)
    peak = re.search(r'Peak:\s*(-?[\d.]+|-inf) dBFS', summary)
    return {'I': float(level.group(1)) if level else None,
            'peak': peak.group(1) if peak else None, 'short': short}


def describe(name, sound):
    if not sound or sound['I'] is None or sound['peak'] is None:
        return f'{name}: could not be measured'
    return f'{name}: integrated {sound["I"]} LUFS, true peak {sound["peak"]} dBTP'


def voice_over_music(voice, music):
    lines = [describe('voice', voice), describe('music', music)]
    if 'could not' in lines[0] + lines[1]:
        return lines
    lines.append(f'voice over music, whole reel: {voice["I"] - music["I"]:+.1f} LU')
    gaps = [(voice['short'][s] - music['short'].get(s, -70.0), s)
            for s in voice['short'] if voice['short'][s] > SPEAKING]
    if gaps:
        gap, at = min(gaps)
        lines.append(f'voice over music, smallest while speaking: {gap:+.1f} LU at {at} s'
                     ' (3-second loudness, every second)')
    else:
        lines.append('voice over music while speaking: no speech heard in the voice')
    return lines


def split(src, temp):
    wav = temp / 'mix.wav'
    ffmpeg('-v', 'error', '-i', str(src), '-ac', '2', '-ar', '44100', str(wav))
    done = run(['demucs', '--shifts', '0', '--two-stems', 'vocals',
                '--other-method', 'add', '-o', str(temp / 'stems'), str(wav)])
    stems = temp / 'stems' / 'htdemucs' / 'mix'
    voice, music = stems / 'vocals.wav', stems / 'no_vocals.wav'
    if done.returncode or not voice.exists() or not music.exists():
        return None, None
    return voice, music


# ---- captions and speech --------------------------------------------------

def srt_cues(text):
    cues = []
    for block in re.split(r'\n\s*\n', text.replace('\r', '')):
        lines = block.strip().split('\n')
        for i, line in enumerate(lines):
            m = re.match(r'(\d+):(\d+):(\d+)[,.](\d+)\s*-->', line)
            if m:
                h, mi, s, ms = (int(x) for x in m.groups())
                words = ' '.join(lines[i + 1:]).strip()
                cues.append((h * 3600 + mi * 60 + s + ms / 1000, re.sub(r'<[^>]+>', '', words)))
                break
    return cues


def json_cues(node):
    """Timed text in a transcript: the deepest pieces that carry text and a time."""
    found = []
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
    for child in children:
        if isinstance(child, (dict, list)):
            found += json_cues(child)
    if found or not isinstance(node, dict):
        return found
    text = node.get('text', node.get('word'))
    start = node.get('start', node.get('from'))
    if isinstance(text, str) and isinstance(start, (int, float)):
        return [(float(start), text)]
    return []


def read_cues(path):
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    if Path(path).suffix.lower() == '.json':
        return sorted(json_cues(json.loads(text)), key=lambda c: c[0])
    return srt_cues(text)


def words(text):
    return [w.replace("'", '').replace('\u2019', '')
            for w in re.findall(r"[\w'\u2019]+", text.lower())]


def timed_words(cues):
    out = []
    for start, text in cues:
        out += [(start, w) for w in words(text)]
    return out


def whisper_model(language):
    folder = Path.home() / '.cache' / 'hyperframes' / 'whisper' / 'models'
    names = ['small.en', 'small', 'medium.en', 'medium'] if language == 'en' else ['small', 'medium']
    return next((folder / f'ggml-{n}.bin' for n in names if (folder / f'ggml-{n}.bin').exists()), None)


def heard(audio, language, temp):
    model = whisper_model(language)
    if not model:
        return None, 'no speech model on this Mac yet (it arrives with the first transcript)'
    wav = temp / 'speech.wav'
    ffmpeg('-v', 'error', '-i', str(audio), '-ac', '1', '-ar', '16000', str(wav))
    done = run(['whisper-cli', '-m', str(model), '-l', language, '-oj',
                '-of', str(temp / 'heard'), '-np', str(wav)])
    out = temp / 'heard.json'
    if done.returncode or not out.exists():
        return None, f'whisper-cli stopped: {(done.stderr or done.stdout).strip()[-200:]}'
    data = json.loads(out.read_text(encoding='utf-8', errors='replace'))
    cues = [(seg['offsets']['from'] / 1000, seg['text']) for seg in data.get('transcription', [])]
    return timed_words(cues), model.name


def speech_diff(caption_words, heard_words):
    a = [w for _, w in caption_words]
    b = [w for _, w in heard_words]
    match = difflib.SequenceMatcher(None, a, b, autojunk=False)
    lines = []
    for op, i1, i2, j1, j2 in match.get_opcodes():
        if op == 'equal':
            continue
        at = caption_words[i1][0] if i1 < len(a) else heard_words[j1][0] if j1 < len(b) else 0
        lines.append(f'{at:6.1f} s  captions: "{" ".join(a[i1:i2])}"  heard: "{" ".join(b[j1:j2])}"')
    same = sum(size for _, _, size in match.get_matching_blocks())
    return same, lines


# ---- main -----------------------------------------------------------------

def clear(out):
    for name in ('verdict.txt', 'report.txt', 'speech-diff.txt', 'hook_sheet.png'):
        (out / name).unlink(missing_ok=True)
    for pattern in ('sheet_*.png', 'still_*.png', 'frame_*.png'):
        for old in out.glob(pattern):
            old.unlink()


def from_video(src, out, args, cues, report, temp):
    video, has_sound, duration = probe(src)
    if not video:
        sys.exit(f'No picture in {src}: give the rendered reel or a frames folder.')
    transfer = video.get('color_transfer') or 'not tagged'
    hdr = transfer in ('arib-std-b67', 'smpte2084')
    report += [f'length: {secs(duration)}, {video.get("width")}x{video.get("height")}',
               f'colour: transfer {transfer}' +
               (' (HDR: not standard colour, a fault)' if hdr else ' (standard colour)')]

    ffmpeg('-v', 'error', '-i', str(src), '-vf',
           f'fps=1/{SHEET_EVERY},{SHEET_SCALE},tile=5x4:padding=8:color=gray', str(out / 'sheet_%02d.png'))
    sheets = sorted(out.glob('sheet_*.png'))
    report.append(f'contact sheets: one tile every {SHEET_EVERY} s, left to right then top to '
                  f'bottom; sheet N tile K shows second {SHEET_EVERY * SHEET_TILES}*(N-1) + '
                  f'{SHEET_EVERY}*(K-1); grey tiles are unused')
    report += [f'  {p}' for p in sheets] or ['  none made']

    report.append('full-size stills (red lines: 10% from the top and 20% from the bottom; '
                  'red box: the buttons on the right):')
    for at in HOOK_TIMES:
        p = out / f'still_hook_{at:.1f}s.png'
        if at < duration and still(src, at, p):
            report.append(f'  hook at {at:.1f} s: {p}')
    for at in text_times(cues, duration):
        p = out / f'still_text_{at:06.2f}s.png'
        if still(src, at, p):
            report.append(f'  text change at {at:.2f} s: {p}')

    hook_end = min(HOOK_STRIP_MAX, duration)
    hook_sheet = out / 'hook_sheet.png'
    if hook_end > 0:
        ffmpeg('-v', 'error', '-t', f'{hook_end:.3f}', '-i', str(src), '-vf',
               f'fps={HOOK_STRIP_FPS},{SHEET_SCALE},tile=5x4:padding=8:color=gray',
               '-frames:v', '1', '-update', '1', str(hook_sheet))
    if hook_sheet.exists():
        report.append(f'hook strip (0 to {hook_end:.1f} s, every 0.5 s, left to right then '
                      f'top to bottom): {hook_sheet}')
    hook_cues = [(at, text) for at, text in cues if at <= HOOK_STRIP_MAX]
    if hook_cues:
        report.append('hook words (0 to 10 s):')
        report += [f'  {at:5.2f} s  {text}' for at, text in hook_cues[:20]]

    pacing, pace_note = video_pacing(src, duration, temp)
    if pacing:
        report.append(f'shots: {pacing["n"]} (typical {pacing["mid"]:.1f} s, '
                      f'shortest {pacing["lo"]:.1f} s, longest {pacing["hi"]:.1f} s)')
        report.append(f'pacing: {pacing["pace"]}')
        report.append('flash cuts (under 0.25 s): ' +
                      (', '.join(f'{a:.2f}-{b:.2f} s' for a, b in pacing['flashes']) or 'none'))
    else:
        report.append(f'pacing: not measured ({pace_note})')

    if args.plan:
        planned = plan_duration(args.plan)
        if planned is not None:
            diff = duration - planned
            note = ' (differs from plan by more than 1 s)' if abs(diff) > 1.0 else ''
            report.append(f'plan length: {planned:.1f} s (reel is {duration:.1f} s, '
                          f'diff {diff:+.1f} s){note}')
        else:
            report.append(f'plan length: could not be read from {args.plan}')

    black, starts, ends = video_faults(src)
    report.append('black frames: ' + (', '.join(f'{a:.2f}-{b:.2f} s' for a, b in black) or 'none'))
    frozen = [f'{a:.2f}-{(ends[i] if i < len(ends) else duration):.2f} s'
              for i, a in enumerate(starts)]
    report.append('frozen picture (0.5 s or longer): ' + (', '.join(frozen) or 'none'))

    if not has_sound:
        report.append('sound: none in the file')
        return None
    report.append(describe('sound, whole mix', loudness(src)))
    silences = audio_silence(src, duration)
    report.append('silent gaps (0.4 s or longer): ' +
                  (', '.join(f'{a:.2f}-{b:.2f} s' for a, b in silences) or 'none'))
    voice_file = args.voice
    if args.split:
        voice_file, music_file = split(src, temp)
        if voice_file:
            report.append('voice and music separated from the mix with Demucs:')
            report += ['  ' + line for line in voice_over_music(loudness(voice_file), loudness(music_file))]
        else:
            report.append('voice and music: Demucs could not separate them')
    return voice_file or src


def from_frames(src, out, report, temp):
    frames = sorted((p for p in src.iterdir() if p.suffix.lower() in IMAGES), key=frame_order)
    if not frames:
        sys.exit(f'No .png or .jpg frames in {src}.')
    report.append('frames (red lines: 10% from the top and 20% from the bottom; '
                  'red box: the buttons on the right):')
    for i, frame in enumerate(frames, 1):
        p = out / f'frame_{i:03d}.png'
        ffmpeg('-v', 'error', '-i', str(frame), '-vf', ZONES, str(p))
        # Each tile made on its own, so frames of other sizes still fit.
        ffmpeg('-v', 'error', '-i', str(frame), '-vf', FRAME_SCALE, str(temp / f'tile_{i:03d}.png'))
        report.append(f'  {p} = {frame.name}')
    ffmpeg('-v', 'error', '-framerate', '1', '-i', str(temp / 'tile_%03d.png'),
           '-vf', 'tile=5x4:padding=8:color=gray', str(out / 'sheet_%02d.png'))
    report.append('contact sheets of those frames, in the same order, left to right then top to bottom:')
    report += [f'  {p}' for p in sorted(out.glob('sheet_*.png'))]
    report.append('not measured on frames: sound, speech, black or frozen picture, '
                  'measured cut pacing, flash cuts, silent gaps, plan length and the '
                  'colour tag; the exported file is measured for them when it is made')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('source')
    ap.add_argument('review')
    ap.add_argument('--captions', help='the captions burned in: captions.srt or transcript.json')
    ap.add_argument('--plan', help='reels/<reel>/plan.json, to compare rendered length against the plan')
    ap.add_argument('--language', default='auto', help='the reel language, as an iso code')
    ap.add_argument('--voice', help='the voice track alone, at its level in the edit')
    ap.add_argument('--music', help='the music track alone, at its level in the edit')
    ap.add_argument('--split', action='store_true', help='separate voice and music from the reel')
    args = ap.parse_args()
    src, out = Path(args.source), Path(args.review).resolve()
    if not src.exists():
        sys.exit(f'Not found: {src}')
    if args.captions and not Path(args.captions).is_file():
        sys.exit(f'Captions file not found: {args.captions}')
    if args.plan and not Path(args.plan).is_file():
        sys.exit(f'Plan file not found: {args.plan}')
    out.mkdir(parents=True, exist_ok=True)
    clear(out)
    cues = read_cues(args.captions) if args.captions else []
    report = ['Reel review evidence', f'source: {src.resolve()}',
              f'made: {datetime.datetime.now().isoformat(timespec="seconds")}',
              f'captions: {Path(args.captions).resolve() if args.captions else "none given"}']
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        speech = from_frames(src, out, report, temp) if src.is_dir() else from_video(src, out, args, cues, report, temp)
        if args.voice or args.music:
            report.append('voice and music tracks given:')
            report += ['  ' + line for line in voice_over_music(
                loudness(args.voice) if args.voice else None,
                loudness(args.music) if args.music else None)]
        if not args.captions:
            report.append('speech check: no captions given, so none (a reel without captions)')
        elif not cues:
            report.append(f'speech check: none, no timed text found in {args.captions}')
        elif not speech:
            report += ['speech check: no sound to compare with; caption lines:'] + \
                      [f'  {at:6.2f} s  {text}' for at, text in cues]
        else:
            caption_words = timed_words(cues)
            heard_words, note = heard(speech, args.language, temp)
            if heard_words is None:
                report.append(f'speech check: not run, {note}')
            else:
                same, lines = speech_diff(caption_words, heard_words)
                total = len(caption_words)
                share = f'{100 * same / total:.0f}%' if total else 'no words'
                diff = out / 'speech-diff.txt'
                diff.write_text(encoding='utf-8', data=
                    f'Captions against the words heard in the reel ({note}, language {args.language}).\n'
                    f'Caption words heard: {same} of {total}; words heard: {len(heard_words)}.\n'
                    + ('\n'.join(lines[:DIFF_LINES]) or 'No differences.') +
                    (f'\n... and {len(lines) - DIFF_LINES} more' if len(lines) > DIFF_LINES else '') + '\n')
                report.append(f'speech check: {same} of {total} caption words heard ({share}), '
                              f'{len(lines)} differences: {diff}')
    (out / 'report.txt').write_text('\n'.join(report) + '\n', encoding='utf-8')
    print(out / 'report.txt')


if __name__ == '__main__':
    main()
