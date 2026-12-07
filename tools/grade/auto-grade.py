#!/usr/bin/env python3
"""Makes the colour grade for a clip, as a table an editor loads.

  auto-grade.py <out.cube> <frame> [<frame> ...] [dusk] [strength=<0 to 1>]
  auto-grade.py --check

Each frame is a picture of the clip with no grade (several frames of one
clip, or one of each clip in a scene). Daylight gets half Apple's auto
enhance and half a model trained on photos graded by experts; dusk and
night get Apple's alone, because the model brightens them into day. The
tool already makes the grade at half strength; dusk and night change
brightness only and keep the filmed colour. Add the word dusk for a sunset, dusk or night
clip that the first line calls daylight. strength under 1 gives a weaker
grade (0 changes nothing). No value is chosen by eye. --check proves the
tool works on this Mac. Run it with the kit's Python (.tools/run python).
"""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "..", ".tools")
DARK = 0.25  # frames darker than this on average: dusk or night (as grade-check.py)
SIZE = 33  # points per side of the table that is written
# Half strength was picked from side-by-sides on real frames, 2026-12-07:
# the full grade made skin colour look too saturated.
PICKED_STRENGTH = 0.5
LUMA = (0.2126, 0.7152, 0.0722)
# Core Image reads these tags as video and writes plain sRGB, which deepens
# the dark half on top of Apple's enhance (32 of 255 comes out 20). That is on
# purpose: it is the picture chosen by eye in the side-by-side this grade
# was picked from (AGENTS.md). Changing the tags or the output space changes
# every grade.
TAGS = ["-color_primaries", "bt709", "-color_trc", "bt709"]
TAG = "format=rgb24,setparams=color_primaries=bt709:color_trc=bt709"


def run(cmd, what):
    try:
        p = subprocess.run(cmd, capture_output=True)
    except OSError as e:
        sys.exit("%s: %s" % (what, e))
    if p.returncode:
        sys.exit("%s: %s" % (what, p.stderr.decode(errors="replace").strip()[-600:] or p.returncode))


def enhancer():
    """Apple's enhance is a small Swift program, built once per Mac."""
    src, out = os.path.join(HERE, "enhance.swift"), os.path.join(TOOLS, "grade-enhance")
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(src):
        os.makedirs(TOOLS, exist_ok=True)
        part = "%s.%d.partial" % (out, os.getpid())  # two first runs at once
        run(["swiftc", "-O", src, "-o", part],
            "Could not build the grading tool (it needs Apple's command line tools; run setup.sh)")
        os.replace(part, out)
    return out


def brightness_only(identity, blended):
    """Keep the input colour ratio while applying the blended brightness."""
    import torch
    coeff = torch.tensor(LUMA, dtype=identity.dtype, device=identity.device)[:, None, None, None]
    yi = (identity * coeff).sum(0)
    yo = (blended * coeff).sum(0)
    scale = yo / yi.clamp(min=1e-4)
    # Cap the scale before multiplying, so no channel is clipped on its own.
    scale = torch.minimum(scale, 1 / identity.amax(0).clamp(min=1e-4))
    return torch.where(yi[None] < 1e-4, blended, identity * scale[None])


def table(frames, dusk=False, strength=1.0):
    """Returns (the table as [blue][green][red] -> rgb, dark or not, brightness)."""
    import numpy as np, torch, torch.nn as nn, torch.nn.functional as F
    from PIL import Image

    def block(i, o, norm):
        return [nn.Conv2d(i, o, 3, stride=2, padding=1), nn.LeakyReLU(0.2)] + (
            [nn.InstanceNorm2d(o, affine=True)] if norm else [])

    class Classifier(nn.Module):  # as in Image-Adaptive-3DLUT, models_x.py
        def __init__(self):
            super().__init__()
            self.model = nn.Sequential(
                nn.Upsample(size=(256, 256), mode="bilinear"),
                nn.Conv2d(3, 16, 3, stride=2, padding=1), nn.LeakyReLU(0.2),
                nn.InstanceNorm2d(16, affine=True),
                *block(16, 32, True), *block(32, 64, True), *block(64, 128, True),
                *block(128, 128, False), nn.Dropout(p=0.5), nn.Conv2d(128, 3, 8, padding=0))

        def forward(self, x):
            return self.model(x)

    model = os.path.join(HERE, "model")
    net = Classifier()
    net.load_state_dict(torch.load(os.path.join(model, "classifier.pth"), map_location="cpu", weights_only=True))
    net.eval()
    saved = torch.load(os.path.join(model, "LUTs.pth"), map_location="cpu", weights_only=True)
    luts = [saved[k]["LUT"] for k in "012"]
    tool = enhancer()
    apple, weights, luma = [], [], []
    with tempfile.TemporaryDirectory() as t:
        # Core Image reads the frame and the table picture by their colour
        # tags: both carry the same ones, or the table comes out wrong.
        ident = os.path.join(t, "identity.png")
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "haldclutsrc=8",
             "-frames:v", "1", "-vf", TAG, *TAGS, ident], "Could not make the colour table")
        for n, frame in enumerate(frames):
            png, out = os.path.join(t, "f%d.png" % n), os.path.join(t, "t%d.png" % n)
            run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", frame, "-frames:v", "1",
                 "-vf", TAG, *TAGS, png], "Could not read %s" % frame)
            run([tool, png, ident, out], "Apple's enhance failed on %s" % frame)
            apple.append(np.asarray(Image.open(out).convert("RGB"), dtype=np.float32) / 255)
            px = np.asarray(Image.open(png).convert("RGB"), dtype=np.float32) / 255
            luma.append(float((px.reshape(-1, 3).mean(0) * LUMA).sum()))
            with torch.no_grad():
                weights.append(net(torch.from_numpy(px).permute(2, 0, 1)[None]).squeeze())
    dark = dusk or sum(luma) / len(luma) < DARK
    # Apple's table has 64 points a side: read it at SIZE points.
    a = torch.from_numpy(np.mean(apple, 0).reshape(64, 64, 64, 3)).permute(3, 0, 1, 2)[None]
    p = torch.linspace(-1, 1, SIZE)
    b, g, r = torch.meshgrid(p, p, p, indexing="ij")
    a = F.grid_sample(a, torch.stack((r, g, b), -1)[None], mode="bilinear", align_corners=True)[0]
    if not dark:
        w = torch.stack(weights).mean(0)
        a = 0.5 * a + 0.5 * sum(w[i] * luts[i] for i in range(3))
    identity = torch.stack(((r + 1) / 2, (g + 1) / 2, (b + 1) / 2))
    amount = strength * PICKED_STRENGTH
    a = amount * a.clamp(0, 1) + (1 - amount) * identity
    if dark:
        # Per-channel curves multiply skin colour; brightness only was picked.
        a = brightness_only(identity, a)
    return a.permute(1, 2, 3, 0).numpy(), dark, sum(luma) / len(luma)


def write(path, t):
    with open(path + ".partial", "w") as f:
        f.write("LUT_3D_SIZE %d\n" % SIZE)
        f.write("\n".join("%.6f %.6f %.6f" % tuple(c) for c in t.reshape(-1, 3)) + "\n")
    os.replace(path + ".partial", path)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--check"]:
        with tempfile.TemporaryDirectory() as t:
            run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x568",
                 "-frames:v", "1", os.path.join(t, "f.png")], "Could not make a test picture")
            write(os.path.join(t, "t.cube"), table([os.path.join(t, "f.png")])[0])
        print("OK")
        sys.exit(0)
    strength = 1.0
    if args and args[-1].startswith("strength="):
        try:
            strength = float(args.pop()[9:])
        except ValueError:
            sys.exit(__doc__.strip())
    dusk = args[-1:] == ["dusk"]
    if dusk:
        args = args[:-1]
    if len(args) < 2 or not args[0].endswith(".cube") or not 0 <= strength <= 1:
        sys.exit(__doc__.strip())
    if not os.path.isdir(os.path.dirname(os.path.abspath(args[0]))):
        sys.exit("The folder for %s does not exist" % args[0])
    t, dark, luma = table(args[1:], dusk, strength)
    write(args[0], t)
    print("%s clip (brightness %.2f)" % ("dusk or night" if dark else "daylight", luma))
    print("Saved %s" % args[0])
