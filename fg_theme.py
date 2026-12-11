"""FOUNDRY GOD look for the 480x320 screen (modes "temp" and "agents").

Follows FOUNDRY GOD's design tokens (public/tokens.js in github.com/actorgunmin-cmd/foundry-god):
midnight-indigo base, 3px+ brass rims from the game's own 9-slice chassis art, provider colors only for
agent ownership (Claude orange, Codex emerald, Gemini violet), and state shown by icon + color + material
(🔥 working, ✨ clear, ❄️ idle, ⚠️ error) — never by a colored side bar. Assets and fonts in ./assets
come from that repo (MIT; fonts SIL OFL 1.1, license texts in assets/fonts).
"""
import math
import os
import re
import time
from datetime import datetime

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
W, H = 480, 320

# ---------------------------------------------------------------- tokens (subset of tokens.js)
C = {
    "base": (14, 19, 36), "surface1": (22, 30, 54), "surface2": (31, 42, 74), "surface3": (42, 56, 98),
    "brassHi": (255, 243, 196), "brass1": (246, 210, 122), "brass2": (217, 164, 65), "brass3": (168, 114, 42),
    "brassLo": (107, 69, 21), "enamelLo": (21, 28, 62),
    "claude": (255, 122, 61), "codex": (20, 227, 164), "gemini": (123, 108, 255), "hermes": (59, 130, 246),
    "working": (255, 106, 43), "workingHot": (255, 193, 77), "clear": (255, 213, 74), "clearHi": (255, 246, 201),
    "idle": (127, 216, 255), "idleDeep": (43, 127, 184), "error": (255, 59, 92),
    "textHi": (255, 248, 231), "text": (233, 237, 247), "textMuted": (163, 174, 203), "textDim": (109, 120, 153),
    "keyLight": (255, 233, 194),
}
PROVIDER = {"claude": ("claude", "logo-claude-3d"), "codex": ("codex", "logo-codex-3d"),
            "gemini": ("gemini", "logo-gemini-3d"), "hermes": ("hermes", "logo-hermes-3d")}
# agent state -> (token color, icon, Korean label) — same vocabulary as the game
STATE = {
    "working": ("working", "🔥", "작업 중"), "celebrating": ("clear", "✨", "미션 클리어"),
    "waiting": ("workingHot", "⏳", "응답 대기"), "error": ("error", "⚠️", "오류"),
    "ready": ("idle", "❄️", "대기"), "idle": ("idleDeep", "❄️", "휴면"),
}


# ---------------------------------------------------------------- fonts
def _font(name, size, weight=None):
    path = os.path.join(ASSETS, "fonts", name)
    try:
        f = ImageFont.truetype(path, size)
        if weight:
            f.set_variation_by_name(weight)
        return f
    except Exception:
        return ImageFont.truetype(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "malgunbd.ttf"), size)


def pret(size, weight="Bold"):
    return _font("PretendardVariable.ttf", size, weight)


def galmuri(size, bold=True):
    return _font("Galmuri11-Bold.ttf" if bold else "Galmuri11.ttf", size)


PIXEL = lambda size: _font("PressStart2P.ttf", size)  # noqa: E731
_EMOJI_PATH = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "seguiemj.ttf")
_emoji_cache = {}


def emoji_font(size):
    if size not in _emoji_cache:
        try:
            _emoji_cache[size] = ImageFont.truetype(_EMOJI_PATH, size)
        except OSError:
            _emoji_cache[size] = None
    return _emoji_cache[size]


F = {
    "brand": PIXEL(8), "page": galmuri(12), "clock": galmuri(12),
    "tileLabel": PIXEL(10), "tileSub": galmuri(12, bold=False),
    "big": pret(58, "Black"), "unit": pret(22, "ExtraBold"), "loadNum": pret(15, "Bold"),
    "row": pret(15, "Bold"), "rowSub": pret(12, "Medium"), "rowRight": galmuri(12),
    "chip": galmuri(12), "ram": pret(14, "Bold"), "foot": galmuri(12, bold=False),
}


# ---------------------------------------------------------------- images / drawing helpers
_img_cache = {}


def asset(name):
    if name not in _img_cache:
        try:
            _img_cache[name] = Image.open(os.path.join(ASSETS, "ui", name + ".png")).convert("RGBA")
        except OSError:
            _img_cache[name] = None
    return _img_cache[name]


_nine_cache = {}


def nine(name, w, h, src_corner, dst_corner):
    """Scale 9-slice chassis art to w x h, keeping its brass corners crisp."""
    key = (name, w, h, src_corner, dst_corner)
    if key in _nine_cache:
        return _nine_cache[key]
    src = asset(name)
    if src is None:
        return None
    sw, sh = src.size
    sc, dc = src_corner, dst_corner
    out = Image.new("RGBA", (w, h))
    xs = [(0, sc, 0, dc), (sc, sw - sc, dc, w - dc), (sw - sc, sw, w - dc, w)]
    ys = [(0, sc, 0, dc), (sc, sh - sc, dc, h - dc), (sh - sc, sh, h - dc, h)]
    for sx0, sx1, dx0, dx1 in xs:
        for sy0, sy1, dy0, dy1 in ys:
            if dx1 > dx0 and dy1 > dy0:
                out.paste(src.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.LANCZOS), (dx0, dy0))
    _nine_cache[key] = out
    return out


def logo(name, size):
    key = ("logo", name, size)
    if key not in _img_cache:
        src = asset(name)
        _img_cache[key] = src.resize((size, size), Image.LANCZOS) if src else None
    return _img_cache[key]


def background():
    if "bg" not in _img_cache:
        im = Image.new("RGB", (W, H), C["base"])
        px = im.load()
        for y in range(H):  # base -> surface1, with a warm key light from the top-centre
            t = y / H
            for x in range(W):
                dx, dy = (x - W / 2) / W, (y + 40) / H
                glow = max(0.0, 0.22 - (dx * dx + dy * dy) * 0.35)
                r, g, b = (int(C["base"][i] + (C["surface1"][i] - C["base"][i]) * t * 0.8
                               + C["keyLight"][i] * glow * 0.35) for i in range(3))
                px[x, y] = (min(r, 255), min(g, 255), min(b, 255))
        _img_cache["bg"] = im
    return _img_cache["bg"].copy()


def text_w(d, s, fnt):
    return d.textlength(s, font=fnt)


def glow_text(im, xy, s, fnt, color, radius=6, strength=1.0, anchor="la"):
    """Text with a soft colored bloom (the game's glow token, scaled for the small screen)."""
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, s, font=fnt, fill=color + (int(200 * strength),), anchor=anchor)
    im.paste(layer.filter(ImageFilter.GaussianBlur(radius)), (0, 0), layer.filter(ImageFilter.GaussianBlur(radius)))
    ImageDraw.Draw(im).text(xy, s, font=fnt, fill=color, anchor=anchor)


def emoji(im, xy, ch, size):
    f = emoji_font(size)
    if f is None:
        return 0
    ch = ch.replace("️", "")  # the variation selector only adds an empty advance here
    d = ImageDraw.Draw(im)
    d.text(xy, ch, font=f, embedded_color=True)
    return d.textlength(ch, font=f)


def clip(d, s, fnt, width):
    if text_w(d, s, fnt) <= width:
        return s
    while s and text_w(d, s + "…", fnt) > width:
        s = s[:-1]
    return s + "…"


def meter(im, x, y, w, h, frac, c_lo, c_hi):
    """Bar in the game's bar-chassis with a two-stop gradient fill and a top highlight."""
    track = nine("bar-chassis", w, h, 10, max(4, h // 2))
    if track:
        im.paste(track, (x, y), track)
    else:
        ImageDraw.Draw(im).rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=C["enamelLo"])
    frac = max(0.0, min(1.0, frac or 0.0))
    if frac <= 0:
        return
    pad = 3
    fw = max(h - 2 * pad, int((w - 2 * pad) * frac))
    grad = Image.new("RGBA", (fw, h - 2 * pad))
    gd = ImageDraw.Draw(grad)
    for i in range(fw):
        t = i / max(1, fw - 1)
        gd.line([(i, 0), (i, h)], fill=tuple(int(c_lo[k] + (c_hi[k] - c_lo[k]) * t) for k in range(3)) + (255,))
    gd.line([(0, 0), (fw, 0)], fill=(255, 255, 255, 90))
    mask = Image.new("L", grad.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, fw - 1, grad.height - 1], radius=grad.height // 2, fill=255)
    im.paste(grad, (x + pad, y + pad), mask)


def header(im, title, extra=""):
    plaque = nine("hud-plaque-9slice", W - 12, 34, 22, 12)
    if plaque:
        im.paste(plaque, (6, 4), plaque)
    em = asset("foundry-god-emblem")
    if em:
        e = em.resize((20, 23), Image.LANCZOS)
        im.paste(e, (16, 9), e)
    d = ImageDraw.Draw(im)
    d.text((42, 16), "FOUNDRY GOD", font=F["brand"], fill=C["brass1"])
    d.text((42 + text_w(d, "FOUNDRY GOD", F["brand"]) + 8, 12), title, font=F["page"], fill=C["textHi"])
    clock = datetime.now().strftime("%H:%M:%S")
    cx = W - 18 - text_w(d, clock, F["clock"])
    d.text((cx, 12), clock, font=F["clock"], fill=C["brass1"])
    if extra:
        d.text((cx - 12 - text_w(d, extra, F["clock"]), 12), extra, font=F["clock"], fill=C["textMuted"])


# ---------------------------------------------------------------- shared agent feed
def agent_summary(data):
    agents = (data or {}).get("agents", [])
    counts = {}
    for a in agents:
        counts[a.get("state", "idle")] = counts.get(a.get("state", "idle"), 0) + 1
    return agents, counts


_missions = {"loaded": False, "map": {}}


def mission_names(server_dir):
    """Mission key -> (icon, label), read from the game's own missions.js so names always match it."""
    if not _missions["loaded"]:
        _missions["loaded"] = True
        try:
            src = open(os.path.join(server_dir, "public", "missions.js"), encoding="utf-8").read()
            for key, icon, label in re.findall(r"key:\s*'(\w+)',\s*icon:\s*'([^']+)',\s*label:\s*'([^']+)'", src):
                _missions["map"].setdefault(key, (icon, label.strip()))
        except Exception:
            pass
    return _missions["map"]


def ago(sec):
    sec = int(sec or 0)
    return f"{sec}초" if sec < 60 else f"{sec // 60}분" if sec < 3600 else f"{sec // 3600}시간" if sec < 86400 else f"{sec // 86400}일"


# ---------------------------------------------------------------- mode 1: forge core (temperatures)
def heat(t):
    """Temperature tier in the game's state vocabulary: frost / brass / flame / alarm."""
    if t is None:
        return C["textDim"], C["textDim"], "", "--"
    if t < 60:
        return C["idle"], C["idleDeep"], "❄️", "쾌적"
    if t < 75:
        return C["brass1"], C["brass3"], "⚙️", "가동"
    if t < 85:
        return C["workingHot"], C["working"], "🔥", "고열"
    return C["error"], C["working"], "⚠️", "과열"


def load_colors(p):
    if p is None or p < 60:
        return C["idleDeep"], C["idle"]
    if p < 85:
        return C["brass3"], C["workingHot"]
    return C["working"], C["error"]


def _fmt(v, unit="", nd=0):
    return "--" if v is None else f"{v:.{nd}f}{unit}"


def tile(im, x, y, w, h, label, temp, load, sub):
    fr = nine("stat-tile-9slice", w, h, 24, 16)
    if fr:
        im.paste(fr, (x, y), fr)
    d = ImageDraw.Draw(im)
    d.text((x + 16, y + 15), label, font=F["tileLabel"], fill=C["brass1"])
    col, _, icon, word = heat(temp)
    if icon:
        tw = text_w(d, word, F["chip"])
        d.text((x + w - 16 - tw, y + 13), word, font=F["chip"], fill=col)
        emoji(im, (x + w - 36 - tw, y + 11), icon, 15)
    num = _fmt(temp)
    glow_text(im, (x + 14, y + 30), num, F["big"], col, radius=7, strength=0.8)
    nx = x + 18 + text_w(d, num, F["big"])
    d.text((nx, y + 44), "°C", font=F["unit"], fill=col)
    lo, hi = load_colors(load)
    d.text((x + 16, y + 106), "부하", font=F["tileSub"], fill=C["textMuted"])
    lt = _fmt(load, "%")
    d.text((x + w - 16 - text_w(d, lt, F["loadNum"]), y + 103), lt, font=F["loadNum"], fill=C["textHi"])
    meter(im, x + 14, y + 124, w - 28, 16, (load or 0) / 100, lo, hi)
    d.text((x + 16, y + 148), sub, font=F["tileSub"], fill=C["textMuted"])


def render_temp(s, agents_data=None):
    im = background()
    header(im, "코어 용광로")
    pw = (W - 18) // 2
    ghz = (s.get("cpu_mhz") or 0) / 1000 or None
    cpu_sub = "  ".join(p for p in (_fmt(s.get("cpu_w"), "W"), _fmt(ghz, "GHz", 2)) if p[0] != "-")
    vram = ""
    if s.get("vram_used") and s.get("vram_total"):
        vram = f"VRAM {s['vram_used'] / 1024:.1f}/{s['vram_total'] / 1024:.0f}G"
    gpu_sub = "  ".join(p for p in (_fmt(s.get("gpu_w"), "W"), vram) if p and p[0] != "-")
    tile(im, 6, 42, pw, 172, "CPU", s.get("cpu_t"), s.get("cpu_l"), cpu_sub)
    tile(im, 12 + pw, 42, pw, 172, "GPU", s.get("gpu_t"), s.get("gpu_l"), gpu_sub)

    # RAM slot
    y = 218
    slot = nine("deck-slot", W - 12, 44, 26, 14)
    if slot:
        im.paste(slot, (6, y), slot)
    d = ImageDraw.Draw(im)
    d.text((22, y + 16), "RAM", font=F["tileLabel"], fill=C["brass1"])
    lo, hi = load_colors(s.get("ram_p"))
    meter(im, 70, y + 14, 250, 16, (s.get("ram_p") or 0) / 100, lo, hi)
    rt = f"{s['ram_used']:.1f} / {s['ram_total']:.0f} GB"
    d.text((W - 22 - text_w(d, rt, F["ram"]), y + 13), rt, font=F["ram"], fill=C["textHi"])

    # footer: the forge's agents + extra sensors
    y = 270
    foot = nine("deck-slot", W - 12, 44, 26, 14)
    if foot:
        im.paste(foot, (6, y), foot)
    x = 20
    agents, counts = agent_summary(agents_data)
    if agents_data:
        for st in ("working", "celebrating", "ready"):
            n = counts.get(st, 0) + (counts.get("idle", 0) if st == "ready" else 0)
            tok, icon, word = STATE[st]
            x += emoji(im, (x, y + 13), icon, 14) + 4
            label = f"{word} {n}"
            d.text((x, y + 14), label, font=F["chip"], fill=C[tok] if n else C["textDim"])
            x += text_w(d, label, F["chip"]) + 12
    else:
        d.text((x, y + 14), "에이전트 피드 연결 대기", font=F["foot"], fill=C["textDim"])
    extras = []
    if s.get("ssd_t") is not None:
        extras.append(f"SSD {s['ssd_t']:.0f}°")
    if s.get("gpu_hot") is not None:
        extras.append(f"HOT {s['gpu_hot']:.0f}°")
    if s.get("src") != "LHM":
        extras.append("LHM 꺼짐")
    t = "  ".join(extras)
    d.text((W - 20 - text_w(d, t, F["foot"]), y + 14), t, font=F["foot"], fill=C["textMuted"])
    return im


# ---------------------------------------------------------------- mode 3: agent control tower
RANK = {"working": 0, "waiting": 1, "error": 1, "celebrating": 2}


def render_agents(data, server_dir="", rows=5):
    im = background()
    n = len((data or {}).get("agents", []))
    header(im, "에이전트 관제탑", f"{min(n, rows)}/{n}" if n > rows else "")
    d = ImageDraw.Draw(im)
    if not data:
        msg = "FOUNDRY GOD 서버 기동 중…"
        d.text(((W - text_w(d, msg, F["row"])) / 2, H / 2 - 10), msg, font=F["row"], fill=C["textMuted"])
        return im
    agents, counts = agent_summary(data)
    agents = sorted(agents, key=lambda a: (RANK.get(a.get("state"), 3), a.get("ageSec") or 0))
    missions = mission_names(server_dir)
    pulse = 0.5 + 0.5 * math.sin(time.time() * 2.2)

    top, gap = 42, 3
    row_h = (H - top - 4 - gap * (rows - 1)) // rows
    for i, a in enumerate(agents[:rows]):
        y = top + i * (row_h + gap)
        st = a.get("state", "idle")
        tok, icon, word = STATE.get(st, STATE["idle"])
        col = C[tok]
        busy = st in ("working", "waiting", "celebrating")
        slot = nine("deck-slot-active" if busy else "deck-slot", W - 12, row_h, 26, 14)
        if slot:
            im.paste(slot, (6, y), slot)
        if st == "working":  # ember glow inside the active slot
            ember = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(ember).rounded_rectangle([14, y + 6, W - 14, y + row_h - 6], radius=8,
                                                    fill=C["working"] + (int(26 + 30 * pulse),))
            im.paste(ember.filter(ImageFilter.GaussianBlur(6)), (0, 0), ember.filter(ImageFilter.GaussianBlur(6)))
        d = ImageDraw.Draw(im)

        pkey, lname = PROVIDER.get(a.get("provider"), PROVIDER["gemini"])
        lg = logo(lname, row_h - 20)
        if lg:
            im.paste(lg, (18, y + 10), lg)
        tx = 18 + row_h - 12

        right = ago(a.get("ageSec"))
        rw = text_w(d, right, F["rowRight"])
        d.text((W - 22 - rw, y + 9), right, font=F["rowRight"], fill=col if busy else C["textDim"])
        title = clip(d, a.get("title") or a.get("id", ""), F["row"], W - 34 - rw - tx)
        d.text((tx, y + 7), title, font=F["row"], fill=C["textHi"] if busy else C["text"])

        sx, sy = tx, y + row_h - 22
        sx += emoji(im, (sx, sy - 1), icon, 13) + 3
        d.text((sx, sy), word, font=F["rowSub"], fill=col)
        sx += text_w(d, word, F["rowSub"]) + 8
        m = missions.get(a.get("mission") or "")
        act = a.get("activity") or {}
        detail = act.get("detail") if busy else ""
        sub_n = a.get("activeSubagentCount") or 0
        parts = [p for p in ((m[1] if m else ""), detail or act.get("label", ""),
                             f"서브에이전트 {sub_n}" if sub_n else "") if p]
        if m:
            sx += emoji(im, (sx, sy - 1), m[0], 13) + 3
        d.text((sx, sy), clip(d, " · ".join(parts), F["rowSub"], W - 22 - sx), font=F["rowSub"],
               fill=C["textMuted"] if busy else C["textDim"])
    if not agents:
        msg = "군도가 고요합니다 — 작업 중인 에이전트 없음"
        d.text(((W - text_w(d, msg, F["row"])) / 2, H / 2 - 10), msg, font=F["row"], fill=C["textMuted"])
    return im
