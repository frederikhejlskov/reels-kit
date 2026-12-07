#!/usr/bin/env python3
"""Keyframe rows for Palmier Pro's set_keyframes, for the kit's effects.

  keyframes.py whip-out <clip frames> [<start scale>]  shot leaving
  keyframes.py whip-in [<end scale>]   first 6 frames of the shot arriving
  keyframes.py whip-through <clip frames> [<scale>]  both ends of a shot
  keyframes.py wipe <start frame>      30-frame before/after wipe
  keyframes.py wall   shot into the centre of a 3x3 wall, tiles pop in

Prints one JSON line per property: {"property": ..., "keyframes": [...]}.
Wipe lines also have a "clip" key identifying the target clip.
Frames count from the clip's own start. Position is the top-left corner
and scale the width and height, both as parts of the frame (1.0 fills
it). The wipe also prints a "line" clip payload: position rows for the thin
white line image. See tools/effects/effects.md.
"""
import json
import sys

STEPS = 5     # rows k = 0..5: the move takes 6 frames
SHIFT = 0.08  # how far the shot travels, as a part of the frame width
BLUR = 50.0   # px of blur at the fastest point
WIPE = 30     # frames
LINE = 0.00185  # half of a 4 px line on a 1080 px frame
WALL = 12  # frames the shot takes to shrink into the centre tile


def r4(x):
    return round(x + 0.0, 4) + 0.0


def rows(frames, values):
    return [[f, *[r4(v) for v in vs], "linear"] for f, vs in zip(frames, values)]


def emit(prop, frames, values, clip=None):
    payload = {"property": prop, "keyframes": rows(frames, values)}
    if clip:
        payload = {"clip": clip, **payload}
    print(json.dumps(payload))


def whip(frames, amounts, leaving, output=emit):
    # amount 0 = still, 1 = fully moved. The shot grows by 2 x SHIFT x
    # amount so the move never shows an empty edge.
    output("position", frames, [(-2 * SHIFT * a if leaving else 0.0, -SHIFT * a) for a in amounts])
    output("scale", frames, [(1 + 2 * SHIFT * a, 1 + 2 * SHIFT * a) for a in amounts])
    output("blur", frames, [(BLUR * a,) for a in amounts])


def whip_out_scaled(n, start, output=emit):
    frames = list(range(n - 6, n))
    amounts = [(k / STEPS) ** 3 for k in range(STEPS + 1)]
    positions, scales = [], []
    for amount in amounts:
        factor = 1 + 2 * SHIFT * amount
        scale = r4(start * factor)
        y = r4(-(scale - 1) / 2)
        x = r4(y - (factor - 1) / 2)
        positions.append((x, y))
        scales.append((scale, scale))
    if frames[0] != 0:
        centre = r4(-(start - 1) / 2)
        output("position", [0] + frames, [(centre, centre)] + positions)
        output("scale", [0] + frames, [(start, start)] + scales)
    else:
        output("position", frames, positions)
        output("scale", frames, scales)
    output("blur", frames, [(BLUR * a,) for a in amounts])


def whip_in_scaled(end, output=emit):
    amounts = [(1 - k / STEPS) ** 3 for k in range(STEPS + 1)]
    positions, scales = [], []
    for amount in amounts:
        factor = 1 + 2 * SHIFT * amount
        scale = r4(end * factor)
        y = r4(-(scale - 1) / 2)
        x = r4(y + (factor - 1) / 2)
        positions.append((x, y))
        scales.append((scale, scale))
    output("position", range(6), positions)
    output("scale", range(6), scales)
    output("blur", range(6), [(BLUR * a,) for a in amounts])


def whip_through(n, scale):
    tracks = {}

    def collect(prop, frames, values):
        tracks.setdefault(prop, []).extend(rows(frames, values))

    if scale == 1:
        whip(range(6), [(1 - k / STEPS) ** 3 for k in range(6)],
             False, collect)
        whip(range(n - 6, n), [(k / STEPS) ** 3 for k in range(6)],
             True, collect)
    else:
        whip_in_scaled(scale, collect)

        def collect_out(prop, frames, values):
            pairs = [(f, v) for f, v in zip(frames, values) if f != 0]
            collect(prop, [f for f, _ in pairs], [v for _, v in pairs])

        whip_out_scaled(n, scale, collect_out)
    for prop in ("position", "scale", "blur"):
        print(json.dumps({"property": prop, "keyframes": tracks[prop]}))


def ease_in_out(t):
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def wall():
    a = [1 - (1 - k / WALL) ** 3 for k in range(WALL + 1)]
    emit("position", range(WALL + 1), [(x / 3, x / 3) for x in a], "centre")
    emit("scale", range(WALL + 1), [(1 - 2 * x / 3, 1 - 2 * x / 3) for x in a], "centre")
    for i in range(1, 9):
        print(json.dumps({"clip": "tile%d" % i, "property": "opacity",
                          "keyframes": [[0, 0.0, "hold"], [WALL + i, 1.0, "hold"]]}))


def main(argv):
    usage = "Usage: keyframes.py whip-out <clip frames> [<start scale>] | whip-in [<end scale>] | whip-through <clip frames> [<scale>] | wipe <start frame> | wall"
    if not argv:
        print(usage)
        return 2
    kind, args = argv[0], argv[1:]
    try:
        if kind == "whip-out" and len(args) in (1, 2) and int(args[0]) >= 6:
            n = int(args[0])
            start = float(args[1]) if len(args) == 2 else 1.0
            if not 1 <= start <= 2:
                raise ValueError("start scale")
            if start == 1:
                whip(range(n - 6, n),
                     [(k / STEPS) ** 3 for k in range(STEPS + 1)], True)
            else:
                whip_out_scaled(n, start)
        elif kind == "whip-in" and len(args) <= 1:
            end = float(args[0]) if args else 1.0
            if not 1 <= end <= 2:
                raise ValueError("end scale")
            if end == 1:
                whip(range(0, 6),
                     [(1 - k / STEPS) ** 3 for k in range(STEPS + 1)], False)
            else:
                whip_in_scaled(end)
        elif kind == "whip-through" and len(args) in (1, 2) and int(args[0]) >= 12:
            scale = float(args[1]) if len(args) == 2 else 1.0
            if not 1 <= scale <= 2:
                raise ValueError("scale")
            whip_through(int(args[0]), scale)
        elif kind == "wipe" and len(args) == 1 and int(args[0]) >= 0:
            s = int(args[0])
            e = [ease_in_out(k / WIPE) for k in range(WIPE + 1)]
            frames = range(s, s + WIPE + 1)
            emit("crop", frames, [(0.0, x, 0.0, 0.0) for x in e], "top")
            emit("position", range(WIPE + 1),
                 [(1 - x - LINE, 0.0) for x in e], "line")
        elif kind == "wall" and not args:
            wall()
        else:
            print(usage)
            return 2
    except ValueError:
        print(usage)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
