#!/usr/bin/env python3
"""Cuts the person out of a clip span or one frame using a video matte.
Apple Vision supplies the first-frame mask.

  cutout.py <clip> <out.mov|out.webm> [--start S] [--seconds N] [--zoom Z]
  cutout.py <clip> <out.png> --at S [--zoom Z]  also writes <out stem>-still.png
                                        prints top <fraction> (3 decimals)
  cutout.py --check                      builds the tool once per Mac

.mov (ProRes 4444) goes into Palmier Pro, .webm (VP9 with alpha)
into HyperFrames, .png is one frame. The clip must be standard colour:
for HDR, cut its -sdr.mp4 copy. Exit 2: usage or HDR clip. Exit 3: no
person. Exit 4: matte tool missing. Run it with the kit's Python (.tools/run python).
"""
import math, os, subprocess, sys, tempfile
import json

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "..", ".tools")
HDR = ("arib-std-b67", "smpte2084")
MATTE_MAX_SIZE = 720
# ffmpeg turns the picture upright first. Keep enough pixels to fill a
# portrait frame, without enlarging the source, and use even dimensions.
def upright(zoom):
    z = max(1.0, zoom)
    factor = "min(1,max(%s/iw,%s/ih))" % (1080 * z, 1920 * z)
    return ("scale=w='min(trunc(iw/2)*2,ceil(iw*%s/2)*2)'" % factor
            + ":h='min(trunc(ih/2)*2,ceil(ih*%s/2)*2)'" % factor
            + ":flags=lanczos")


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


def matte_worker(video, mask_path):
    """Decode and matte one frame at a time; stdout contains alpha only."""
    import contextlib
    import numpy as np
    from PIL import Image
    from matte import matte
    with Image.open(mask_path) as im:
        mask = np.asarray(im.getchannel("A"))
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height:stream_side_data=rotation", "-of", "json", video]))
    stream = probe["streams"][0]
    w, h = (stream[k] for k in ("width", "height"))
    rotation = next((item["rotation"] for item in stream.get("side_data_list", []) if "rotation" in item), 0)
    if abs(abs(float(rotation)) % 180 - 90) < 0.01:
        w, h = h, w
    decoder = subprocess.Popen(["ffmpeg", "-v", "error", "-i", video, "-map", "0:v:0",
        "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    def frames():
        size = w * h * 3
        while True:
            data = bytearray()
            while len(data) < size:
                chunk = decoder.stdout.read(size - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            if not data:
                break
            if len(data) != size:
                raise RuntimeError("incomplete video frame")
            yield np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)
    try:
        output = sys.stdout.buffer
        with contextlib.redirect_stdout(sys.stderr):
            for alpha in matte(frames(), mask, MATTE_MAX_SIZE):
                output.write(alpha.tobytes())
        output.flush()
        if decoder.wait():
            raise RuntimeError("video decoding failed")
    finally:
        decoder.stdout.close()
        if decoder.poll() is None:
            decoder.terminate()
            decoder.wait()


def measurements(still, cut):
    import cv2
    import numpy as np
    image = cv2.imread(still, cv2.IMREAD_COLOR)
    rgba = cv2.imread(cut, cv2.IMREAD_UNCHANGED)
    if image is None or rgba is None or rgba.ndim != 3 or rgba.shape[2] != 4:
        raise RuntimeError("could not read footage measurements")
    if rgba.dtype not in (np.uint8, np.uint16):
        raise RuntimeError("unsupported cutout alpha depth")
    gray = cv2.cvtColor(cv2.resize(image, (1080, 1920)), cv2.COLOR_BGR2GRAY)
    alpha = rgba[:, :, 3].astype(np.float32) / np.iinfo(rgba.dtype).max
    alpha = cv2.resize(alpha, (1080, 1920))
    person = (alpha > 0.5).astype(np.uint8)
    kernel = np.ones((7, 7), np.uint8)
    edge = cv2.morphologyEx(person, cv2.MORPH_GRADIENT, kernel) != 0
    inside = cv2.erode(person, np.ones((31, 31), np.uint8)) != 0
    if not edge.any() or not inside.any():
        raise RuntimeError("person mask is too small to measure")
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F)[edge].var())
    light = float(gray[inside].mean())
    rows = np.count_nonzero(alpha > 0.5, axis=1)
    tops = np.flatnonzero(rows * 200 >= alpha.shape[1])
    if not len(tops):
        raise RuntimeError("person mask has no opaque row")
    print("top %.3f\nsharp %.1f\nlight %.1f" %
          (tops[0] / alpha.shape[0], sharp, light))


def frame_time(clip, at):
    # Match ffmpeg's input seek: the first frame at or after the requested time.
    cmd = ["ffprobe", "-v", "error", "-select_streams", "V:0", "-show_frames",
           "-show_entries", "frame=best_effort_timestamp_time", "-of", "compact=p=0", clip]
    first = None
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as probe:
        try:
            for line in probe.stdout:
                fields = dict(part.split("=", 1) for part in line.strip().split("|") if "=" in part)
                try:
                    value = float(fields["best_effort_timestamp_time"])
                except (ValueError, KeyError):
                    continue
                if not math.isfinite(value):
                    continue
                if first is None:
                    first = value
                relative = value - first
                if relative + 0.0000001 >= at:
                    return relative
        finally:
            probe.stdout.close()
            if probe.poll() is None:
                probe.terminate()
            probe.wait()
    return None


def render_matte(video, mask, out, cutout, tmp):
    python = os.path.join(TOOLS, "matte", "bin", "python")
    with open(os.path.join(tmp, "matte.log"), "wb") as errors:
        worker = subprocess.Popen([python, __file__, "--matte-worker", video, mask],
                                  stdout=subprocess.PIPE, stderr=errors)
        try:
            writer = subprocess.run([cutout, "--alpha-pipe", "--prores", video, out],
                                    stdin=worker.stdout, capture_output=True)
            worker.stdout.close()
            result = worker.wait()
        finally:
            if worker.poll() is None:
                worker.terminate()
                worker.wait()
        errors.flush()
    if writer.returncode or result:
        sys.stderr.write(writer.stderr.decode(errors="replace"))
        with open(os.path.join(tmp, "matte.log"), errors="replace") as f:
            sys.stderr.write(f.read()[-2000:])
        return 1
    return 0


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
        if len(rest) < 2 or rest[0] not in ("--start", "--seconds", "--at", "--zoom"):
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
    if opts.get("--zoom") == 0:
        usage("zoom must be over 0")
    scale = upright(opts.get("--zoom", 1))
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
        is_still = ext == ".png"
        at = opts.get("--at", 0)
        if is_still:
            selected = frame_time(clip, at)
            if selected is None:
                print("The clip is %s seconds long" % ("%.3f" % length).rstrip("0").rstrip("."))
                return 2
            at = selected
        start = max(0.0, at - 0.5) if is_still else opts.get("--start", 0)
        first = os.path.join(tmp, "first.png")
        mask = os.path.join(tmp, "mask.png")
        run(["ffmpeg", "-v", "error", "-y", "-ss", "%.6f" % max(0.0, start - 0.005),
             "-i", clip, "-frames:v", "1", "-vf", scale, first], "Could not read the first frame")
        if not os.path.isfile(first) or not os.path.getsize(first):
            print("The clip is %s seconds long" % ("%.3f" % length).rstrip("0").rstrip("."))
            return 2
        p = subprocess.run([cutout, first, mask], capture_output=True, text=True)
        if p.returncode:
            print(p.stdout, end="")
            print(p.stderr, end="", file=sys.stderr)
            return p.returncode
        python = os.path.join(TOOLS, "matte", "bin", "python")
        weights = os.environ.get("REELS_MATTE_WEIGHTS", os.path.join(TOOLS, "models", "matanyone2.pth"))
        if not os.path.isfile(python) or not os.access(python, os.X_OK) or not os.path.isfile(weights):
            print("The matte tool is missing. Run setup.sh.")
            return 4
        span = os.path.join(tmp, "span.mov")
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "%.6f" % max(0.0, start - 0.005)]
        if is_still:
            cmd += ["-t", str(at - max(0.0, start - 0.005) + 0.1)]
        elif "--seconds" in opts:
            cmd += ["-t", str(opts["--seconds"])]
        cmd += ["-i", clip, "-an"]
        filters = scale + ":out_color_matrix=bt709:out_range=tv"
        if is_still:
            # Keep the selected frame and every earlier frame in the warm-up.
            filters += ",select='lte(t,%.9f)'" % (at - max(0.0, start - 0.005) + 0.00001)
        cmd += ["-vf", filters, "-fps_mode", "passthrough", "-c:v", "prores_ks", "-profile:v", "4",
                "-pix_fmt", "yuv444p10le", "-color_range", "tv", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", span]
        run(cmd, "Could not cut the clip")
        mov = os.path.join(tmp, "cut.mov")
        if render_matte(span, mask, mov, cutout, tmp):
            return 1
        if is_still:
            temp_still = os.path.join(tmp, "still.png")
            temp_out = os.path.join(tmp, "cutout.png")
            # image2 update keeps only the last frame, without a frame folder.
            for source, target in ((span, temp_still), (mov, temp_out)):
                run(["ffmpeg", "-v", "error", "-y", "-i", source, "-fps_mode", "passthrough",
                     "-update", "1", target], "Could not save the still")
            report = subprocess.run([python, __file__, "--measure", temp_still, temp_out],
                                    capture_output=True, text=True)
            if report.returncode:
                print(report.stderr, end="", file=sys.stderr)
                return 1
            os.replace(temp_out, out)
            os.replace(temp_still, os.path.splitext(out)[0] + "-still.png")
            print("made " + out)
            print(report.stdout, end="")
        elif ext == ".mov":
            os.replace(mov, out)
            print("made " + out)
        else:
            part = out + ".partial.webm"
            try:
                run(["ffmpeg", "-v", "error", "-y", "-i", mov,
                     "-vf", "scale=in_color_matrix=bt709:out_color_matrix=bt709:"
                            "in_range=tv:out_range=pc,format=yuva420p",
                     "-color_range", "pc", "-colorspace", "bt709", "-color_primaries", "bt709",
                     "-color_trc", "bt709", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
                     "-lossless", "1", "-b:v", "0", "-deadline", "good", "-row-mt", "1",
                     "-fps_mode", "passthrough", "-an", part], "Could not make the WebM")
                os.replace(part, out)
            finally:
                if os.path.exists(part):
                    os.remove(part)
            print("made " + out)
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--matte-worker"]:
        matte_worker(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["--measure"]:
        measurements(*sys.argv[2:])
    else:
        sys.exit(main(sys.argv[1:]))
