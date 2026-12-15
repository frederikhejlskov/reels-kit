#!/usr/bin/env python3
"""Map a song's sections, drops, dips, strong hits, beats and lyrics.

.tools/run python tools/cinematic/song-map.py "<song>" "<out folder>"
    [--no-lyrics] [--language auto]

Reads an audio or video file without changing it, writes <out folder>/song-map.txt
and prints the same lines. Uses librosa for energy and beats, and separates vocals
with Demucs plus local whisper-cli for timestamped lyrics when available.
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


NOISE_RE = re.compile(
    r'^\s*[\[\(]?\s*(music|instrumental|applause|laughter|silence|blank[_\s]audio|'
    r'cheering|singing|audio|sound|noise|inaudible|♪+)\s*[\]\)]?\s*$',
    re.IGNORECASE,
)


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors='replace')
    except OSError as error:
        return subprocess.CompletedProcess(cmd, 127, '', f'{cmd[0]}: {error.strerror}')


def _safe_float(value):
    if value in (None, '', 'N/A'):
        return None
    try:
        val = float(value)
        return val if math.isfinite(val) else None
    except (TypeError, ValueError):
        return None


def probe_audio(path):
    out = run([
        'ffprobe', '-v', 'error', '-select_streams', 'a:0',
        '-show_entries', 'stream=codec_type,duration:format=duration',
        '-of', 'json', str(path),
    ])
    if out.returncode == 127:
        return None, 0.0, out.stderr
    if out.returncode != 0:
        return False, 0.0, None
    try:
        data = json.loads(out.stdout or '{}')
    except ValueError:
        return False, 0.0, None
    streams = data.get('streams') or []
    has_stream = bool(streams)
    dur = _safe_float(streams[0].get('duration')) if streams else None
    if dur is None:
        dur = _safe_float(data.get('format', {}).get('duration')) or 0.0
    return has_stream, dur, None


def whisper_model(language):
    folder = Path.home() / '.cache' / 'hyperframes' / 'whisper' / 'models'
    if language == 'en':
        names = ['small.en', 'small', 'medium.en', 'medium']
    elif language == 'auto':
        names = ['small', 'medium', 'small.en', 'medium.en']
    else:
        names = ['small', 'medium']
    return next((folder / f'ggml-{n}.bin' for n in names if (folder / f'ggml-{n}.bin').exists()), None)


def smooth_labels(labels, min_bins=3):
    """Merge short blips shorter than min_bins into their neighbour."""
    if not labels:
        return []
    runs = []
    for label in labels:
        if runs and runs[-1][0] == label:
            runs[-1][1] += 1
        else:
            runs.append([label, 1])
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for i, (_, count) in enumerate(runs):
            if count < min_bins:
                if i == 0:
                    target = runs[1][0]
                elif i == len(runs) - 1:
                    target = runs[i - 1][0]
                else:
                    target = runs[i - 1][0] if runs[i - 1][1] >= runs[i + 1][1] else runs[i + 1][0]
                runs[i][0] = target
                changed = True
                break
        if changed:
            merged = []
            for label, count in runs:
                if merged and merged[-1][0] == label:
                    merged[-1][1] += count
                else:
                    merged.append([label, count])
            runs = merged
    return runs


def analyze_audio(wav_path):
    import librosa
    import numpy as np

    y, sr = librosa.load(str(wav_path), sr=22050, mono=True)
    duration = len(y) / sr if sr else 0.0
    if len(y) == 0 or float(np.max(np.abs(y))) < 1e-5:
        return {
            'duration': duration,
            'silent': True,
            'tempo': 0,
            'beats': [],
            'sections': [],
            'drops': [],
            'dips': [],
            'strong_hits': [],
        }

    # Beats and tempo
    _, beat_frames = librosa.beat.beat_track(y=y, sr=sr, trim=False)
    beat_times = librosa.frames_to_time(beat_frames, sr=sr).tolist()
    if len(beat_times) > 1:
        diffs = np.diff(beat_times)
        med = float(np.median(diffs))
        tempo = round(60.0 / med) if med > 0 else 0
    else:
        tempo = 0

    # 0.5 s RMS energy curve
    hop_sec = 0.5
    hop = max(1, int(round(sr * hop_sec)))
    frame_len = hop * 2
    rms = librosa.feature.rms(y=y, frame_length=frame_len, hop_length=hop, center=True)[0]
    peak_rms = float(np.max(rms)) if len(rms) else 0.0
    active = rms[rms > peak_rms * 0.01]
    ref = float(np.percentile(active, 85)) if len(active) else max(peak_rms, 1e-6)
    db = 20.0 * np.log10(np.maximum(rms, 1e-7) / max(ref, 1e-7))

    # Median-smooth over 3 bins (1.5 s) for stable section labels
    smoothed = np.array([
        float(np.median(db[max(0, i - 1):min(len(db), i + 2)]))
        for i in range(len(db))
    ])

    def level_name(val):
        if val < -10.0:
            return 'quiet'
        if val < -3.5:
            return 'medium'
        if val <= 2.0:
            return 'high'
        return 'peak'

    raw_labels = [level_name(v) for v in smoothed]
    runs = smooth_labels(raw_labels, min_bins=3)
    sections = []
    pos = 0
    for label, count in runs:
        start = pos * hop_sec
        end = min(duration, (pos + count) * hop_sec)
        if end > start + 0.05:
            sections.append((start, end, label))
        pos += count

    # Onset strength envelope for refining drop and strong-hit times
    onset_hop = 512
    onset = librosa.onset.onset_strength(y=y, sr=sr, hop_length=onset_hop)
    onset_times = librosa.frames_to_time(np.arange(len(onset)), sr=sr, hop_length=onset_hop)

    # Drops: sharp upward energy jumps (2 s after vs 2 s before)
    step_sec = 0.25
    step = max(1, int(round(sr * step_sec)))
    win = max(1, int(round(sr * 2.0)))
    candidates = []
    t_idx = int(round(sr * 1.5))
    end_limit = len(y) - int(round(sr * 1.0))
    while t_idx < end_limit:
        before = y[max(0, t_idx - win):t_idx]
        after = y[t_idx:min(len(y), t_idx + win)]
        b_rms = float(np.sqrt(np.mean(before ** 2))) if len(before) else 0.0
        a_rms = float(np.sqrt(np.mean(after ** 2))) if len(after) else 0.0
        a_db = 20.0 * math.log10(max(a_rms, 1e-7) / max(ref, 1e-7))
        jump = 20.0 * math.log10(max(a_rms, 1e-7) / max(b_rms, 1e-7))
        if jump >= 5.0 and a_db >= -6.0:
            candidates.append((t_idx / sr, jump))
        t_idx += step

    # Cluster nearby drop candidates and refine each to the strongest local onset
    drops = []
    if candidates:
        cluster = [candidates[0]]
        clusters = []
        for item in candidates[1:]:
            if item[0] - cluster[-1][0] <= 2.5:
                cluster.append(item)
            else:
                clusters.append(cluster)
                cluster = [item]
        clusters.append(cluster)
        for group in clusters:
            best_t, best_jump = max(group, key=lambda x: x[1])
            mask = (onset_times >= best_t - 0.25) & (onset_times <= best_t + 0.25)
            if np.any(mask):
                idx = np.flatnonzero(mask)
                best_t = float(onset_times[idx[int(np.argmax(onset[idx]))]])
            drops.append((round(best_t, 2), round(best_jump, 1)))
        drops = sorted(drops, key=lambda x: -x[1])[:8]
        drops.sort(key=lambda x: x[0])

    # Dips: quiet stretches (>= 1.5 s) that occur after the song has entered medium/high energy
    dips = []
    seen_loud = False
    for i, (start, end, label) in enumerate(sections):
        if label in ('medium', 'high', 'peak'):
            seen_loud = True
            continue
        is_tail = (i == len(sections) - 1) and (end >= duration - 0.5)
        if seen_loud and not is_tail and (end - start) >= 1.5:
            lo = max(0, int(round(start / hop_sec)))
            hi = min(len(db), int(round(end / hop_sec)))
            dip_db = float(np.median(db[lo:hi])) if hi > lo else -12.0
            dips.append((round(start, 1), round(end, 1), round(dip_db, 1)))

    # Strong hits: accented beats or onset peaks above the 75th percentile, spaced >= 0.45 s
    strong_hits = []
    if len(onset) > 0:
        thresh = float(np.percentile(onset, 75))
        scored = []
        if beat_times:
            for bt in beat_times:
                mask = (onset_times >= bt - 0.06) & (onset_times <= bt + 0.06)
                strength = float(np.max(onset[mask])) if np.any(mask) else 0.0
                if strength >= thresh and strength > 0:
                    scored.append((bt, strength))
        elif thresh > 0:
            floor = max(thresh, 0.5)
            for k in range(1, len(onset) - 1):
                if (onset[k] >= floor and onset[k] >= onset[k - 1] and onset[k] >= onset[k + 1]
                        and (onset[k] > onset[k - 1] or onset[k] > onset[k + 1])):
                    scored.append((float(onset_times[k]), float(onset[k])))
        picked = []
        for t, s in sorted(scored, key=lambda x: -x[1]):
            if all(abs(t - pt) >= 0.45 for pt, _ in picked):
                picked.append((t, s))
            if len(picked) >= 24:
                break
        strong_hits = sorted(round(t, 2) for t, _ in picked)

    return {
        'duration': duration,
        'silent': False,
        'tempo': tempo,
        'beats': [round(b, 2) for b in beat_times],
        'sections': sections,
        'drops': drops,
        'dips': dips,
        'strong_hits': strong_hits,
    }


def extract_lyrics(src, language, temp):
    import librosa
    import numpy as np

    model = whisper_model(language)
    if not model:
        return None, 'no speech model on this Mac yet'
    if not shutil.which('whisper-cli'):
        return None, 'whisper-cli not installed'
    if not shutil.which('demucs'):
        return None, 'demucs not installed'

    stereo = temp / 'stereo.wav'
    done = run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(src),
                '-vn', '-ac', '2', '-ar', '44100', str(stereo)])
    if done.returncode or not stereo.exists():
        return None, 'could not decode audio'

    sep = run(['demucs', '--shifts', '0', '--two-stems', 'vocals',
               '--other-method', 'none', '-o', str(temp / 'stems'), str(stereo)])
    vocals = temp / 'stems' / 'htdemucs' / 'stereo' / 'vocals.wav'
    if sep.returncode or not vocals.exists():
        return None, 'Demucs could not separate vocals'

    v_audio, v_sr = librosa.load(str(vocals), sr=16000, mono=True)
    if len(v_audio) == 0:
        return [], 'instrumental'
    v_rms = librosa.feature.rms(y=v_audio, frame_length=v_sr, hop_length=v_sr // 2)[0]
    if len(v_rms) == 0 or float(np.percentile(v_rms, 95)) < 0.005:
        return [], 'instrumental'

    v16 = temp / 'vocals16.wav'
    done = run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(vocals),
                '-ac', '1', '-ar', '16000', str(v16)])
    if done.returncode or not v16.exists():
        return None, 'could not prepare vocals'

    out_prefix = temp / 'lyrics'
    w_done = run(['whisper-cli', '-m', str(model), '-l', language, '-oj',
                  '-of', str(out_prefix), '-np', str(v16)])
    out_json = temp / 'lyrics.json'
    if w_done.returncode or not out_json.exists():
        return None, 'whisper-cli stopped'

    data = json.loads(out_json.read_text(encoding='utf-8', errors='replace'))
    lines = []
    for seg in data.get('transcription', []):
        text = ' '.join((seg.get('text') or '').split())
        if not text or NOISE_RE.match(text):
            continue
        start = seg['offsets']['from'] / 1000.0
        end = seg['offsets']['to'] / 1000.0
        lines.append((start, end, text))
    return lines, None


def format_map(info, lyrics, lyric_note):
    lines = [
        f'length {info["duration"]:.1f} s',
        f'tempo {info["tempo"]} bpm',
    ]
    if info['silent']:
        lines += [
            'sections: silent',
            'drops: none',
            'dips: none',
            'strong hits: none',
            'beats: none',
            'lyrics: none (silent)',
        ]
        return '\n'.join(lines) + '\n'

    if info['sections']:
        lines.append('sections:')
        for start, end, label in info['sections']:
            lines.append(f'  {start:.1f} to {end:.1f} s: {label}')
    else:
        lines.append('sections: steady')

    if info['drops']:
        lines.append('drops:')
        for t, jump in info['drops']:
            lines.append(f'  {t:.2f} s (+{jump:.1f} dB)')
    else:
        lines.append('drops: none')

    if info['dips']:
        lines.append('dips:')
        for start, end, dip_db in info['dips']:
            lines.append(f'  {start:.1f} to {end:.1f} s ({dip_db:.1f} dB)')
    else:
        lines.append('dips: none')

    if info['strong_hits']:
        lines.append('strong hits: ' + ', '.join(f'{t:.2f}' for t in info['strong_hits']) + ' s')
    else:
        lines.append('strong hits: none')

    if info['beats']:
        lines.append('beats: ' + ', '.join(f'{t:.2f}' for t in info['beats']) + ' s')
    else:
        lines.append('beats: none')

    if lyrics is None:
        lines.append(f'lyrics: skipped ({lyric_note})')
    elif not lyrics:
        reason = f' ({lyric_note})' if lyric_note else ''
        lines.append(f'lyrics: none{reason}')
    else:
        lines.append('lyrics:')
        for start, end, text in lyrics:
            lines.append(f'  {start:.1f} to {end:.1f} s: {text}')

    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('song', help='audio or video file')
    ap.add_argument('out', help='output folder for song-map.txt')
    ap.add_argument('--no-lyrics', action='store_true', help='skip vocal separation and lyrics')
    ap.add_argument('--language', default='auto', help='language code for lyrics (default auto)')
    args = ap.parse_args()

    try:
        src = Path(args.song)
        if not src.is_file():
            print(f'Song file not found: {src}')
            return 1
        has_stream, duration, missing = probe_audio(src)
        if missing:
            print(f'ffprobe is not available: {missing}')
            return 1
        if not has_stream or duration < 0.2:
            print(f'No sound found in {src}')
            return 1

        out_dir = Path(args.out)
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            print(f'Cannot write to {out_dir}')
            return 1

        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            wav = temp / 'song.wav'
            done = run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(src),
                        '-vn', '-ac', '1', '-ar', '22050', str(wav)])
            if done.returncode or not wav.exists():
                print(f'Could not read the sound in {src}')
                return 1
            info = analyze_audio(wav)
            if info['silent'] or args.no_lyrics:
                lyrics, lyric_note = None, 'turned off' if args.no_lyrics else 'silent'
            else:
                try:
                    lyrics, lyric_note = extract_lyrics(src, args.language, temp)
                except Exception as error:
                    lyrics, lyric_note = None, type(error).__name__
        text = format_map(info, lyrics, lyric_note)
        (out_dir / 'song-map.txt').write_text(text, encoding='utf-8')
        print(text, end='')
        return 0
    except Exception as error:
        first = (str(error).splitlines() or [type(error).__name__])[0]
        print(f'Could not map the song: {first}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
