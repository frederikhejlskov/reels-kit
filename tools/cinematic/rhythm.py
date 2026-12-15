#!/usr/bin/env python3
"""Compare measured cuts with speech pauses and audio beats."""
import argparse
import json
import re
import subprocess
import tempfile
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


def ms(value):
    return int((Decimal(str(value)) * 1000).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def shot_lengths_in(folder):
    """Exact shot durations in milliseconds, in order."""
    shots = folder / 'shots.txt'
    if shots.exists():
        rows = [line.split() for line in shots.read_text().splitlines() if line.strip()]
        durs = [max(0, ms(row[1]) - ms(row[0])) for row in rows if len(row) == 2]
        if durs:
            return durs
    index = (folder / 'shots' / 'index.txt').read_text()
    pattern = re.compile(r'^\d+\.jpg shot (\d+), ([0-9.]+) to ([0-9.]+) s$')
    grouped = []
    for line in index.splitlines():
        match = pattern.fullmatch(line)
        if not match:
            continue
        shot, start, end = int(match.group(1)), ms(match.group(2)), ms(match.group(3))
        if grouped and grouped[-1][0] == shot:
            grouped[-1] = (shot, grouped[-1][1], max(grouped[-1][2], end))
        else:
            grouped.append((shot, start, end))
    return [max(0, end - start) for _, start, end in grouped]


def pacing_lines(durs):
    """Describe shot-length spread, opening/ending holds and sequence."""
    if len(durs) < 2:
        return []
    short = sum(1 for d in durs if d < 600)
    medium = sum(1 for d in durs if 600 <= d <= 1500)
    held = sum(1 for d in durs if d > 1500)
    mean = sum(durs) / len(durs)
    var = sum((d - mean) ** 2 for d in durs) / len(durs)
    cv = (var ** 0.5) / mean if mean > 0 else 0.0
    spread = max(durs) - min(durs)
    kind = 'steady' if (cv < 0.22 or spread <= 250) else 'varied'
    fmt = lambda v: f'{v / 1000:.1f}'
    opening = ', '.join(fmt(d) for d in durs[:3])
    ending = fmt(durs[-1])
    shown = [fmt(d) for d in durs[:60]]
    seq = ', '.join(shown) + ' s' + (f' (+{len(durs) - 60} more)' if len(durs) > 60 else '')
    return [
        f'pace: {kind} (short {short}, medium {medium}, held {held})',
        f'opening: {opening} s; ending: {ending} s',
        f'shot lengths: {seq}',
    ]


def cuts_in(folder):
    index = (folder / 'shots' / 'index.txt').read_text()
    shots = folder / 'shots.txt'
    if shots.exists():
        rows = [line.split() for line in shots.read_text().splitlines() if line.strip()]
        starts = [ms(row[0]) for row in rows if len(row) == 2]
        offset = 0
        measure = folder / 'measure.txt'
        if measure.exists():
            match = re.search(r'^part from ([0-9.]+) s of the video$',
                              measure.read_text(), re.MULTILINE)
            if match:
                offset = ms(match.group(1))
        return [start + offset for start in starts[1:]]
    pattern = re.compile(r'^\d+\.jpg shot (\d+), ([0-9.]+) to ([0-9.]+) s$')
    cuts, previous = [], None
    for line in index.splitlines():
        match = pattern.fullmatch(line)
        if match:
            shot = int(match.group(1))
            if previous is not None and shot != previous:
                cuts.append(ms(match.group(2)))
            previous = shot
    return cuts


def measurement_end(folder, audio=None):
    measure = folder / 'measure.txt'
    details = measure.read_text() if measure.exists() else ''
    part = re.search(r'^part from ([0-9.]+) s of the video$', details, re.MULTILINE)
    offset = ms(part.group(1)) if part else 0
    shots = folder / 'shots.txt'
    if shots.exists():
        rows = [line.split() for line in shots.read_text().splitlines() if line.strip()]
        if rows:
            return ms(rows[-1][1]) + offset
    length = re.search(r'^length ([0-9.]+) s$', details, re.MULTILINE)
    if length:
        return ms(length.group(1)) + offset
    index = (folder / 'shots' / 'index.txt').read_text()
    ends = re.findall(r'^\d+\.jpg shot \d+, [0-9.]+ to ([0-9.]+) s$',
                      index, re.MULTILINE)
    if ends:
        return ms(ends[-1])
    if audio is not None:
        duration = subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=noprint_wrappers=1:nokey=1', str(audio)],
            stderr=subprocess.DEVNULL, text=True).strip()
        return ms(duration)
    raise ValueError('could not find the measured duration')


def pauses_in(path, duration=None):
    data = json.loads(path.read_text())
    if isinstance(data, list):
        if duration is None:
            raise ValueError('could not find the measured duration')
        spans = sorted((ms(s['start']), ms(s['end'])) for s in data)
    else:
        duration = ms(data['duration_seconds'])
        spans = sorted((ms(s['from']), ms(s['to'])) for s in data['segments'])
    merged = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    if not merged:
        return [(0, duration)] if duration > 0 else []
    gaps = [(0, merged[0][0])] if merged[0][0] > 0 else []
    for (_, end), (start, _) in zip(merged, merged[1:]):
        if start - end >= 150:
            gaps.append((end, start))
    end = merged[-1][1]
    if duration > end:
        gaps.append((end, duration))
    return gaps



def voice_pauses(samples, rate):
    """Find gaps in a separated vocal track, using a local speech level."""
    import numpy as np
    hop = max(1, round(rate * .01))
    window = hop * 2
    power = np.square(samples.astype(np.float64))
    power = np.pad(power, (window // 2, window // 2))
    cumulative = np.concatenate(([0.0], np.cumsum(power)))
    positions = np.arange(0, len(samples), hop)
    rms = np.sqrt(np.maximum(0, cumulative[positions + window] - cumulative[positions]) / window)
    if not len(rms) or rms.max() < 1e-6:
        raise ValueError('no voice found in separated audio')
    radius = 50
    local = np.array([rms[max(0, i - radius):i + radius + 1].max()
                      for i in range(len(rms))])
    floor = rms.max() * .001
    deep = rms < np.maximum(local * (10 ** (-12 / 20)), floor)
    quiet = rms < np.maximum(local * (10 ** (-6 / 20)), floor)
    edges = np.flatnonzero(np.diff(np.r_[False, quiet, False].astype(int)))
    gaps = []
    for a, b in zip(edges[::2], edges[1::2]):
        core = np.flatnonzero(np.diff(np.r_[False, deep[a:b], False].astype(int)))
        has_core = any((end - start) * hop / rate >= .02
                       for start, end in zip(core[::2], core[1::2]))
        if has_core and (b - a) * hop / rate >= .1:
            gaps.append((ms(a * hop / rate), ms(min(b * hop, len(samples)) / rate)))
    return gaps


def separated_pauses(path):
    import librosa
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        source = temp / 'input.wav'
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(path),
                        '-ac', '2', '-ar', '44100', str(source)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(['demucs', '--shifts', '0', '--two-stems', 'vocals',
                        '--other-method', 'none',
                        '-o', str(temp / 'stems'),
                        str(source)], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        vocals = temp / 'stems' / 'htdemucs' / 'input' / 'vocals.wav'
        samples, rate = librosa.load(str(vocals), sr=22050, mono=True)
        return voice_pauses(samples, rate)

def has_audio(path):
    streams = subprocess.check_output(
        ['ffprobe', '-v', 'error', '-select_streams', 'a',
         '-show_entries', 'stream=index', '-of', 'csv=p=0', str(path)],
        stderr=subprocess.DEVNULL, text=True)
    return bool(streams.strip())


def beats_in(path):
    import librosa
    import numpy as np
    with tempfile.TemporaryDirectory() as temp:
        wav = Path(temp) / 'audio.wav'
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(path),
                        '-ac', '1', '-ar', '22050', str(wav)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        audio, rate = librosa.load(str(wav), sr=22050, mono=True)
        _, frames = librosa.beat.beat_track(y=audio, sr=rate, trim=False)
        times = librosa.frames_to_time(frames, sr=rate)
        beats = [ms(t) for t in times]
        tempo = round(60000 / float(np.median(np.diff(beats)))) if len(beats) > 1 else 0
        return tempo, beats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('--transcript', type=Path)
    parser.add_argument('--audio', type=Path)
    args = parser.parse_args()
    try:
        cuts = cuts_in(args.folder)
        pauses = (pauses_in(args.transcript, measurement_end(args.folder, args.audio))
                  if args.transcript else None)
        sound = has_audio(args.audio) if args.audio else None
        separation_failed = False
        if pauses is not None and sound:
            try:
                pauses += separated_pauses(args.audio)
            except Exception:
                separation_failed = True
        audio = beats_in(args.audio) if sound else None
        n = len(cuts)
        lines = [f'cuts {n}']
        if separation_failed:
            lines.append('voice separation failed; speech pauses use transcript gaps only')
        if sound is False:
            lines += ['tempo: no sound', 'cuts on the beat: no sound']
        speech_count = beat_count = 0
        if n:
            if pauses is not None:
                speech_count = sum(any(a - 100 <= cut <= b + 100 for a, b in pauses)
                                   for cut in cuts)
                lines.append(f'cuts in speech pauses {speech_count} of {n} ({speech_count / n:.0%})')
            if audio is not None:
                tempo, beats = audio
                beat_count = sum(any(abs(cut - beat) <= 70 for beat in beats) for cut in cuts)
                lines += [f'tempo {tempo} bpm', f'cuts on the beat {beat_count} of {n} ({beat_count / n:.0%})']
        if not n:
            habit = 'one take'
        elif n < 4:
            habit = 'too few cuts'
        elif pauses is not None and speech_count / n >= .6:
            habit = 'cuts in speech pauses'
        elif audio is not None and beat_count / n >= .5:
            habit = 'cuts on the beat'
        else:
            habit = 'cuts free'
        lines.append(f'habit: {habit}')
        if n:
            lines += pacing_lines(shot_lengths_in(args.folder))
        result = '\n'.join(lines) + '\n'
        (args.folder / 'rhythm.txt').write_text(result)
        print(result, end='')
    except Exception as error:
        print(f'Could not read or write rhythm files: {(str(error).splitlines() or [type(error).__name__])[0]}')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
