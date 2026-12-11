#!/usr/bin/env python3
"""Render the animated SVG cards for github.com/matiasmorenog (profile README).

Inspired by the card layout of github.com/lohithadamisetti123, re-drawn from scratch
with Matías's warm editorial palette. Live GitHub data (avatar, repos, stars,
followers, languages, contribution calendar) is fetched on every run; if a fetch
fails, the snapshot in contrib-snapshot.json / the avatar.jpg fallback is used.

Env:
  GITHUB_TOKEN  optional, only raises the REST rate limit
  STATIC=1      disable animations (useful for screenshots)
"""
from fontTools.ttLib import TTFont
import base64, hashlib, html, subprocess, datetime as dt, json, math, os, re, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cards"
FONTS = ROOT / "fonts"
ICONS = ROOT / "icons"
OUT.mkdir(exist_ok=True)
USER = "matiasmorenog"
STATIC = os.environ.get("STATIC") == "1"
TOKEN = os.environ.get("GITHUB_TOKEN")

# ─────────── palette: warm editorial (portfolio) on a warm dark ink ───────────
BG, BG2, LINE = "#14110E", "#1D1915", "#2E2822"
CREAM, MUTE, DIM = "#F6EAD8", "#B8A995", "#76695C"
INK = "#1A1A1A"
CORAL, CORAL_D, TERRA = "#D8542A", "#A2401F", "#E8835A"
SAND, OLIVE, BLUSH = "#E9B872", "#A3B18A", "#E7A08A"
HEAT = ["#231E19", "#4A2618", "#7A3A22", "#A2401F", "#D8542A", "#F0A070"]
ACCENTS = [CORAL, SAND, OLIVE, BLUSH]

FONT_FILES = {
    "b5": ("Brico", "bricolage-grotesque-latin-500-normal.woff", 500),
    "b7": ("Brico", "bricolage-grotesque-latin-700-normal.woff", 700),
    "b8": ("Brico", "bricolage-grotesque-latin-800-normal.woff", 800),
    "mo": ("Frag", "fragment-mono-latin-400-normal.woff", 400),
}
BASE_CSS = (".b{font-family:'Brico','Helvetica Neue',Arial,sans-serif}"
            ".m{font-family:'Frag','Courier New',monospace}"
            ".rise{animation:rise .8s cubic-bezier(.2,.8,.2,1)}@keyframes rise{from{opacity:0;transform:translateY(14px)}}"
            ".pop{animation:pop .6s cubic-bezier(.2,1.4,.4,1)}@keyframes pop{from{opacity:0;transform:scale(.6)}}"
            ".grow{transform-box:fill-box;transform-origin:left;animation:grow 1.2s ease-out}@keyframes grow{from{transform:scaleX(0)}}"
            ".blink{animation:blink 1s steps(1) infinite}@keyframes blink{50%{opacity:0}}")
REDUCED = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
if STATIC:
    REDUCED += "*{animation:none!important}"


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


SUBSET_DIR = ROOT / "fonts" / "subset"


def face(key, chars=None):
    """Embed a font, subset to `chars` when given (keeps each card small)."""
    fam, fn, w = FONT_FILES[key]
    path = FONTS / fn
    if chars:
        SUBSET_DIR.mkdir(parents=True, exist_ok=True)
        tag = hashlib.sha1("".join(sorted(chars)).encode()).hexdigest()[:10]
        out = SUBSET_DIR / f"{key}-{tag}.woff"
        if not out.exists():
            subprocess.run(["pyftsubset", str(path), f"--text={''.join(sorted(chars))}", "--flavor=woff",
                            "--layout-features=", "--no-hinting", "--desubroutinize", f"--output-file={out}"],
                           check=True, capture_output=True)
        path = out
        w2 = out.with_suffix(".woff2")
        if not w2.exists():
            try:
                f = TTFont(out)
                f.flavor = "woff2"
                f.save(w2)
            except Exception as e:
                print("  woff2 unavailable:", e)
        if w2.exists():
            path = w2
    fmt = "woff2" if path.suffix == ".woff2" else "woff"
    data = base64.b64encode(path.read_bytes()).decode()
    return (f"@font-face{{font-family:'{fam}';font-weight:{w};font-style:normal;"
            f"src:url(data:font/{fmt};base64,{data}) format('{fmt}')}}")


def used_chars(body, cls):
    chars = set()
    for m in re.finditer(r'<text\b([^>]*)>(.*?)</text>', body, flags=re.S):
        if f'class="{cls}' in m.group(1) or f" {cls}" in m.group(1):
            chars |= set(html.unescape(re.sub(r"<[^>]+>", "", m.group(2))))
    return chars


def svg_doc(w, h, body, css="", fonts=("b5", "b7", "b8", "mo")):
    cls_of = {"b5": "b", "b7": "b", "b8": "b", "mo": "m"}
    style = ""
    for f in fonts:
        chars = used_chars(body, cls_of[f])
        if not chars:
            continue
        style += face(f, chars)
    style += BASE_CSS + css + REDUCED
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none"><style>{style}</style>{body}</svg>')


def optimize(svg):
    """Minify with svgo when available (keeps ids, animation classes and embedded data)."""
    exe = os.environ.get("SVGO", "/tmp/svgo/node_modules/svgo/bin/svgo.js")
    if not Path(exe).exists():
        return svg
    cfg = ROOT / "svgo.config.mjs"
    cfg.write_text("""export default { multipass: true, js2svg: { pretty: false }, plugins: [
  { name: 'preset-default', params: { overrides: { cleanupIds: false, convertPathData: { floatPrecision: 1 },
    inlineStyles: false, mergeStyles: false, collapseGroups: false, removeUnknownsAndDefaults: false,
    cleanupNumericValues: { floatPrecision: 1 } } } } ] };
""")
    tmp_in = ROOT / ".opt-in.svg"
    tmp_out = ROOT / ".opt-out.svg"
    tmp_in.write_text(svg, encoding="utf-8")
    r = subprocess.run(["node", exe, "--config", str(cfg), "-i", str(tmp_in), "-o", str(tmp_out)], capture_output=True)
    out = tmp_out.read_text(encoding="utf-8") if r.returncode == 0 and tmp_out.exists() else svg
    for t in (tmp_in, tmp_out):
        t.unlink(missing_ok=True)
    return out if len(out) < len(svg) else svg


def write(name, content):
    i = content.index(">", content.index("<svg")) + 1
    content = content[:i] + icon_defs() + content[i:]
    reset_icons()
    content = optimize(content)
    (OUT / name).write_text(content, encoding="utf-8")
    print(f"  {name:32s} {len(content) // 1024} KB")


def dot_pattern(pid="dots"):
    return (f'<pattern id="{pid}" width="22" height="22" patternUnits="userSpaceOnUse">'
            f'<circle cx="2" cy="2" r="1.3" fill="#2A241E"/></pattern>')


def card(w, h, title=None, sub=None, rx=18):
    b = (f'<defs>{dot_pattern()}</defs><rect width="{w}" height="{h}" rx="{rx}" fill="{BG}"/>'
         f'<rect width="{w}" height="{h}" rx="{rx}" fill="url(#dots)"/>'
         f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{rx}" stroke="{LINE}"/>')
    if title:
        b += f'<text x="32" y="46" class="b" font-weight="700" font-size="22" fill="{CREAM}">{esc(title)}</text>'
    if sub:
        b += (f'<text x="{w - 32}" y="45" text-anchor="end" class="m" font-size="12" letter-spacing="1.5" '
              f'fill="{DIM}">{esc(sub)}</text>')
    return b


BRAND = {"react": "#149ECA", "nextdotjs": "#000000", "typescript": "#3178C6", "javascript": "#C9A800",
         "vuedotjs": "#41B883", "tailwindcss": "#06B6D4", "nodedotjs": "#5FA04E", "postgresql": "#4169E1",
         "prisma": "#2D3748", "vercel": "#000000", "git": "#F05032", "github": "#181717",
         "storybook": "#FF4785", "expo": "#1B1F23", "redux": "#764ABC", "figma": "#F24E1E"}


def paw(x, y, size, color):
    """Small inline paw print, (x, y) = top-left of a size x size box."""
    k = size / 24
    return (f'<g transform="translate({x},{y}) scale({k:.3f})" fill="{color}">'
            '<ellipse cx="12" cy="16.2" rx="6.2" ry="5.2"/>'
            '<ellipse cx="4.6" cy="10.2" rx="2.5" ry="3.3" transform="rotate(-20 4.6 10.2)"/>'
            '<ellipse cx="9.4" cy="5.6" rx="2.5" ry="3.3" transform="rotate(-7 9.4 5.6)"/>'
            '<ellipse cx="14.6" cy="5.6" rx="2.5" ry="3.3" transform="rotate(7 14.6 5.6)"/>'
            '<ellipse cx="19.4" cy="10.2" rx="2.5" ry="3.3" transform="rotate(20 19.4 10.2)"/></g>')


ICON_DEFS = {}  # per card: key -> (symbol id, path d)


def reset_icons():
    ICON_DEFS.clear()


def icon(slug, x, y, size, color=None):
    """Reference a shared <symbol> (defined once per card by icon_defs())."""
    p = ICONS / f"{slug}.svg"
    if not p.exists():
        return ""
    fill = color or BRAND.get(slug, INK)
    key = (slug, fill)
    if key not in ICON_DEFS:
        d = re.search(r'<path d="([^"]+)"', p.read_text()).group(1)
        ICON_DEFS[key] = (f"i{len(ICON_DEFS)}", d, fill)
    sid = ICON_DEFS[key][0]
    k = size / 24
    return f'<use href="#{sid}" width="24" height="24" transform="translate({x:.1f},{y:.1f}) scale({k:.3f})"/>'


def icon_defs():
    if not ICON_DEFS:
        return ""
    return "<defs>" + "".join(f'<symbol id="{sid}" viewBox="0 0 24 24"><path d="{d}" fill="{fill}"/></symbol>'
                              for sid, d, fill in ICON_DEFS.values()) + "</defs>"


def shade(hx, f):
    r, g, b = int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c * f))) for c in (r, g, b))


# ─────────── data ───────────
def get(url, raw=False):
    h = {"User-Agent": "profile-render"}
    if TOKEN and "api.github.com" in url:
        h["Authorization"] = f"Bearer {TOKEN}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=20) as r:
        data = r.read()
    return data if raw else json.loads(data)


def load_stats():
    st = {"followers": 1, "repos": 22, "stars": 0, "langs": {}, "source": "snapshot"}
    try:
        u = get(f"https://api.github.com/users/{USER}")
        repos = get(f"https://api.github.com/users/{USER}/repos?per_page=100")
        langs = {}
        for r in repos:
            if r.get("fork"):
                continue
            for k, v in get(r["languages_url"]).items():
                langs[k] = langs.get(k, 0) + v
        st.update(followers=u["followers"], repos=u["public_repos"],
                  stars=sum(r["stargazers_count"] for r in repos), langs=langs, source="live")
    except Exception as e:
        print("  stats: snapshot fallback", e)
        st["langs"] = {"TypeScript": 79.8, "JavaScript": 16.0, "CSS": 2.3, "Vue": 0.7, "Shell": 0.6, "HTML": 0.6}
    # contribution calendar (public HTML page)
    cells = None
    try:
        html = get(f"https://github.com/users/{USER}/contributions", raw=True).decode()
        tips = {m.group(1): m.group(2) for m in re.finditer(
            r'<tool-tip[^>]*for="contribution-day-component-(\d+-\d+)"[^>]*>([^<]*)</tool-tip>', html)}
        cells = []
        for m in re.finditer(r"<td\b[^>]*>", html):
            t = m.group(0)
            d = re.search(r'data-date="([^"]+)"', t)
            l = re.search(r'data-level="(\d)"', t)
            ix = re.search(r'id="contribution-day-component-(\d+)-(\d+)"', t)
            if d and l and ix:
                n = re.match(r"(\d+) contribution", tips.get(f"{ix.group(1)}-{ix.group(2)}", ""))
                cells.append(dict(date=d.group(1), level=int(l.group(1)), dow=int(ix.group(1)),
                                  week=int(ix.group(2)), count=int(n.group(1)) if n else 0))
        if not cells:
            raise RuntimeError("no cells")
    except Exception as e:
        print("  calendar: snapshot fallback", e)
        cells = json.loads((ROOT / "contrib-snapshot.json").read_text())
    cells.sort(key=lambda c: c["date"])
    st["cells"] = cells
    st["total"] = sum(c["count"] for c in cells)
    today = dt.date.today()
    run = longest = 0
    best = cur_start = None
    start = None
    for c in cells:
        if c["count"] > 0:
            if run == 0:
                start = c["date"]
            run += 1
            if run > longest:
                longest, best = run, (start, c["date"])
        else:
            run = 0
    cur = 0
    for c in reversed(cells):
        d = dt.date.fromisoformat(c["date"])
        if d > today:
            continue
        if c["count"] > 0:
            cur += 1
            cur_start = c["date"]
        elif d == today:
            continue
        else:
            break
    st.update(current=cur, current_start=cur_start, longest=longest, longest_range=best)
    return st


def load_avatar():
    try:
        data = get(f"https://avatars.githubusercontent.com/{USER}?size=520", raw=True)
        mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
    except Exception:
        data = (ROOT / "avatar.jpg").read_bytes()
        mime = "image/jpeg"
    # recompress: the portrait is shown at ~340 px, so 400 px is plenty
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGB")
        if im.width > 340:
            im = im.resize((340, 340), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=74, method=6)
        data, mime = buf.getvalue(), "image/webp"
    except Exception as e:
        print("  avatar: no recompress", e)
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def fmt_day(d):
    return dt.date.fromisoformat(d).strftime("%b %d").replace(" 0", " ")


# ─────────── 01 · HEADER ───────────
def header(st, avatar):
    W, H = 1280, 560
    cx, cy, R = 290, 280, 170
    body = card(W, H)
    # orbit rings + ticks
    ticks = ""
    tickcols = {}
    for i in range(48):
        a = i * math.tau / 48
        r1, r2 = R + 22, R + 22 + (16 if i % 4 == 0 else 8)
        col = [CORAL, SAND, OLIVE, TERRA][i % 4]
        tickcols.setdefault(col, []).append(f"M{cx + r1 * math.cos(a):.0f} {cy + r1 * math.sin(a):.0f}L{cx + r2 * math.cos(a):.0f} {cy + r2 * math.sin(a):.0f}")
    orbit_icons = ""
    for i, (slug, ang) in enumerate([("react", -70), ("nextdotjs", -20), ("typescript", 30), ("postgresql", 150), ("vercel", 210)]):
        a = math.radians(ang)
        ox, oy = cx + (R + 62) * math.cos(a), cy + (R + 62) * math.sin(a)
        orbit_icons += (f'<g class="float" style="animation-delay:{-i * .7:.1f}s"><circle cx="{ox:.1f}" cy="{oy:.1f}" r="22" fill="{BG2}" stroke="{LINE}"/>'
                        f'{icon(slug, ox - 12, oy - 12, 24, CREAM if slug in ("nextdotjs", "vercel") else None)}</g>')
    ticks = "".join(f'<path d="{"".join(d)}" stroke="{col}" stroke-width="4" stroke-linecap="round"/>' for col, d in tickcols.items())
    # pixel-tile assembly: the portrait is revealed tile by tile
    tiles, n = "", 9
    tilegroups = {}
    step = 2 * R / n
    k = 0
    for i in range(n):
        for j in range(n):
            x, y = cx - R + i * step, cy - R + j * step
            mx, my = x + step / 2 - cx, y + step / 2 - cy
            if math.hypot(mx, my) > R + step * .4:
                continue
            bucket = (k * 37 % 81) % 8
            tilegroups.setdefault(bucket, []).append(f"M{x:.1f} {y:.1f}h{step + .6:.1f}v{step + .6:.1f}h-{step + .6:.1f}z")
            k += 1
    tiles = "".join(f'<path d="{"".join(d)}" fill="#fff" class="tile" style="animation-delay:{b * .22:.2f}s"/>'
                    for b, d in sorted(tilegroups.items()))
    body += (f'<defs><clipPath id="pc"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>'
             f'<mask id="pm"><g clip-path="url(#pc)">{tiles}</g></mask>'
             f'<radialGradient id="glow"><stop offset="0" stop-color="{CORAL}" stop-opacity=".35"/><stop offset="1" stop-color="{CORAL}" stop-opacity="0"/></radialGradient></defs>'
             f'<circle cx="{cx}" cy="{cy}" r="{R + 90}" fill="url(#glow)"/>'
             f'<g class="spin" style="transform-origin:{cx}px {cy}px">{ticks}</g>'
             f'<image href="{avatar}" x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}" preserveAspectRatio="xMidYMid slice" mask="url(#pm)"/>'
             f'<circle cx="{cx}" cy="{cy}" r="{R + 4}" stroke="{CORAL}" stroke-width="3"/>'
             f'{orbit_icons}')
    # right side text
    x0 = 570
    body += f'<text x="{x0}" y="118" class="m" font-size="17" fill="{DIM}">~/github $ whoami</text>'
    body += f'<text x="{x0}" y="196" class="b" font-weight="800" font-size="68" fill="{CREAM}">Matías Moreno</text>'
    lines = ["Senior Full Stack Developer", "React · Next.js · TypeScript · Node.js", "10+ years building production web apps"]
    # typing carousel: each line is typed, held, erased.
    # Base state (no animation / reduced motion): only the first phrase is visible.
    tdefs, ttxt = "", ""
    per = 4.5
    total = per * len(lines)
    for i, ln in enumerate(lines):
        seg = 100 / len(lines)
        a0 = i * seg                      # segment start
        t_in = a0 + seg * .35             # fully typed
        t_hold = a0 + seg * .82           # start erasing
        a1 = (i + 1) * seg                # erased
        if i == 0:
            base_clip, base_op = "", "1"
            keys = [(0, 1), (t_hold, 1), (a1 - .01, 0), (100 - .01, 0), (100, 1)]
            okeys = [(0, 1), (a1 - .01, 1), (a1, 0), (100 - .01, 0), (100, 1)]
        else:
            base_clip, base_op = "transform:scaleX(0);", "0"
            keys = [(0, 0), (a0, 0), (t_in, 1), (t_hold, 1), (a1 - .01, 0), (100, 0)]
            okeys = [(0, 0), (a0, 0), (a0 + .01, 1), (a1 - .01, 1), (a1, 0), (100, 0)]
        kf = "".join(f"{p:.2f}%{{transform:scaleX({v})}}" for p, v in keys)
        okf = "".join(f"{p:.2f}%{{opacity:{v}}}" for p, v in okeys)
        tdefs += (f'<clipPath id="tp{i}" clipPathUnits="userSpaceOnUse"><rect x="{x0 - 2}" y="215" width="640" height="50" class="tw{i}" '
                  f'style="transform-box:fill-box;transform-origin:left;{base_clip}"/></clipPath>')
        tdefs += (f'<style>.tw{i}{{animation:tw{i} {total}s steps(32) infinite}}@keyframes tw{i}{{{kf}}}'
                  f'.to{i}{{opacity:{base_op};animation:to{i} {total}s linear infinite}}@keyframes to{i}{{{okf}}}</style>')
        ttxt += (f'<text x="{x0}" y="252" class="m to{i}" font-size="27" fill="{TERRA}" clip-path="url(#tp{i})">{esc(ln)}</text>')
    body += f"<defs>{tdefs}</defs>{ttxt}"
    body += f'<rect x="{x0 - 14}" y="226" width="3" height="34" fill="{SAND}" class="blink"/>'
    meta = [("pin", "Tigre, Buenos Aires, Argentina"), ("code", "Full stack · SaaS, B2B, healthcare, banking"),
            ("paw", "Coding with Kuma")]
    for i, (g, t) in enumerate(meta):
        y = 318 + i * 42
        if g == "pin":
            ic = f'<path d="M{x0 + 9} {y + 10}c-6 -8 -9 -12 -9 -17a9 9 0 0 1 18 0c0 5 -3 9 -9 17z" stroke="{SAND}" stroke-width="2"/><circle cx="{x0 + 9}" cy="{y - 7}" r="3" fill="{SAND}"/>'
        elif g == "code":
            ic = f'<path d="M{x0 + 5} {y - 12}l-7 6l7 6M{x0 + 13} {y - 12}l7 6l-7 6" stroke="{SAND}" stroke-width="2" stroke-linecap="round"/>'
        else:
            ic = (f'<g fill="{SAND}"><ellipse cx="{x0 + 9}" cy="{y + 1}" rx="6" ry="5"/><circle cx="{x0 + 1}" cy="{y - 6}" r="2.6"/>'
                  f'<circle cx="{x0 + 6}" cy="{y - 10}" r="2.6"/><circle cx="{x0 + 12}" cy="{y - 10}" r="2.6"/><circle cx="{x0 + 17}" cy="{y - 6}" r="2.6"/></g>')
        body += ic + f'<text x="{x0 + 34}" y="{y + 1}" class="b" font-weight="500" font-size="20" fill="{MUTE}">{esc(t)}</text>'
        if g == "paw":
            body += paw(x0 + 34 + 152, y - 16, 22, TERRA)
    stats = [(st["followers"], "followers"), (st["stars"], "stars"), (st["repos"], "repositories"), (st["total"], "contributions / yr")]
    for i, (v, lab) in enumerate(stats):
        x = x0 + i * 160
        body += (f'<g class="rise" style="animation-delay:{.3 + i * .1:.1f}s"><text x="{x}" y="500" class="b" font-weight="800" font-size="40" fill="{CREAM}">{v:,}</text>'
                 f'<text x="{x}" y="526" class="m" font-size="14" fill="{DIM}">{lab}</text></g>')
    css = (".spin{animation:spin 60s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}"
           ".float{animation:float 5s ease-in-out infinite}@keyframes float{50%{transform:translateY(-8px)}}"
           ".tile{animation:tile 1.1s ease-out}@keyframes tile{from{opacity:0}}")
    write("01-header.svg", svg_doc(W, H, body, css))
    return avatar


# ─────────── 02 · ABOUT as a chat ───────────
def about(avatar):
    W = 1280
    head = (f'<defs><clipPath id="av"><circle cx="58" cy="46" r="22"/></clipPath></defs>'
             f'<rect x="1" y="1" width="{W - 2}" height="88" rx="18" fill="{BG2}"/>'
             f'<image href="{avatar}" x="36" y="24" width="44" height="44" clip-path="url(#av)"/>'
             f'<text x="94" y="44" class="b" font-weight="700" font-size="19" fill="{CREAM}">Matías Moreno</text>'
             f'<circle cx="98" cy="64" r="4" fill="{OLIVE}"/><text x="110" y="69" class="m" font-size="13" fill="{OLIVE}">online · usually replies in a commit</text>'
             f'<text x="{W - 32}" y="52" text-anchor="end" class="m" font-size="12" letter-spacing="1.5" fill="{DIM}">ABOUT ME</text>')
    msgs = [
        (False, ["Hey! Quick intro?"]),
        (True, ["Hi, I’m Matías — a Senior Full Stack Developer", "from Tigre, Argentina, with 10+ years of experience."]),
        (False, ["What do you build?"]),
        (True, ["Production web apps: a B2B quoting platform, a multi-tenant", "e-commerce SaaS, and this portfolio."]),
        (False, ["Tech you reach for?"]),
        (True, ["React · Next.js · TypeScript · Node.js · PostgreSQL · Vercel"]),
        (False, ["And right now?"]),
        (True, ["Building Nexus Web Store, Rocha Cotizador and mmoreno-ui.", "También en español · Desarrollador Full Stack Senior"]),
    ]
    y = 118
    chat = ""
    for i, (me, lines) in enumerate(msgs):
        h = 26 + len(lines) * 26
        w = max(len(l) for l in lines) * 9.6 + 44
        delay = .25 * i
        if me:
            x = W - 40 - w
            fill, tc = CORAL, CREAM
        else:
            x = 40
            fill, tc = "#26211C", CREAM
        chat += f'<g class="rise" style="animation-delay:{delay:.2f}s"><rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="{h}" rx="18" fill="{fill}"/>'
        for k, l in enumerate(lines):
            chat += f'<text x="{x + 22:.0f}" y="{y + 34 + k * 26}" class="b" font-weight="500" font-size="19" fill="{tc}">{esc(l)}</text>'
        chat += "</g>"
        y += h + 14
    H = y + 18
    body = card(W, H) + head + chat
    write("02-about.svg", svg_doc(W, H, body))


# ─────────── 03 · TECH STACK on orbiting rings ───────────
STACK = [
    ("LANGUAGES & FRONTEND", [("react", "React"), ("nextdotjs", "Next.js"), ("typescript", "TypeScript"),
                              ("javascript", "JavaScript"), ("vuedotjs", "Vue.js"), ("tailwindcss", "Tailwind")]),
    ("BACKEND & DATA", [("nodedotjs", "Node.js"), ("postgresql", "PostgreSQL"), ("prisma", "Prisma")]),
    ("TOOLS & DESIGN", [("vercel", "Vercel"), ("figma", "Figma"), ("storybook", "Storybook"), ("git", "Git")]),
]


def stack():
    W, H = 1280, 720
    body = card(W, H, "Tech Stack", f"{sum(len(r[1]) for r in STACK)} TOOLS · ALWAYS ORBITING")
    for r, (label, items) in enumerate(STACK):
        cy = 170 + r * 190
        body += (f'<ellipse cx="{W / 2}" cy="{cy + 40}" rx="560" ry="62" stroke="{LINE}" stroke-width="1.5" stroke-dasharray="3 7"/>'
                 f'<ellipse cx="{W / 2}" cy="{cy + 40}" rx="330" ry="30" fill="{CORAL}" opacity=".07"/>'
                 f'<text x="{W / 2}" y="{cy - 38}" text-anchor="middle" class="m" font-size="13" letter-spacing="2" fill="{SAND}">{esc(label)}</text>')
        n = len(items)
        for i, (slug, name) in enumerate(items):
            x = W / 2 + (i - (n - 1) / 2) * (1040 / max(n, 6))
            yy = cy + 40 + (10 if i % 2 else -10)
            rad = 36 if i % 2 == 0 else 30
            mono = slug in ("nextdotjs", "vercel", "prisma")
            body += (f'<g class="float" style="animation-delay:{-i * .6 - r * .3:.1f}s">'
                     f'<circle cx="{x:.0f}" cy="{yy:.0f}" r="{rad}" fill="#EFE6D8"/>'
                     f'<circle cx="{x:.0f}" cy="{yy:.0f}" r="{rad}" stroke="{CORAL_D}" stroke-opacity=".25"/>'
                     f'{icon(slug, x - rad * .52, yy - rad * .52, rad * 1.04, INK if mono else None)}'
                     f'<text x="{x:.0f}" y="{yy + rad + 24:.0f}" text-anchor="middle" class="m" font-size="13" fill="{MUTE}">{name}</text></g>')
    css = ".float{animation:float 5s ease-in-out infinite}@keyframes float{50%{transform:translateY(-9px)}}"
    write("03-stack.svg", svg_doc(W, H, body, css))


# ─────────── 04 · STATS bars + language donut ───────────
def iso_bar(x, ybase, w, d, h, col):
    """3D bar standing on ybase, front face x..x+w, extruded up-right by d."""
    top, left, right = shade(col, 1.25), shade(col, .95), shade(col, .62)
    yt = ybase - h
    return (f'<rect x="{x}" y="{yt:.1f}" width="{w}" height="{h:.1f}" fill="{left}"/>'
            f'<path d="M{x + w} {yt:.1f}l{d} -{d * .5:.1f}v{h:.1f}l-{d} {d * .5:.1f}z" fill="{right}"/>'
            f'<path d="M{x} {yt:.1f}l{d} -{d * .5:.1f}h{w}l-{d} {d * .5:.1f}z" fill="{top}"/>')


def stats_card(st):
    W, H = 630, 380
    body = card(W, H, "Matías’s GitHub Stats", "LOG SCALE · EACH BAR VS. ITS OWN TARGET")
    # (label, value, target that fills the bar) — trophy-style thresholds, one per metric
    vals = [("Contrib.", st["total"], 1000), ("Repos", st["repos"], 50), ("Stars", st["stars"], 50), ("Followers", st["followers"], 50)]
    base = 310
    for i, (lab, v, target) in enumerate(vals):
        x = 60 + i * 92
        frac = min(1.0, math.log10(v + 1) / math.log10(target + 1))
        h = 14 + 184 * frac
        col = [CORAL, SAND, OLIVE, BLUSH][i]
        body += (f'<g class="rise" style="animation-delay:{.2 + i * .12:.1f}s">{iso_bar(x, base, 46, 18, h, col)}'
                 f'<text x="{x + 30}" y="{base - h - 20}" text-anchor="middle" class="b" font-weight="700" font-size="18" fill="{CREAM}">{v:,}</text></g>'
                 f'<text x="{x + 30}" y="{base + 34}" text-anchor="middle" class="m" font-size="12" fill="{DIM}">{lab}</text>')
    body += f'<line x1="30" y1="{base + 4}" x2="{W - 30}" y2="{base + 4}" stroke="{LINE}"/>'
    write("04-stats.svg", svg_doc(W, H, body))


def langs_card(st):
    W, H = 630, 380
    body = card(W, H, "Most Used Languages", "PUBLIC REPOS · BY BYTES")
    langs = sorted(st["langs"].items(), key=lambda kv: -kv[1])
    tot = sum(v for _, v in langs) or 1
    top = langs[:4]
    other = sum(v for _, v in langs[4:])
    if other:
        top.append(("Other", other))
    cols = [CORAL, SAND, OLIVE, BLUSH, "#7C6F62"]
    cx, cy, rx, ry = 200, 215, 130, 62
    a = -math.pi / 2
    depth = 26
    segs_top, segs_side = "", ""
    for i, (name, v) in enumerate(top):
        frac = v / tot
        a2 = a + frac * math.tau
        large = 1 if frac > .5 else 0
        x1, y1 = cx + rx * math.cos(a), cy + ry * math.sin(a)
        x2, y2 = cx + rx * math.cos(a2), cy + ry * math.sin(a2)
        ix1, iy1 = cx + rx * .58 * math.cos(a), cy + ry * .58 * math.sin(a)
        ix2, iy2 = cx + rx * .58 * math.cos(a2), cy + ry * .58 * math.sin(a2)
        segs_top += (f'<path d="M{x1:.1f} {y1:.1f}A{rx} {ry} 0 {large} 1 {x2:.1f} {y2:.1f}L{ix2:.1f} {iy2:.1f}'
                     f'A{rx * .58:.1f} {ry * .58:.1f} 0 {large} 0 {ix1:.1f} {iy1:.1f}Z" fill="{cols[i]}"/>')
        # side wall for the front half
        if math.sin(a) > -.2 or math.sin(a2) > -.2:
            segs_side += (f'<path d="M{x1:.1f} {y1:.1f}A{rx} {ry} 0 {large} 1 {x2:.1f} {y2:.1f}V{y2 + depth:.1f}'
                          f'A{rx} {ry} 0 {large} 0 {x1:.1f} {y1 + depth:.1f}Z" fill="{shade(cols[i], .6)}"/>')
        a = a2
    body += f'<g class="pop" style="transform-origin:{cx}px {cy}px">{segs_side}{segs_top}</g>'
    for i, (name, v) in enumerate(top):
        y = 130 + i * 42
        body += (f'<rect x="400" y="{y - 12}" width="14" height="14" rx="3" fill="{cols[i]}"/>'
                 f'<text x="426" y="{y}" class="b" font-weight="500" font-size="16" fill="{CREAM}">{esc(name)}</text>'
                 f'<text x="{W - 32}" y="{y}" text-anchor="end" class="m" font-size="14" fill="{MUTE}">{100 * v / tot:.1f}%</text>')
    write("04-languages.svg", svg_doc(W, H, body))


# ─────────── 05 · STREAK ───────────
def streak_card(st):
    W, H = 1280, 250
    body = card(W, H)
    lr = st["longest_range"]
    cols = [
        (f'{st["total"]:,}', "Total Contributions", f'{fmt_day(st["cells"][0]["date"])} – Present'),
        (f'{st["current"]}', "Current Streak", (f'since {fmt_day(st["current_start"])}' if st["current"] else "start one today")),
        (f'{st["longest"]}', "Longest Streak", (f'{fmt_day(lr[0])} – {fmt_day(lr[1])}' if lr else "")),
    ]
    for i, (v, lab, sub) in enumerate(cols):
        x = W * (i + .5) / 3
        col = CREAM if i != 1 else TERRA
        body += (f'<text x="{x:.0f}" y="118" text-anchor="middle" class="b" font-weight="800" font-size="56" fill="{col}">{v}</text>'
                 f'<text x="{x:.0f}" y="156" text-anchor="middle" class="b" font-weight="700" font-size="20" fill="{col}">{lab}</text>'
                 f'<text x="{x:.0f}" y="186" text-anchor="middle" class="m" font-size="14" fill="{DIM}">{esc(sub)}</text>')
        if i:
            body += f'<line x1="{W * i / 3:.0f}" y1="50" x2="{W * i / 3:.0f}" y2="200" stroke="{LINE}"/>'
    # flame
    fx = W / 2
    body += (f'<g class="flame" style="transform-origin:{fx}px 60px"><path d="M{fx} 22c10 14 20 20 20 36a20 20 0 0 1 -40 0c0 -8 4 -14 8 -18c0 6 3 9 6 10c-2 -10 0 -20 6 -28z" fill="{CORAL}"/>'
             f'<path d="M{fx} 44c5 7 9 10 9 17a9 9 0 0 1 -18 0c0 -6 4 -11 9 -17z" fill="{SAND}"/></g>')
    css = ".flame{animation:fl 1.4s ease-in-out infinite}@keyframes fl{50%{transform:scale(1.08) rotate(-3deg)}}"
    write("05-streak.svg", svg_doc(W, H, body, css))


# ─────────── 06 · CONTRIBUTION GRID with a "falling block" sweep ───────────
def contrib(st):
    W, H = 1280, 470
    body = card(W, H, f'{st["total"]:,} contributions in the last year', "CONTRIBUTION GRID")
    cells = st["cells"]
    weeks = max(c["week"] for c in cells) + 1
    size, gap = 15, 4
    gw = weeks * (size + gap)
    gx = (W - gw) / 2 + 30
    gy = 150
    # month labels
    seen, labels = set(), ""
    for c in cells:
        m = c["date"][:7]
        if m not in seen and c["dow"] == 0:
            seen.add(m)
            labels += (f'<text x="{gx + c["week"] * (size + gap):.0f}" y="{gy - 14}" class="m" font-size="12" fill="{DIM}">'
                       f'{dt.date.fromisoformat(c["date"]).strftime("%b")}</text>')
    body += labels
    for name, row in [("Mon", 1), ("Wed", 3), ("Fri", 5)]:
        body += f'<text x="{gx - 14}" y="{gy + row * (size + gap) + 12}" text-anchor="end" class="m" font-size="12" fill="{DIM}">{name}</text>'
    byweek = {}
    for c in cells:
        byweek.setdefault(c["week"], []).append(c)
    for wk in sorted(byweek):
        x = gx + wk * (size + gap)
        levels = {}
        for c in byweek[wk]:
            y = gy + c["dow"] * (size + gap)
            levels.setdefault(c["level"], []).append(f"M{x:.0f} {y:.0f}h{size}v{size}h-{size}z")
        blocks = "".join(f'<path d="{"".join(d)}" fill="{HEAT[lv]}"/>' for lv, d in sorted(levels.items()))
        body += f'<g class="drop" style="animation-delay:{wk * .06:.2f}s">{blocks}</g>'
    # sweeping highlight
    body += (f'<rect x="{gx - 6:.0f}" y="{gy - 6}" width="6" height="{7 * (size + gap) + 8}" fill="{SAND}" opacity=".0" class="sweep"/>')
    lx = W - 32 - 6 * 20 - 90
    body += f'<text x="{lx}" y="{H - 26}" class="m" font-size="12" fill="{DIM}">Less</text>'
    for i, col in enumerate(HEAT):
        body += f'<rect x="{lx + 36 + i * 20}" y="{H - 38}" width="14" height="14" rx="3" fill="{col}"/>'
    body += f'<text x="{lx + 36 + 6 * 20 + 6}" y="{H - 26}" class="m" font-size="12" fill="{DIM}">More</text>'
    css = (".drop{animation:drop 1s cubic-bezier(.3,1.3,.5,1)}@keyframes drop{from{opacity:0;transform:translateY(-40px)}}")
    write("06-contributions.svg", svg_doc(W, H, body, css))


# ─────────── 07 · ACTIVITY last 60 days as 3D ribbon ───────────
def activity(st):
    W, H = 1280, 400
    today = dt.date.today()
    days = [c for c in st["cells"] if dt.date.fromisoformat(c["date"]) <= today][-60:]
    body = card(W, H, "Contribution Activity", f"LAST 60 DAYS · {sum(c['count'] for c in days)} CONTRIBUTIONS")
    mx = max(c["count"] for c in days) or 1
    base, top = 330, 90
    x0, x1 = 70, W - 70
    n = len(days)
    stepx = (x1 - x0) / max(n - 1, 1)
    pts = [(x0 + i * stepx, base - (base - top) * c["count"] / mx) for i, c in enumerate(days)]
    d = 16  # depth
    # side faces (extrusion down-left)
    area = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    side = (area + " L" + " L".join(f"{x - d:.1f} {y + d * .5:.1f}" for x, y in reversed(pts)) + "Z")
    body += (f'<defs><linearGradient id="ag" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{CORAL}" stop-opacity=".55"/>'
             f'<stop offset="1" stop-color="{CORAL}" stop-opacity=".05"/></linearGradient></defs>')
    for k in range(5):
        y = base - (base - top) * k / 4
        body += (f'<line x1="{x0}" y1="{y:.0f}" x2="{x1}" y2="{y:.0f}" stroke="{LINE}"/>'
                 f'<text x="{x1 + 12}" y="{y + 4:.0f}" class="m" font-size="11" fill="{DIM}">{round(mx * k / 4)}</text>')
    body += (f'<path d="{area} L{pts[-1][0]:.1f} {base} L{pts[0][0]:.1f} {base}Z" fill="url(#ag)" class="fade"/>'
             f'<path d="{side}" fill="{CORAL_D}" opacity=".45"/>'
             f'<path d="{area}" stroke="{TERRA}" stroke-width="3" stroke-linejoin="round" class="fade"/>')
    pk = max(range(n), key=lambda i: days[i]["count"])
    body += (f'<circle cx="{pts[pk][0]:.1f}" cy="{pts[pk][1]:.1f}" r="6" fill="{SAND}"/>'
             f'<text x="{pts[pk][0]:.1f}" y="{pts[pk][1] - 14:.1f}" text-anchor="middle" class="m" font-size="12" fill="{SAND}">peak · {days[pk]["count"]}</text>')
    for i in range(0, n, 7):
        body += (f'<text x="{pts[i][0]:.1f}" y="{base + 34}" text-anchor="middle" class="m" font-size="12" fill="{DIM}">'
                 f'{fmt_day(days[i]["date"])}</text>')
    css = ".fade{animation:fade 1.4s ease-out}@keyframes fade{from{opacity:0}}"
    write("07-activity.svg", svg_doc(W, H, body, css))


# ─────────── 08 · TROPHIES ───────────
def trophies(st):
    W, H = 1280, 360
    T = [("Contributions", st["total"], [1000, 500, 250, 100, 50, 10], ""),
         ("Stars", st["stars"], [200, 100, 50, 20, 10, 1], ""),
         ("Repositories", st["repos"], [80, 50, 30, 20, 10, 1], ""),
         ("Followers", st["followers"], [500, 200, 100, 50, 20, 1], ""),
         ("Longest Streak", st["longest"], [100, 50, 30, 14, 7, 3], " days"),
         ("Experience", 10, [10, 8, 6, 4, 2, 1], "+ yrs")]
    ranks = ["SSS", "SS", "S", "AAA", "AA", "A"]
    metal = {"S": ("#FBE3B5", "#D9A35A", "#7A4E1C"), "A": ("#F6EAD8", "#C9B79F", "#6E5E4C"), "B": ("#F0B49A", "#C9683F", "#6E3018")}
    body = card(W, H, "Trophy Cabinet", "RANKED FROM PUBLIC GITHUB DATA")
    w = (W - 64) / len(T)
    defs = "<defs>"
    cups = ""
    for k, (name, v, th, unit) in enumerate(T):
        r = next((ranks[i] for i, t in enumerate(th) if v >= t), "B")
        hi, mid, lo = metal[r[0]]
        cx = 32 + w * k + w / 2
        defs += (f'<linearGradient id="m{k}" x1="0" x2="1"><stop offset="0" stop-color="{lo}"/><stop offset=".25" stop-color="{mid}"/>'
                 f'<stop offset=".42" stop-color="{hi}"/><stop offset=".6" stop-color="{mid}"/><stop offset="1" stop-color="{lo}"/>'
                 f'<animateTransform attributeName="gradientTransform" type="translate" values="-.25 0;.25 0;-.25 0" dur="5s" begin="{k * .3:.1f}s" repeatCount="indefinite"/></linearGradient>')
        cups += (f'<g class="rise" style="animation-delay:{.15 + k * .08:.2f}s">'
                 f'<path d="M{cx - 40:.0f} 120c-22 0 -24 34 6 40M{cx + 40:.0f} 120c22 0 24 34 -6 40" stroke="url(#m{k})" stroke-width="6" fill="none" stroke-linecap="round"/>'
                 f'<path d="M{cx - 40:.0f} 112h80c0 46 -16 70 -40 76c-24 -6 -40 -30 -40 -76z" fill="url(#m{k})"/>'
                 f'<ellipse cx="{cx:.0f}" cy="112" rx="40" ry="9" fill="{hi}"/><ellipse cx="{cx:.0f}" cy="113" rx="33" ry="6" fill="{lo}"/>'
                 f'<path d="M{cx - 6:.0f} 186h12l4 26h-20z" fill="url(#m{k})"/>'
                 f'<ellipse cx="{cx:.0f}" cy="214" rx="24" ry="6" fill="url(#m{k})"/>'
                 f'<text x="{cx:.0f}" y="152" text-anchor="middle" class="b" font-weight="800" font-size="{15 if len(r) > 2 else 19}" fill="{lo}">{r}</text>'
                 f'<path d="M{cx - 60:.0f} 232h120v52h-120z" fill="{BG2}"/><path d="M{cx - 60:.0f} 232l14 -12h120l-14 12z" fill="#26211C"/>'
                 f'<path d="M{cx + 60:.0f} 232l14 -12v52l-14 12z" fill="#100D0B"/>'
                 f'<text x="{cx:.0f}" y="254" text-anchor="middle" class="b" font-weight="700" font-size="15" fill="{CREAM}">{name}</text>'
                 f'<text x="{cx:.0f}" y="274" text-anchor="middle" class="m" font-size="13" fill="{mid}">{v:,}{unit}</text></g>')
    body += defs + "</defs>" + cups
    write("08-trophies.svg", svg_doc(W, H, body))


# ─────────── 09 · ACHIEVEMENTS ───────────
ACHIEVEMENTS = ["Pull Shark", "Pair Extraordinaire", "Quickdraw", "YOLO"]  # public on github.com/matiasmorenog


def achievements():
    W, H = 1280, 300
    body = card(W, H, "GitHub Achievements", f"{len(ACHIEVEMENTS)} UNLOCKED")
    n = len(ACHIEVEMENTS)
    for i, name in enumerate(ACHIEVEMENTS):
        cx = W * (i + .5) / n
        cy = 160
        col = ACCENTS[i % 4]
        if name == "Pull Shark":
            g = f'<path d="M{cx - 22} {cy + 8}Q{cx - 4} {cy - 6} {cx + 4} {cy - 22}Q{cx + 8} {cy - 2} {cx + 22} {cy + 8}Z" fill="{col}"/><path d="M{cx - 26} {cy + 16}q7 -6 13 0t13 0t13 0t13 0" stroke="{col}" stroke-width="2.6"/>'
        elif name == "YOLO":
            g = f'<path d="M{cx + 5} {cy - 26}L{cx - 13} {cy + 4}H{cx}L{cx - 6} {cy + 26}L{cx + 14} {cy - 5}H{cx + 1}Z" fill="{col}"/>'
        elif name == "Quickdraw":
            g = f'<circle cx="{cx}" cy="{cy}" r="15" stroke="{col}" stroke-width="2.6"/><circle cx="{cx}" cy="{cy}" r="4" fill="{col}"/><path d="M{cx} {cy - 28}V{cy - 12}M{cx} {cy + 12}V{cy + 28}M{cx - 28} {cy}H{cx - 12}M{cx + 12} {cy}H{cx + 28}" stroke="{col}" stroke-width="2.6"/>'
        else:
            g = f'<circle cx="{cx - 9}" cy="{cy}" r="15" stroke="{col}" stroke-width="2.6"/><circle cx="{cx + 9}" cy="{cy}" r="15" fill="{col}" fill-opacity=".85"/>'
        body += (f'<g class="pop" style="animation-delay:{.2 + i * .12:.2f}s"><circle cx="{cx}" cy="{cy}" r="52" fill="{BG2}" stroke="{LINE}"/>'
                 f'<circle cx="{cx}" cy="{cy}" r="52" stroke="{col}" stroke-opacity=".35" stroke-dasharray="4 6"/>{g}</g>'
                 f'<text x="{cx}" y="{cy + 86}" text-anchor="middle" class="b" font-weight="700" font-size="17" fill="{CREAM}">{name}</text>')
    write("09-achievements.svg", svg_doc(W, H, body))


# ─────────── 10 · EXPERIENCE (replaces competitive programming) ───────────
EXPERIENCE = [
    ("2025 – Present", "Independent Software Engineer", "Freelance & own projects · Rocha Cotizador, Nexus Web Store", CORAL),
    ("2022 – 2025", "Frontend Developer · INE", "React, Vue.js, TypeScript · learning platform, 150,000+ users", SAND),
    ("2021 – 2022", "Genetrics · Santander", "React & Material UI healthcare apps · SQL stored procedures", OLIVE),
    ("2015 – 2021", "Full-Stack Developer · Envone", "Vue.js, Node.js, PostgreSQL · industrial B2B platform", BLUSH),
]


def experience():
    W, H = 1280, 300
    body = card(W, H, "Experience", "10+ YEARS · PRODUCTION WEB APPS")
    cw = (W - 64 - 3 * 18) / 4
    for i, (years, title, desc, col) in enumerate(EXPERIENCE):
        x = 32 + i * (cw + 18)
        words, lines, cur = desc.split(), [], ""
        for wd in words:
            if len((cur + " " + wd).strip()) > 34:
                lines.append(cur.strip()); cur = wd
            else:
                cur += " " + wd
        lines.append(cur.strip())
        body += (f'<g class="rise" style="animation-delay:{.15 + i * .1:.2f}s"><rect x="{x:.0f}" y="80" width="{cw:.0f}" height="190" rx="18" fill="{col}"/>'
                 f'<text x="{x + 22:.0f}" y="118" class="m" font-size="14" fill="{INK}" opacity=".75">{esc(years)}</text>')
        tl, cur = [], ""
        for wd in title.split():
            if len((cur + " " + wd).strip()) > 22:
                tl.append(cur.strip()); cur = wd
            else:
                cur += " " + wd
        tl.append(cur.strip())
        for k, l in enumerate(tl):
            body += f'<text x="{x + 22:.0f}" y="{150 + k * 28}" class="b" font-weight="800" font-size="23" fill="{INK}">{esc(l)}</text>'
        y0 = 150 + len(tl) * 28 + 14
        for k, l in enumerate(lines[:3]):
            body += f'<text x="{x + 22:.0f}" y="{y0 + k * 22}" class="b" font-weight="500" font-size="15" fill="{INK}" opacity=".8">{esc(l)}</text>'
        body += "</g>"
    write("10-experience.svg", svg_doc(W, H, body))


# ─────────── 11 · PROJECT CARDS ───────────
PROJECTS = [
    ("Nexus Web Store", "Multi-tenant e-commerce SaaS in production: storefront, checkout and merchant admin, with Mercado Pago and Stripe.", "TypeScript", ["nextdotjs", "postgresql", "prisma", "vercel"], CORAL),
    ("Rocha Cotizador", "Production B2B ordering and quotation platform for a multi-location bakery, replacing WhatsApp and Excel.", "TypeScript", ["nextdotjs", "postgresql", "prisma"], SAND),
    ("Snatch Coach", "Training app with on-device pose estimation, built with Expo.", "TypeScript", ["expo", "react", "typescript"], OLIVE),
    ("mmoreno-hub", "App to automate and track job applications.", "JavaScript", ["javascript", "react"], BLUSH),
    ("mmoreno-ui", "Component library with Storybook.", "", ["storybook", "react", "typescript"], "#C9A27A"),
    ("Portfolio", "Personal portfolio, in Spanish and English versions.", "", ["nextdotjs", "typescript", "tailwindcss"], "#D98C6A"),
]


def projects():
    for i, (name, desc, lang, ics, col) in enumerate(PROJECTS):
        W, H = 630, 230
        words, lines, cur = desc.split(), [], ""
        for wd in words:
            if len((cur + " " + wd).strip()) > 62:
                lines.append(cur.strip()); cur = wd
            else:
                cur += " " + wd
        lines.append(cur.strip())
        body = (f'<defs><linearGradient id="rg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{shade(col, 1.15)}"/><stop offset="1" stop-color="{col}"/></linearGradient>'
                f'<clipPath id="rc"><rect width="{W}" height="{H}" rx="20"/></clipPath>'
                f'<linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".35"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>'
                f'<rect width="{W}" height="{H}" rx="20" fill="url(#rg)"/>'
                f'<g clip-path="url(#rc)"><circle cx="{W - 40}" cy="-10" r="120" fill="#fff" opacity=".12"/>'
                f'<rect width="{W * .4:.0f}" height="{H}" fill="url(#sh)" class="shine" style="animation-delay:{i * .9:.1f}s"/></g>'
                f'<path d="M34 34h14a3 3 0 0 1 3 3v19h-15a2 2 0 0 0 0 4h15M36 34v22" stroke="{INK}" stroke-width="2"/>'
                f'<text x="64" y="53" class="b" font-weight="800" font-size="24" fill="{INK}">{esc(name)}</text>'
                f'<circle cx="{W - 46}" cy="46" r="18" fill="{INK}"/><path d="M{W - 52} {52}l12 -12M{W - 49} 40h9v9" stroke="{col}" stroke-width="2.2"/>')
        for k, ln in enumerate(lines[:2]):
            body += f'<text x="34" y="{102 + k * 26}" class="b" font-weight="500" font-size="17" fill="{INK}" opacity=".82">{esc(ln)}</text>'
        if lang:
            body += (f'<rect x="28" y="{H - 58}" width="{len(lang) * 8 + 44}" height="30" rx="15" fill="{INK}"/>'
                     f'<circle cx="46" cy="{H - 43}" r="6" fill="#3178c6" /><text x="60" y="{H - 38.5}" class="m" font-size="13" fill="{CREAM}">{lang}</text>')
        x = W - 34 - len(ics) * 38 + 8
        for k, s in enumerate(ics):
            body += (f'<g class="pop" style="animation-delay:{.3 + k * .08:.2f}s"><rect x="{x}" y="{H - 62}" width="32" height="32" rx="9" fill="{INK}"/>'
                     f'{icon(s, x + 7, H - 55, 18, CREAM)}</g>')
            x += 38
        css = (".shine{animation:shine 5s ease-in-out infinite}@keyframes shine{0%{transform:translateX(-120%)}60%,100%{transform:translateX(320%)}}")
        write(f"11-project-{i + 1}.svg", svg_doc(W, H, body, css))


# ─────────── 12 · CONNECT + footer ───────────
LINKS = [("portfolio", "Portfolio"), ("linkedin", "LinkedIn"), ("github", "GitHub")]


def connect():
    for i, (slug, lab) in enumerate(LINKS):
        w, h = 220, 60
        if slug == "linkedin":
            ic = f'<rect x="18" y="18" width="24" height="24" rx="5" fill="#0A66C2"/><text x="30" y="36" text-anchor="middle" class="b" font-weight="700" font-size="14" fill="#fff">in</text>'
        elif slug == "github":
            ic = icon("github", 18, 18, 24, CREAM)
        else:
            ic = (f'<circle cx="30" cy="30" r="12" stroke="{CREAM}" stroke-width="2"/><ellipse cx="30" cy="30" rx="5" ry="12" stroke="{CREAM}" stroke-width="2"/>'
                  f'<path d="M18 30h24" stroke="{CREAM}" stroke-width="2"/>')
        body = (f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="14" fill="{BG}" stroke="{LINE}"/>{ic}'
                f'<text x="56" y="37" class="b" font-weight="700" font-size="17" fill="{CREAM}">{lab}</text>'
                f'<rect x="14" y="{h - 4}" width="{w - 28}" height="3" rx="1.5" fill="{ACCENTS[i]}" class="glow" style="animation-delay:{i * .3:.1f}s"/>')
        css = ".glow{animation:glow 2.1s ease-in-out infinite}@keyframes glow{0%,100%{opacity:.25}50%{opacity:1}}"
        write(f"12-link-{i + 1}-{slug}.svg", svg_doc(w, h, body, css, fonts=("b7",)))
    W, H = 1280, 120
    msg = "Thanks for stopping by — let’s build something great."
    sub = "Coding with Kuma"
    sw = len(sub) * 9.0
    body = card(W, H)
    body += (f'<clipPath id="ft"><rect x="300" y="26" width="680" height="44"/></clipPath>'
             f'<text x="{W / 2}" y="56" text-anchor="middle" class="m" font-size="20" fill="{CREAM}" clip-path="url(#ft)">{esc(msg)}</text>'
             f'<g><text x="{W / 2 - 14}" y="92" text-anchor="middle" class="m" font-size="15" fill="{TERRA}">{esc(sub)}</text>'
             f'{paw(W / 2 - 14 + sw / 2 + 8, 78, 18, TERRA)}</g>')
    css = ""
    write("12-footer.svg", svg_doc(W, H, body, css, fonts=("mo",)))


if __name__ == "__main__":
    print("rendering →", OUT)
    st = load_stats()
    print(f"  data: {st['source']} · contributions {st['total']} · current {st['current']} · longest {st['longest']}")
    av = load_avatar()
    header(st, av); about(av); stack(); stats_card(st); langs_card(st); streak_card(st); contrib(st)
    activity(st); trophies(st); achievements(); experience(); projects(); connect()
