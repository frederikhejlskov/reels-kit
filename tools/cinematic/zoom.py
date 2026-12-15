#!/usr/bin/env python3
"""Dense HDR-safe frame strip for timing a fast action or cut.

.tools/run python tools/cinematic/zoom.py "<video>" "<out folder>" <start> <length>
    [--fps 2]

Reads the video without changing it, converts iPhone HDR to standard colour,
extracts frames over [start, start + length] (default 2 fps, capped at 40
frames), writes individual frames, index.txt with exact source timestamps,
and readable 4x2 contact sheets (sheet-1.jpg, ...) with timestamps drawn on
each tile.
"""
import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path


MAX_FRAMES = 40
TILE_W = 240
TILE_H = 426
COLS = 4
ROWS = 2
PER_SHEET = COLS * ROWS
GAP = 8
HDR = ('arib-std-b67', 'smpte2084')
DOWNLOAD = {
    'yuv420p': 'nv12', 'nv12': 'nv12',
    'yuv420p10le': 'p010le', 'p010le': 'p010le',
    'yuv422p10le': 'p210le', 'p210le': 'p210le',
    'yuv444p10le': 'p410le', 'p410le': 'p410le',
    'yuv444p12le': 'p416le',
}
TURN = {
    '-90': 'transpose=1,', '270': 'transpose=1,',
    '90': 'transpose=2,', '-270': 'transpose=2,',
    '180': 'hflip,vflip,', '-180': 'hflip,vflip,',
}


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


def _parse_fps(value):
    if not value or value in ('0/0', 'N/A'):
        return 30.0
    try:
        if '/' in str(value):
            num, den = str(value).split('/', 1)
            d = float(den)
            fps = float(num) / d if d > 0 else 0.0
        else:
            fps = float(value)
        return fps if math.isfinite(fps) and fps > 0 else 30.0
    except (TypeError, ValueError):
        return 30.0


def probe(path):
    out = run([
        'ffprobe', '-v', 'error', '-select_streams', 'V:0',
        '-show_entries',
        'stream=width,height,avg_frame_rate,pix_fmt,color_transfer,duration:'
        'stream_side_data=rotation:format=duration',
        '-of', 'json', str(path),
    ])
    if out.returncode == 127:
        return {'missing_tool': out.stderr}
    if out.returncode != 0:
        return None
    try:
        data = json.loads(out.stdout or '{}')
    except ValueError:
        return None
    streams = data.get('streams') or []
    if not streams:
        return None
    s = streams[0]
    rot = ''
    for side in s.get('side_data_list', []):
        if 'rotation' in side:
            rval = _safe_float(side['rotation'])
            rot = str(int(round(rval))) if rval is not None else str(side['rotation'])
    length = _safe_float(s.get('duration'))
    if length is None:
        length = _safe_float(data.get('format', {}).get('duration')) or 0.0
    return {
        'duration': length,
        'fps': _parse_fps(s.get('avg_frame_rate')),
        'transfer': s.get('color_transfer', ''),
        'pix_fmt': s.get('pix_fmt', ''),
        'rotation': rot,
    }


def extract_frame(src, at, out_jpg, info):
    """Frame-accurate HDR-safe single frame at <at> s, 360 wide."""
    fast = max(0.0, at - 2.0)
    fine = at - fast
    if info['transfer'] in HDR:
        dl = DOWNLOAD.get(info['pix_fmt'])
        if not dl:
            return False, f'Could not read the pixel format of {src.name}'
        turn = TURN.get(info['rotation'], '')
        cmd = [
            'ffmpeg-vidstab', '-nostdin', '-v', 'error', '-y',
            '-display_rotation', '0', '-noautorotate',
            '-hwaccel', 'videotoolbox', '-hwaccel_output_format', 'videotoolbox_vld',
            '-ss', f'{fast:.3f}', '-i', str(src), '-ss', f'{fine:.3f}',
            '-frames:v', '1', '-an', '-vf',
            'scale_vt=color_matrix=bt709:color_primaries=bt709:color_transfer=bt709,'
            f'hwdownload,format={dl},{turn}scale=360:-2,format=yuvj420p',
            str(out_jpg),
        ]
    else:
        cmd = [
            'ffmpeg', '-nostdin', '-v', 'error', '-y',
            '-ss', f'{fast:.3f}', '-i', str(src), '-ss', f'{fine:.3f}',
            '-frames:v', '1', '-an', '-vf', 'scale=360:-2,format=yuvj420p',
            str(out_jpg),
        ]
    done = run(cmd)
    if done.returncode or not out_jpg.exists():
        return False, (done.stderr or done.stdout).strip()[-200:]
    return True, ''


def make_sheets(items, out_dir):
    """Build 4x2 sheets with crisp timestamps drawn in the top-left of each tile."""
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', 18)
    except Exception:
        try:
            font = ImageFont.load_default(size=16)
        except TypeError:
            font = ImageFont.load_default()

    sheets = []
    for s_idx in range(0, len(items), PER_SHEET):
        batch = items[s_idx:s_idx + PER_SHEET]
        rows = math.ceil(len(batch) / COLS)
        cols = min(COLS, len(batch))
        w = cols * TILE_W + (cols + 1) * GAP
        h = rows * TILE_H + (rows + 1) * GAP
        canvas = Image.new('RGB', (w, h), (34, 34, 34))
        draw = ImageDraw.Draw(canvas)
        for i, (jpg, ts) in enumerate(batch):
            r, c = divmod(i, COLS)
            x0 = GAP + c * (TILE_W + GAP)
            y0 = GAP + r * (TILE_H + GAP)
            with Image.open(jpg) as im:
                im = im.convert('RGB')
                scale = min(TILE_W / im.width, TILE_H / im.height)
                nw, nh = max(1, round(im.width * scale)), max(1, round(im.height * scale))
                resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
            tile_bg = Image.new('RGB', (TILE_W, TILE_H), (0, 0, 0))
            tile_bg.paste(resized, ((TILE_W - nw) // 2, (TILE_H - nh) // 2))
            canvas.paste(tile_bg, (x0, y0))
            label = f'{ts:.2f} s'
            bbox = draw.textbbox((0, 0), label, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.rectangle([x0 + 6, y0 + 6, x0 + 14 + tw, y0 + 12 + th], fill=(0, 0, 0))
            draw.text((x0 + 10, y0 + 8), label, fill=(255, 255, 255), font=font)
        sheet = out_dir / f'sheet-{s_idx // PER_SHEET + 1}.jpg'
        canvas.save(sheet, quality=90)
        sheets.append(sheet)
    return sheets


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('video', help='video file to inspect')
    ap.add_argument('out', help='output folder')
    ap.add_argument('start', type=float, help='start time in seconds')
    ap.add_argument('length', type=float, help='length in seconds')
    ap.add_argument('--fps', type=float, default=2.0, help='frames per second (0.5 to 4, default 2)')
    args = ap.parse_args()

    try:
        src = Path(args.video)
        if not src.is_file():
            print(f'Video file not found: {src}')
            return 1
        if not (math.isfinite(args.start) and math.isfinite(args.length) and math.isfinite(args.fps)):
            print('Start, length and fps must be finite numbers.')
            return 1
        if args.start < 0 or args.length <= 0:
            print('Start must be 0 or above and length must be above 0.')
            return 1
        if not (0.5 <= args.fps <= 4.0):
            print('Frames per second must be between 0.5 and 4.')
            return 1

        info = probe(src)
        if info and info.get('missing_tool'):
            print(f'ffprobe is not available: {info["missing_tool"]}')
            return 1
        if not info or info['duration'] < 0.2:
            print(f'Not a video: {src}')
            return 1
        dur = info['duration']
        margin = max(0.1, 2.0 / info['fps'])
        last_valid = max(0.0, dur - margin)
        if args.start > last_valid + 1e-6:
            print(f'Start {args.start:.2f} s is past the end of {src.name} ({dur:.2f} s).')
            return 1

        end = min(args.start + args.length, dur)
        span = max(0.05, end - args.start)
        fps = args.fps
        capped = False
        n_frames = max(1, int(math.floor(span * fps + 1e-6)))
        if n_frames > MAX_FRAMES:
            n_frames = MAX_FRAMES
            fps = n_frames / span
            capped = True

        out_dir = Path(args.out)
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            print(f'Cannot write to {out_dir}')
            return 1

        step = 1.0 / fps if fps > 0 else span
        times = [min(args.start + i * step, last_valid) for i in range(n_frames)]

        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            staged = []
            for i, ts in enumerate(times, 1):
                tmp_jpg = temp / f'f_{i:03d}.jpg'
                ok, err = extract_frame(src, ts, tmp_jpg, info)
                if not ok:
                    print(f'Could not take frame at {ts:.2f} s from {src.name}: {err}')
                    return 1
                staged.append((tmp_jpg, ts))

            # Commit only after every frame succeeded so out_dir is never half-written.
            for pat in ('frame_*.jpg', 'sheet-*.jpg'):
                for old in out_dir.glob(pat):
                    old.unlink(missing_ok=True)
            (out_dir / 'index.txt').unlink(missing_ok=True)

            items = []
            index_lines = []
            for i, (tmp_jpg, ts) in enumerate(staged, 1):
                dest = out_dir / f'frame_{i:03d}.jpg'
                dest.write_bytes(tmp_jpg.read_bytes())
                items.append((dest, ts))
                index_lines.append(f'{dest.name}  {ts:.2f} s')

            (out_dir / 'index.txt').write_text('\n'.join(index_lines) + '\n', encoding='utf-8')
            sheets = make_sheets(items, out_dir)

        note = f' (capped at {MAX_FRAMES} frames)' if capped else ''
        print(f'zoom: {src.name}, {args.start:.2f} to {end:.2f} s ({len(items)} frames at {fps:.2f} fps{note})')
        for s in sheets:
            print(f'sheet: {s}')
        print(f'index: {out_dir / "index.txt"}')
        return 0
    except Exception as error:
        first = (str(error).splitlines() or [type(error).__name__])[0]
        print(f'Could not zoom {args.video}: {first}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
