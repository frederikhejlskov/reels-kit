#!/usr/bin/env python3
"""Measures how shaky a clip is, so nobody has to judge it by eye.

  shake.py <clip> [<start seconds> <end seconds>]

Give the part of the clip the reel uses, on the clip as filmed or a
copy of it. Shake is how far the camera strays from a straight line
through the second of its path around each frame, so a pan or a slow
move does not count. The number is the stray of the worse moments, in
percent of the short side of the picture. Prints one line that starts
with steady, a little shaky or quite shaky. Needs the kit's vid.stab
(run it with .tools/run python). Reads the clip only.
"""
import math, os, re, subprocess, sys, tempfile

SIDE = 540  # the short side the motion is measured at, in pixels
PAD = 0.5  # seconds measured on each side of the part asked for
# Set on one creator's golf clips (2026-12-02): the handheld shots that
# looked shaky in the reel measured 0.39 to 0.66, tripod-still ones 0.03 to
# 0.06, a camera swung away 11. Move these when eyes disagree.
# ponytail: a pan that starts or stops inside the part also reads as shake
# (about 0.8 for a quick one), so the kit may ask once too often there. A
# curve fit ends that but stops seeing slow handheld sway; pick again if
# creators get asked about clean pans.
LITTLE, QUITE = 0.15, 0.35


def stray(moves, fps, first, count):
    """moves: the camera's move per frame in pixels. Returns, for count
    frames from first, each frame's distance from a straight line through
    the second of path around it. A pan follows the line, also at the
    ends of the clip; shake does not."""
    path, at = [], 0.0
    for m in moves:
        at += m
        path.append(at)
    half = max(2, round(fps / 2))
    out = []
    for i in range(first, first + count):
        lo, hi = max(0, i - half), min(len(path), i + half + 1)
        if hi - lo < 5:
            raise ValueError("too few frames to measure")
        # least squares line a + b*t through the window, t counted from
        # this frame: the frame's distance from it is -a
        n = hi - lo
        s1 = s2 = y0 = y1 = 0.0
        for j in range(lo, hi):
            t, y = j - i, path[j] - path[i]
            s1 += t; s2 += t * t; y0 += y; y1 += y * t
        a = (y0 * s2 - s1 * y1) / (n * s2 - s1 * s1)
        out.append(-a)
    return out


def measure(lines, fps, first=0, count=None):
    """lines: vid.stab's motion file as text. Returns the shake number of
    count frames from first (all of them when count is None)."""
    dx, dy, empty = [], [], 0
    for line in lines:
        if not line.startswith("Frame"):
            continue
        found = re.findall(r"\(LM (-?\d+) (-?\d+) ", line)
        empty += not found
        # the average of the blocks, so moves under one pixel still count
        dx.append(sum(int(a) for a, _ in found) / len(found) if found else 0.0)
        dy.append(sum(int(b) for _, b in found) / len(found) if found else 0.0)
    if count is None:
        count = len(dx) - first
    count = min(count, len(dx) - first)
    if count < 1:
        raise ValueError("too few frames to measure")
    # the first frame never has blocks; more than that is a picture too
    # dark or plain to follow, which would read as steady
    if empty - 1 > len(dx) / 2:
        raise ValueError("the picture is too dark or plain to follow")
    far = sorted((a * a + b * b) ** 0.5 for a, b in zip(stray(dx, fps, first, count), stray(dy, fps, first, count)))
    return 100 * far[int(len(far) * 0.9)] / SIDE


def word(shake):
    return "quite shaky" if shake >= QUITE else "a little shaky" if shake >= LITTLE else "steady"


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        sys.exit("Could not start %s: %s" % (cmd[0], e))


def main(argv):
    if len(argv) not in (2, 4):
        sys.exit(__doc__.strip())
    clip, cut, first, count, part = argv[1], [], 0, None, None
    if len(argv) == 4:
        try:
            part = float(argv[2]), float(argv[3])
        except ValueError:
            sys.exit("Start and end are seconds, for example: shake.py clip.mov 2 5.5")
        if not all(map(math.isfinite, part)) or part[0] < 0 or part[1] <= part[0]:
            sys.exit("The end must come after the start")
    if not os.path.isfile(clip):
        sys.exit("No such clip: " + clip)
    clip = os.path.abspath(clip)  # also keeps a name that starts with - from reading as an option
    rate = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                "stream=avg_frame_rate", "-of", "csv=p=0", clip]).stdout.strip().split("/")
    try:
        fps = float(rate[0]) / (float(rate[1]) if len(rate) > 1 else 1)
    except (ValueError, ZeroDivisionError):
        sys.exit("Could not read a video frame rate from " + clip)
    if part:
        # half a second more on each side, so the first and last frames of
        # the part have a full second of path around them
        start, end = part
        before = min(PAD, start)
        cut = ["-ss", str(start - before), "-t", str(end - start + before + PAD)]
        first, count = round(before * fps), max(1, round((end - start) * fps))
    with tempfile.TemporaryDirectory() as tmp:
        trf = os.path.join(tmp, "m.trf")  # no colon or quote in this path: it sits inside a filter
        size = "scale='if(gt(iw,ih),-2,%d)':'if(gt(iw,ih),%d,-2)'" % (SIDE, SIDE)
        done = run(["ffmpeg-vidstab", "-nostdin", "-v", "error"] + cut + ["-i", clip, "-an", "-vf",
                    "%s,vidstabdetect=fileformat=1:shakiness=8:result=%s" % (size, trf), "-f", "null", "-"])
        if done.returncode or not os.path.isfile(trf):
            sys.exit("Could not measure %s: %s" % (clip, done.stderr.strip()[-300:]))
        try:
            with open(trf) as f:
                shake = measure(f, fps, first, count)
        except ValueError as e:
            sys.exit("Could not measure %s: %s" % (clip, e))
    print("%s (shake %.2f)" % (word(shake), shake))


if __name__ == "__main__":
    main(sys.argv)
