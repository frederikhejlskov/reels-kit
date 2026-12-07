#!/usr/bin/env python3
"""Cuts the person out of a clip span or one frame, with Apple's built-in
person segmentation (Vision). Nothing is downloaded or sent anywhere.

  cutout.py <clip> <out.mov|out.webm> [--start S] [--seconds N]
  cutout.py <clip> <out.png> --at S      also writes <out stem>-still.png
                                        prints top <fraction> (3 decimals)
  cutout.py --check                      builds the tool once per Mac

.mov (HEVC with alpha) goes into Palmier Pro, .webm (VP9 with alpha)
into HyperFrames, .png is one frame. The clip must be standard colour:
for HDR, cut its -sdr.mp4 copy. Exit 2: usage or HDR clip. Exit 3: no
person. Run it with the kit's Python (.tools/run python).
"""
import math, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "..", ".tools")
HDR = ("arib-std-b67", "smpte2084")
UPRIGHT = "scale='min(1080,iw)':-2"  # ffmpeg turns the picture upright by itself


def run(cmd, what):
    try:
        p = subprocess.run(cmd, capture_output=True)
    except OSError as e:
        sys.exit("%s: %s" % (what, e))
    if p.returncode:
        sys.exit("%s: %s" % (what, p.stderr.decode(errors="replace").strip()[-600:] or p.returncode))
    return p.stdout.decode(errors="replace").strip()


def tool():
    """The Vision cutout is a small Swift program, built once per Mac."""
    src, out = os.path.join(HERE, "cutout.swift"), os.path.join(TOOLS, "cutout")
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(src):
        os.makedirs(TOOLS, exist_ok=True)
        part = "%s.%d.partial" % (out, os.getpid())
        run(["swiftc", "-O", src, "-o", part],
            "Could not build the cutout tool (it needs Apple's command line tools; run setup.sh)")
        os.replace(part, out)
    return out


def usage(msg=""):
    print((msg + "\n" if msg else "") + __doc__.split("\n\n")[1])
    sys.exit(2)


def main(argv):
    if argv == ["--check"]:
        tool()
        print("OK")
        return 0
    if len(argv) < 2:
        usage()
    clip, out, rest = argv[0], argv[1], argv[2:]
    opts = {}
    while rest:
        if len(rest) < 2 or rest[0] not in ("--start", "--seconds", "--at"):
            usage()
        try:
            opts[rest[0]] = float(rest[1])
        except ValueError:
            usage()
        if not math.isfinite(opts[rest[0]]) or opts[rest[0]] < 0:
            usage()
        rest = rest[2:]
    if opts.get("--seconds") == 0:
        usage("seconds must be over 0")
    ext = os.path.splitext(out)[1].lower()
    if ext not in (".mov", ".webm", ".png") or (ext == ".png") != ("--at" in opts) \
            or (ext == ".png" and ("--start" in opts or "--seconds" in opts)):
        usage()
    if not os.path.isfile(clip):
        usage("No such clip: " + clip)
    outdir = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(outdir):
        usage("No such output folder: " + outdir)
    transfer = run(["ffprobe", "-v", "error", "-select_streams", "V:0", "-show_entries",
                    "stream=color_transfer", "-of", "default=nw=1:nk=1", clip], "Could not read the clip")
    if transfer.splitlines()[:1] and transfer.splitlines()[0] in HDR:
        print("HDR clip: make its standard-colour copy first (Video tools in CLAUDE.md) and cut that.")
        return 2
    def positive(value):
        try:
            number = float(value)
            return number if math.isfinite(number) and number > 0 else None
        except (ValueError, TypeError):
            return None

    duration = run(["ffprobe", "-v", "error", "-select_streams", "V:0", "-show_entries", "stream=duration",
                    "-of", "default=nw=1:nk=1", clip], "Could not read the clip length")
    length = positive(duration)
    if length is None:
        # Some containers omit video duration. Read packet timestamps without
        # holding a clip's full packet list in memory.
        cmd = ["ffprobe", "-v", "error", "-select_streams", "V:0", "-show_packets",
               "-show_entries", "packet=pts_time,duration_time", "-of", "compact=p=0", clip]
        try:
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as probe:
                end_time = None
                first_time = None
                for line in probe.stdout:
                    fields = dict(part.split("=", 1) for part in line.strip().split("|") if "=" in part)
                    try:
                        pts = float(fields.get("pts_time", "nan"))
                        duration = positive(fields.get("duration_time"))
                        if math.isfinite(pts) and duration is not None:
                            first_time = pts if first_time is None else min(first_time, pts)
                            end_time = pts + duration if end_time is None else max(end_time, pts + duration)
                    except ValueError:
                        continue
                if probe.wait() == 0 and end_time is not None:
                    length = positive(end_time - first_time)
        except OSError:
            length = None
    if length is None:
        duration = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", clip], "Could not read the clip length")
        length = positive(duration)
    if length is None:
        sys.exit("Could not read the clip length")
    if opts.get("--at", opts.get("--start", 0)) >= length:
        print("The clip is %s seconds long" % ("%.3f" % length).rstrip("0").rstrip("."))
        return 2
    cutout = tool()
    with tempfile.TemporaryDirectory(dir=outdir) as tmp:
        if ext == ".png":
            still = os.path.splitext(out)[0] + "-still.png"
            temp_still = os.path.join(tmp, "still.png")
            temp_out = os.path.join(tmp, "cutout.png")
            run(["ffmpeg", "-v", "error", "-y", "-ss", str(opts["--at"]), "-i", clip,
                 "-frames:v", "1", "-vf", UPRIGHT, temp_still], "Could not read that frame")
            if not os.path.isfile(temp_still) or os.path.getsize(temp_still) == 0:
                print("The clip is %s seconds long" % ("%.3f" % length).rstrip("0").rstrip("."))
                return 2
            p = subprocess.run([cutout, temp_still, temp_out], capture_output=True, text=True)
            print(p.stdout.replace(temp_out, out), end="")
            print(p.stderr, end="", file=sys.stderr)
            if not p.returncode:
                os.replace(temp_out, out)
                os.replace(temp_still, still)
            return p.returncode
        span = os.path.join(tmp, "span.mp4")
        cmd = ["ffmpeg", "-v", "error", "-y"]
        if "--start" in opts:  # 5 ms early: a frame exactly at the start is kept
            cmd += ["-ss", "%.4f" % max(0.0, opts["--start"] - 0.005)]
        if "--seconds" in opts:
            cmd += ["-t", str(opts["--seconds"])]
        cmd += ["-i", clip, "-an", "-vf", UPRIGHT, "-fps_mode", "passthrough",
                "-c:v", "h264_videotoolbox", "-b:v", "40M", span]
        run(cmd, "Could not cut the clip")
        if ext == ".mov":
            return subprocess.run([cutout, span, out]).returncode
        mov = os.path.join(tmp, "cut.mov")
        p = subprocess.run([cutout, "--prores", span, mov], capture_output=True)
        if p.returncode:
            sys.stdout.write(p.stdout.decode(errors="replace"))
            sys.stderr.write(p.stderr.decode(errors="replace"))
            return p.returncode
        part = out + ".partial.webm"
        try:
            run(["ffmpeg", "-v", "error", "-y", "-i", mov, "-c:v", "libvpx-vp9",
                 "-pix_fmt", "yuva420p", "-b:v", "4M", "-an", part], "Could not make the WebM")
            os.replace(part, out)
        finally:
            if os.path.exists(part):
                os.remove(part)
        print("made " + out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
