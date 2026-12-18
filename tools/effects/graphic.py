#!/usr/bin/env python3
"""Renders one of the kit's effect graphics with HyperFrames.

  graphic.py --hf <plugin root> <kind> <out.mov|out.webm> key=value ...

Kinds: title, cover-back, cover-front, label, repo-card, prompt, window,
figure. A figure is a standalone page (an Anatomy build) whose
window.renderAt(seconds) draws every moment from the time alone.
.mov (ProRes 4444 with alpha) goes into Palmier Pro, .webm (VP9 with
alpha) into a HyperFrames reel. Every graphic is 1080x1920 at 30 fps,
see-through, with its animation in it. Keys per kind are in KINDS;
tools/effects/effects.md says when to use each. Exit 2: usage. 3: the
render failed. 4: repo not found. 5: no internet or GitHub's limit.
Run it with the kit's Python (.tools/run python).
"""
import ctypes, ctypes.util, json, logging, math, os, re, shutil, subprocess, sys, unicodedata, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NUM, TEXT, COLOR, FILE = "num", "text", "color", "file"
COMMON = {"duration": (NUM, None), "font": (TEXT, ""), "font_file": (FILE, "")}
KINDS = {
    "title": {"line1": (TEXT, None), "line2": (TEXT, ""), "color": (COLOR, "#F4F4F2"), "size": (NUM, 150), "weight": (NUM, 700), "y": (NUM, 0.20)},
    "cover-back": {"masthead": (TEXT, None), "color": (COLOR, "#F3EBDD"), "at": (NUM, 0), "y": (NUM, 0.13)},
    "cover-front": {"left": (TEXT, ""), "right": (TEXT, ""), "barcode": (TEXT, "000000"),
                    "frame_at": (NUM, 0), "left_at": (NUM, 0), "right_at": (NUM, 0), "barcode_at": (NUM, 0),
                    "y": (NUM, 0.13)},
    "label": {"name": (TEXT, None), "logo": (FILE, None)},
    "repo-card": {"repo": (TEXT, None)},
    "prompt": {"text": (TEXT, None), "accent": (COLOR, "#D97757"), "cps": (NUM, 22), "max_chars": (NUM, 140)},
    "window": {"video": (FILE, None), "freeze": (NUM, None), "talk": (NUM, None),
               "after": (NUM, None), "tc_start": (NUM, 0), "sound": (TEXT, "on")},
    "figure": {"page": (FILE, None)},
}
FONT = re.compile(r"[\w .-]{1,60}", re.UNICODE)
EXTENSIONS = {"font_file": {".ttf", ".ttc", ".otf", ".woff", ".woff2"},
              "logo": {".png", ".jpg", ".jpeg", ".webp", ".svg"},
              "video": {".mp4", ".mov", ".m4v"},
              "page": {".html"}}
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
NUMBER_RANGES = {key: (0, 600) for spec in (COMMON, *KINDS.values())
                 for key, (kind, _) in spec.items() if kind == NUM}
NUMBER_RANGES["weight"] = (100, 900)
NUMBER_RANGES["tc_start"] = (0, 86400)
NUMBER_RANGES["max_chars"] = (0, 1000000)


# HyperFrames 0.10.23's documented bundled families. Other names must be
# installed, since its network font lookup may fail open to a fallback.
HF_FONTS = {x.casefold() for x in ("Inter", "Montserrat", "Outfit", "Nunito",
    "Oswald", "League Gothic", "Archivo Black", "Space Mono", "IBM Plex Mono",
    "JetBrains Mono", "EB Garamond", "Playfair Display", "Source Code Pro",
    "Noto Sans JP", "Roboto", "Open Sans", "Lato", "Poppins")}

def installed_fonts():
    """Ask Core Text for installed family names, without matching fallbacks."""
    ct = ctypes.CDLL(ctypes.util.find_library("CoreText"))
    cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
    ct.CTFontManagerCopyAvailableFontFamilyNames.restype = ctypes.c_void_p
    cf.CFArrayGetCount.argtypes = [ctypes.c_void_p]
    cf.CFArrayGetCount.restype = ctypes.c_long
    cf.CFArrayGetValueAtIndex.argtypes = [ctypes.c_void_p, ctypes.c_long]
    cf.CFArrayGetValueAtIndex.restype = ctypes.c_void_p
    cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    cf.CFStringGetCString.restype = ctypes.c_bool
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    names = ct.CTFontManagerCopyAvailableFontFamilyNames()
    if not names:
        raise RuntimeError("Could not read installed fonts")
    try:
        result = set()
        for i in range(cf.CFArrayGetCount(names)):
            buf = ctypes.create_string_buffer(1024)
            if cf.CFStringGetCString(cf.CFArrayGetValueAtIndex(names, i), buf, len(buf), 0x08000100):
                result.add(unicodedata.normalize("NFC", buf.value.decode("utf-8")).casefold())
        return result
    finally:
        cf.CFRelease(names)


def system_font_faces(family):
    """Resolve the regular and bold face to their file and PostScript name."""
    ct = ctypes.CDLL(ctypes.util.find_library("CoreText"))
    cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
    ptr = ctypes.c_void_p
    cf.CFStringCreateWithCString.argtypes = [ptr, ctypes.c_char_p, ctypes.c_uint32]
    cf.CFStringCreateWithCString.restype = ptr
    cf.CFStringGetCString.argtypes = [ptr, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    cf.CFStringGetCString.restype = ctypes.c_bool
    cf.CFURLGetFileSystemRepresentation.argtypes = [ptr, ctypes.c_bool, ctypes.c_char_p, ctypes.c_long]
    cf.CFURLGetFileSystemRepresentation.restype = ctypes.c_bool
    cf.CFRelease.argtypes = [ptr]
    ct.CTFontCreateWithName.argtypes = [ptr, ctypes.c_double, ptr]
    ct.CTFontCreateWithName.restype = ptr
    ct.CTFontCreateCopyWithSymbolicTraits.argtypes = [ptr, ctypes.c_double, ptr, ctypes.c_uint32, ctypes.c_uint32]
    ct.CTFontCreateCopyWithSymbolicTraits.restype = ptr
    ct.CTFontCopyAttribute.argtypes = [ptr, ptr]
    ct.CTFontCopyAttribute.restype = ptr
    ct.CTFontCopyPostScriptName.argtypes = [ptr]
    ct.CTFontCopyPostScriptName.restype = ptr
    key = ptr.in_dll(ct, "kCTFontURLAttribute")
    name = cf.CFStringCreateWithCString(None, family.encode(), 0x08000100)
    base = ct.CTFontCreateWithName(name, 12, None)
    cf.CFRelease(name)
    if not base:
        raise RuntimeError("Could not find font: " + family)
    bold = ct.CTFontCreateCopyWithSymbolicTraits(base, 0, None, 2, 2)
    result = []
    try:
        for weight, font in ((400, base), (700, bold)):
            if not font:
                continue
            url = ct.CTFontCopyAttribute(font, key)
            ps = ct.CTFontCopyPostScriptName(font)
            try:
                pathbuf, psbuf = ctypes.create_string_buffer(4096), ctypes.create_string_buffer(1024)
                if not url or not ps or not cf.CFURLGetFileSystemRepresentation(url, True, pathbuf, len(pathbuf)) or not cf.CFStringGetCString(ps, psbuf, len(psbuf), 0x08000100):
                    raise RuntimeError("Could not read font: " + family)
                result.append((weight, os.fsdecode(pathbuf.value), psbuf.value.decode("utf-8")))
            finally:
                if url: cf.CFRelease(url)
                if ps: cf.CFRelease(ps)
    finally:
        if bold: cf.CFRelease(bold)
        cf.CFRelease(base)
    return result

def copy_font_face(path, postscript, dest):
    """Use fontTools to extract the named face from a collection."""
    if os.path.splitext(path)[1].lower() != ".ttc":
        shutil.copyfile(path, dest)
        return
    try:
        from fontTools.ttLib import TTCollection
        logger = logging.getLogger("fontTools")
        old_level = logger.level
        logger.setLevel(logging.ERROR)
        try:
            collection = TTCollection(path, lazy=True)
            try:
                matches = [font for font in collection.fonts
                           if font["name"].getDebugName(6) == postscript]
                if len(matches) != 1:
                    raise RuntimeError("Could not find font face: " + postscript)
                matches[0].save(dest)
            finally:
                collection.close()
        finally:
            logger.setLevel(old_level)
    except ImportError:
        raise RuntimeError("Could not read font collection: fontTools is missing")
    except Exception as e:
        raise RuntimeError("Could not read font collection: " + postscript) from e


def font_aliases(hf):
    """Read the alias map shipped with this HyperFrames release."""
    path = os.path.join(hf, "packages", "parsers", "src", "fontAliases.ts")
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
        body = source.split("export const FONT_ALIAS_MAP = {", 1)[1].split("} satisfies", 1)[0]
        pairs = re.findall(r'^\s*(?:"([^"\n]+)"|([a-z][a-z0-9_-]*)):\s*"([a-z0-9-]+)"\s*,', body, re.MULTILINE)
        if not pairs:
            raise ValueError("empty font alias map")
        return {(quoted or bare).casefold() for quoted, bare, target in pairs
                if (quoted or bare).replace(" ", "-").casefold() != target.casefold()}
    except (OSError, IndexError, ValueError):
        raise RuntimeError("Could not read HyperFrames font aliases")


def font_lookup_status(font):
    """Google returns 400/404 for an unknown family; outages are other failures."""
    url = "https://fonts.googleapis.com/css2?family=" + urllib.parse.quote_plus(font)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20):
            return "unavailable"
    except urllib.error.HTTPError as e:
        return "missing" if e.code in (400, 404) else "unavailable"
    except (urllib.error.URLError, OSError, TimeoutError):
        return "unavailable"


def usage(msg):
    print(msg)
    print(__doc__.split("\n\n")[1])
    sys.exit(2)


def fmt(x):
    return ("%.4f" % x).rstrip("0").rstrip(".")


def short(n):
    """GitHub's style: 999, 1k, 96.3k, 1.3m (half rounds up)."""
    for size, unit in ((1_000_000, "m"), (1000, "k")):
        if n >= size:
            tenths = (n * 10 + size // 2) // size
            if unit == "k" and tenths >= 10000:
                return "1m"  # 999,950 and up: never 1000k
            whole, tenth = divmod(tenths, 10)
            return (str(whole) if tenth == 0 else "%d.%d" % (whole, tenth)) + unit
    return str(n)


def parse(kind, pairs):
    spec = dict(KINDS[kind])
    spec.update(COMMON)
    if kind == "window":
        del spec["duration"]
    vals = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or key not in spec or key in vals:
            usage("Unknown or repeated key: " + key)
        kind_of = spec[key][0]
        if kind_of == NUM:
            try:
                value = float(value)
            except ValueError:
                usage("Not a number: " + pair)
            low, high = NUMBER_RANGES[key]
            if not math.isfinite(value) or not low <= value <= high:
                usage("Out of range: " + pair)
        elif kind_of == COLOR and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            usage("Colour must be #RRGGBB: " + pair)
        elif kind_of == FILE and not os.path.isfile(value):
            usage("No such file: " + value)
        elif key in EXTENSIONS and os.path.splitext(value)[1].lower() not in EXTENSIONS[key]:
            usage("Unsupported %s file extension: %s" % (key, value))
        elif key == "font":
            value = " ".join(unicodedata.normalize("NFC", value).split())
            if value and not FONT.fullmatch(value):
                usage("Font name: letters, digits, spaces, dots and dashes only")
        vals[key] = value
    for key, (_, default) in spec.items():
        if key not in vals:
            if default is None:
                usage("Missing: " + key)
            vals[key] = default
    if "y" in vals and not 0.05 <= vals["y"] <= 0.8:
        usage("y must be between 0.05 and 0.8")
    if "duration" in vals and vals["duration"] <= 0:
        usage("duration must be over 0")
    return vals


def font_diagnostic(output, font):
    """Read HyperFrames' family-specific font warning, if present."""
    wanted = unicodedata.normalize("NFC", font).casefold()
    pattern = r'google_font_link_fallback\s+family="([^"\n]*)"\s+link_outcomes=([^\s]+)\s+fallback_faces=(\d+)'
    for match in re.finditer(pattern, output):
        family = unicodedata.normalize("NFC", match.group(1)).casefold()
        if family != wanted or int(match.group(3)) != 0:
            continue
        outcomes = match.group(2).split(",")
        statuses = [int(item[5:]) for item in outcomes if re.fullmatch(r"http_\d{3}", item)]
        if len(statuses) == len(outcomes) and statuses and all(400 <= n < 500 and n not in (408, 429) for n in statuses):
            return "missing"
        return "unavailable"
    marker = "No deterministic font mapping for:"
    for part in output.split(marker)[1:]:
        warning = re.split(r"\\x0a|\r?\n", part, maxsplit=1)[0]
        names = [unicodedata.normalize("NFC", name.strip()).casefold() for name in warning.split(",")]
        if wanted in names:
            return "unresolved"
    return None


def run(cmd, what, font=""):
    try:
        p = subprocess.run(cmd, capture_output=True)
    except FileNotFoundError:
        raise MissingTool(cmd[0])
    output = (p.stdout + b"\n" + p.stderr).decode(errors="replace")
    if "The prompt is too long to fit in four lines" in output:
        raise PromptTooLong()
    if p.returncode:
        print("%s: %s" % (what, p.stderr.decode(errors="replace").strip()[-800:]))
        return None
    if font:
        diagnostic = font_diagnostic(output, font)
        if diagnostic == "missing":
            raise FontNotFound(font)
        if diagnostic == "unavailable":
            raise FontUnavailable()
        if diagnostic == "unresolved":
            summaries = re.findall(r"font_resolution[^\n]*", output)
            fields = dict(re.findall(r"([a-z_]+)=(\d+)", summaries[-1])) if summaries else {}
            failed_files = int(fields.get("files_failed", 0)) + int(fields.get("files_errored", 0))
            if not failed_files and font_lookup_status(font) == "missing":
                raise FontNotFound(font)
            raise FontUnavailable()
    return p.stdout.decode(errors="replace").strip()


class MissingTool(Exception):
    pass


class PromptTooLong(Exception):
    pass


class FontNotFound(Exception):
    pass


class FontUnavailable(Exception):
    pass


def video_info(path):
    result = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                  "-show_entries", "stream=width,height,duration:stream_side_data=rotation:format=duration",
                  "-of", "json", path], "Could not read the clip")
    try:
        data = json.loads(result)
        stream = data["streams"][0]
        width, height = int(stream["width"]), int(stream["height"])
        duration_value = stream.get("duration")
        if not duration_value or duration_value == "N/A":
            duration_value = data["format"]["duration"]
        duration = float(duration_value)
        if width <= 0 or height <= 0 or not math.isfinite(duration) or duration <= 0:
            raise ValueError("invalid video dimensions or duration")
        rotation = next((side["rotation"] for side in stream.get("side_data_list", [])
                         if "rotation" in side), 0)
        if float(rotation) % 180 == 90:
            width, height = height, width
        return width, height, duration
    except (TypeError, ValueError, KeyError, IndexError):
        print("Could not read the clip's dimensions and length: " + path)
        sys.exit(3)


def repo_vars(repo):
    if not REPO.fullmatch(repo):
        usage("repo must be owner/name")
    base = os.environ.get("REELS_GITHUB_API", "https://api.github.com").rstrip("/")
    req = urllib.request.Request(base + "/repos/" + repo, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "reels-kit"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print("REPO NOT FOUND " + repo)
            sys.exit(4)
        if e.code in (403, 429):
            print("GitHub limit reached: try again in an hour")
            sys.exit(5)
        print("NO INTERNET")
        sys.exit(5)
    except (urllib.error.URLError, OSError, ValueError):
        print("NO INTERNET")
        sys.exit(5)
    try:
        return {"full_name": data["full_name"], "description": data.get("description") or "",
                "stars": short(int(data["stargazers_count"])), "forks": short(int(data["forks_count"])),
                "visibility": (data.get("visibility") or "public").capitalize()}
    except (KeyError, TypeError, ValueError, AttributeError):
        print("GitHub sent an answer the card cannot read")
        sys.exit(5)


def main(argv):
    if len(argv) < 4 or argv[0] != "--hf":
        usage("")
    hf, kind, out, pairs = argv[1], argv[2], argv[3], argv[4:]
    if kind not in KINDS:
        usage("Unknown kind: " + kind)
    ext = os.path.splitext(out)[1].lower()
    if ext not in (".mov", ".webm"):
        usage("Out must end in .mov (Palmier Pro) or .webm (HyperFrames)")
    cli = os.path.join(hf, "skills", "hyperframes", "scripts", "plugin-cli.mjs")
    if not os.path.isfile(cli):
        usage("No HyperFrames at " + hf)
    v = parse(kind, pairs)
    system_faces = []
    if v["font"] and not v["font_file"]:
        try:
            available = installed_fonts()
            if v["font"].casefold() in available:
                system_faces = system_font_faces(v["font"])
            elif v["font"].casefold() in font_aliases(hf):
                usage("Font not installed: " + v["font"] + ". Install it on the Mac or give its file.")
        except (OSError, TypeError, RuntimeError) as e:
            usage("Could not read font: " + v["font"])
    spec = dict(KINDS[kind], **COMMON)
    strings = {k: x for k, x in v.items() if spec[k][0] in (TEXT, COLOR)}
    nums = {k: x for k, x in v.items() if spec[k][0] == NUM}
    if kind in ("title", "cover-back"):
        nums["Y1"] = v["y"] * 1920
        if kind == "title":
            nums["Y2"] = nums["Y1"] + v["size"] * 0.896
    if kind == "cover-front":
        # Reserve three lines at 46px with line-height 1.05, plus a 40px gap.
        masthead_centre = v["y"] * 1920
        nums["LINE_TOP"] = (120 if masthead_centre - 180 >= 120 + 3 * 46 * 1.05 + 40
                            else masthead_centre + 180)
    if kind == "prompt":
        if v["max_chars"] < 1 or not float(v["max_chars"]).is_integer():
            usage("max_chars must be a whole number over 0")
        if len(v["text"]) > v["max_chars"]:
            usage("The prompt is over the %s character limit" % fmt(v["max_chars"]))
        if v["text"].count("\n") > 3:
            usage("The prompt bar holds at most four lines")
        if v["cps"] <= 0:
            usage("cps must be over 0")
        ends = 0.2 + len(v["text"]) / v["cps"]
        if ends > v["duration"] - 0.6:
            usage("The prompt needs duration=%s or more to finish typing" % fmt(ends + 0.6))
    if kind == "figure":
        try:
            page = open(v["page"], encoding="utf-8").read()
        except UnicodeDecodeError:
            usage("The page must be UTF-8 text")
        head = re.search(r"<head(\s[^>]*)?>", page)
        body = head and re.compile(r"<body(\s[^>]*)?>").search(page, head.end())
        if not (body and "</body>" in page and re.search(r"window\.renderAt\s*=", page)):
            usage("The page needs <head>, <body> and window.renderAt = a function that draws each moment")
        local = (re.search(r"""(?:\b(?:src|href)\s*=\s*["']|url\(\s*["']?)(?!data:|https?:|//)([\w./%-][\w ./%-]*\.[A-Za-z0-9]{2,5})(?=["')?#])""", page)
                 or re.search(r"""(?:\b(?:src|href)\s*=\s*["']|url\(\s*["']?|@import\s+["'])(file:[^"')\s]*)""", page))
        if local:
            usage("The page loads %s from beside it; put everything it uses inside the page" % local.group(1))
    if kind == "window" and v["sound"] not in ("on", "off"):
        usage("sound must be on or off")
    if kind == "window" and (v["freeze"] <= 0 or v["after"] <= 0):
        usage("freeze and after must be over 0")
    if kind == "window" and v["talk"] < 0.8:
        usage("talk must be at least 0.8 seconds (the window shrinks, then grows back)")
    if kind == "window":
        w, h, clip_length = video_info(v["video"])
        if v["freeze"] + v["after"] > clip_length:
            usage("The clip is %s seconds long; freeze plus after exceeds it" % fmt(clip_length))
        audio = run(["ffprobe", "-v", "error", "-select_streams", "a:0",
                     "-show_entries", "stream=index", "-of", "csv=p=0", v["video"]],
                    "Could not read the clip's sound")
        if audio is None:
            sys.exit(3)
    if kind == "repo-card":  # before any folder is made: its exits leave nothing behind
        strings.update(repo_vars(v["repo"]))
    out = os.path.abspath(out)
    work = os.path.splitext(out)[0] + ".graphic"
    if os.path.exists(work):
        usage("Work folder already exists: " + work +
              "\nIt may hold the last failed render; delete it once read to retry.")
    os.makedirs(os.path.join(work, "assets"))
    if kind == "figure":
        # HyperFrames seeks one paused timeline per frame; it calls renderAt.
        d, end = fmt(v["duration"]), page.rindex("</body>")
        html = (page[:head.end()] + '<meta name="viewport" content="width=1080, height=1920"><!--REELS_FIGURE_HEAD-->'
                + page[head.end():body.end()]
                + '<style>html,body{background:transparent!important}</style>'
                + '<div id="reels-figure" data-composition-id="main" data-start="0" data-duration="%s"'
                  ' data-width="1080" data-height="1920" style="position:relative;width:1080px;'
                  'height:1920px;overflow:hidden">' % d
                + page[body.end():end] + '</div>'
                + '<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>'
                + '<script>(function(){const tl=gsap.timeline({paused:true,'
                  'onUpdate:()=>window.renderAt(tl.time())});tl.to({},{duration:%s});'
                  'window.__timelines=window.__timelines||{};window.__timelines["main"]=tl;'
                  # Seeking a fresh timeline to 0 fires no onUpdate: draw 0 once the page's modules ran.
                  'document.addEventListener("DOMContentLoaded",()=>window.renderAt(0));})();</script>' % d
                + page[end:])
        nums = {}
    else:
        html = open(os.path.join(HERE, "graphics", kind + ".html"), encoding="utf-8").read()
    face = ""
    if v.get("font_file"):
        name = "font" + os.path.splitext(v["font_file"])[1].lower()
        try:
            shutil.copy(v["font_file"], os.path.join(work, "assets", name))
        except OSError:
            shutil.rmtree(work)
            print("Could not read font file: " + v["font_file"])
            return 2
        # A figure's family never takes the font's own name: HyperFrames swaps some (Avenir to Inter).
        strings["font"] = "ReelsBrandFont" if kind == "figure" else (v["font"] or "Brand")
        face = '@font-face{font-family:"%s";src:url("assets/%s");}' % (strings["font"], name)
    if system_faces:
        strings["font"] = "ReelsChosenFont"
        try:
            for weight, path, postscript in system_faces:
                suffix = ".ttf" if path.lower().endswith(".ttc") else os.path.splitext(path)[1].lower()
                if suffix not in EXTENSIONS["font_file"]:
                    raise RuntimeError("Unsupported font file: " + v["font"])
                asset = "system-font-%d%s" % (weight, suffix)
                copy_font_face(path, postscript, os.path.join(work, "assets", asset))
                face += '@font-face{font-family:"ReelsChosenFont";src:url("assets/%s");font-weight:%d;}' % (asset, weight)
        except (OSError, RuntimeError) as e:
            shutil.rmtree(work)
            print(str(e))
            return 2
    elif v["font"] and not v["font_file"]:
        face += '\n.reels-font{font-family:"%s";}' % v["font"]
        if v["font"].casefold() not in HF_FONTS:
            family = urllib.parse.quote_plus(v["font"])
            link = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=%s:wght@400;700">' % family
            html = html.replace("<!--REELS_FIGURE_HEAD-->", link + "<!--REELS_FIGURE_HEAD-->", 1) if kind == "figure" \
                else html.replace("</head>", link + "\n</head>")
    if kind == "figure":  # the page sets font-family: var(--reels-font), <fallback>
        family = ':root{--reels-font:"%s";}' % strings["font"] if v["font"] or v["font_file"] else ""
        html = html.replace("<!--REELS_FIGURE_HEAD-->", "<style>%s%s</style>" % (face, family), 1)
    html = html.replace("/*__FONTFACE__*/", face)
    if kind == "label":
        logo = "logo" + os.path.splitext(v["logo"])[1].lower()
        shutil.copy(v["logo"], os.path.join(work, "assets", logo))
        strings["logo"] = "assets/" + logo
    if kind == "window":
        html = html.replace("__AUDIO_ATTR__", 'data-has-audio="true"' if audio and v["sound"] == "on" else "muted")
        shutil.copy(v["video"], os.path.join(work, "assets", "clip.mp4"))
        if run(["ffmpeg", "-v", "error", "-y", "-ss", fmt(v["freeze"]), "-i", v["video"], "-frames:v", "1",
                os.path.join(work, "assets", "still.png")], "Could not save the frozen frame") is None:
            print("Its files are kept in " + work)
            sys.exit(3)
        if not os.path.isfile(os.path.join(work, "assets", "still.png")):
            print("Could not save the frozen frame: freeze is past the clip")
            print("Its files are kept in " + work)
            sys.exit(3)
        if run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.04:c=white:a=0.5",
                "-af", "highpass=f=1500,afade=t=out:st=0.004:d=0.036",
                os.path.join(work, "assets", "click.wav")], "Could not make the click") is None:
            print("Its files are kept in " + work)
            sys.exit(3)
        f, t, a = v["freeze"], v["talk"], v["after"]
        nums.update({"F": f, "T": t, "A": a, "W": w, "H": h, "TC0": v["tc_start"],
                     "STILL_DUR": t + 0.4, "V2_START": f + t + 0.4})
        nums["duration"] = f + t + 0.4 + a
    for key, x in nums.items():
        html = html.replace("__%s__" % key.upper(), fmt(float(x)))
    if kind != "figure" and re.search(r"__[A-Z0-9_]+__", html):
        print("Template placeholder left: " + re.search(r"__[A-Z0-9_]+__", html).group(0))
        print("Its files are kept in " + work)
        sys.exit(3)
    open(os.path.join(work, "index.html"), "w", encoding="utf-8").write(html)
    json.dump({k: str(x) for k, x in strings.items()}, open(os.path.join(work, "vars.json"), "w"))
    # --strict: a lint error fails the render. --sdr: an HDR clip in a window
    # never makes an HDR graphic (cut such clips from their -sdr.mp4 copy).
    staged_out = os.path.join(work, "render" + ext)
    try:
        result = run(["node", cli, "render", work, "--format", ext[1:], "--fps", "30", "--strict", "--sdr",
                      "--variables-file", os.path.join(work, "vars.json"), "-o", staged_out], "The graphic did not render", v["font"] if not v["font_file"] else "")
    except FontUnavailable:
        shutil.rmtree(work)
        print("NO INTERNET")
        return 5
    except FontNotFound as e:
        shutil.rmtree(work)
        print("Font not found: " + str(e))
        return 2
    except PromptTooLong:
        shutil.rmtree(work)
        print("The prompt is too long to fit in four lines")
        return 2
    if result is None:
        print("Its files are kept in " + work)
        sys.exit(3)
    if not os.path.isfile(staged_out):
        print("The graphic did not render: no output file was made")
        print("Its files are kept in " + work)
        return 3
    os.replace(staged_out, out)
    shutil.rmtree(work, ignore_errors=True)
    print("made " + out)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except MissingTool as e:
        out = os.path.abspath(sys.argv[4])
        work = os.path.splitext(out)[0] + ".graphic"
        print("Could not find %s.%s" % (e, " Its files are kept in " + work if os.path.isdir(work) else ""))
        sys.exit(3)
