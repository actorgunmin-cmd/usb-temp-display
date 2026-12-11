"""PC monitor dashboard for AX206-protocol USB mini screens (e.g. QDtech "USB-Display", 1908:0102, 480x320).

- Mode "temp":   CPU/GPU temperature & load, RAM, SSD, clock (sensors from LibreHardwareMonitor, with fallbacks)
- Mode "window": mirror a window (the active one when the hotkey is pressed, or one matched by title)
- Mode "app":    open a web app/game in its own off-screen browser window and show it on the screen
- Mode "agents": list of running AI agents (Claude Code / Codex / Gemini) from FOUNDRY GOD's /api/state
- Mode "image":  show a static image

Global hotkeys (default Ctrl+Alt+<mode key>) switch modes; see config.json.
Run:  python temp_display.py          (forever, reconnects when the screen is unplugged)
      python temp_display.py --once   (print sensors, save preview.png, send one frame)
"""
import ctypes
import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request
from ctypes import wintypes
from datetime import datetime

import psutil
from PIL import Image, ImageDraw, ImageFont, ImageGrab

import fg_theme
from ax206 import AX206

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")
W, H = 480, 320

logging.basicConfig(filename=os.path.join(HERE, "temp_display.log"), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("temp_display")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # real pixel coordinates for window capture
except Exception:
    pass

# ---------------------------------------------------------------- config
DEFAULT_CONFIG = {
    "language": "ko",
    "hotkey": "ctrl+alt",
    "start_mode": "1",
    "backlight": 7,
    "sensor_url": "http://127.0.0.1:8085/data.json",
    "modes": {
        "1": {"type": "temp"},
        "2": {"type": "window", "title": ""},
    },
}


def load_config():
    if not os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, v)
    return cfg


CFG = load_config()

TEXT = {
    "ko": {"load": "부하", "nowin": "창을 찾을 수 없음", "minimized": "창이 최소화됨",
           "starting": "실행 중...", "capfail": "창 캡처 실패", "nolhm": "CPU 온도: LHM 꺼짐"},
    "en": {"load": "Load", "nowin": "Window not found", "minimized": "Window minimized",
           "starting": "Starting...", "capfail": "Capture failed", "nolhm": "CPU temp: LHM off"},
}
T = TEXT.get(CFG.get("language"), TEXT["en"])

# ---------------------------------------------------------------- fonts / colors
FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def font(size, bold=True, korean=False):
    names = []
    if korean:
        names += ["malgunbd.ttf"] if bold else ["malgun.ttf"]
    names += ["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(os.path.join(FONT_DIR, name), size)
        except OSError:
            continue
    return ImageFont.load_default()


KO = CFG.get("language") == "ko"
F_BIG, F_MID = font(64), font(30)
F_SMALL, F_TINY = font(19, korean=KO), font(15, bold=False, korean=KO)

BG, PANEL, FG, DIM = (10, 12, 18), (24, 28, 38), (235, 238, 245), (130, 138, 155)


def temp_color(t):
    if t is None:
        return DIM
    return (64, 200, 255) if t < 60 else (80, 220, 120) if t < 75 else (255, 190, 40) if t < 85 else (255, 70, 60)


def load_color(p):
    if p is None:
        return DIM
    return (80, 220, 120) if p < 60 else (255, 190, 40) if p < 85 else (255, 70, 60)


# ---------------------------------------------------------------- sensors
def _num(s):
    try:
        return float(str(s).split()[0].replace(",", "."))
    except (ValueError, IndexError):
        return None


def _walk(node):
    yield node
    for child in node.get("Children", []):
        yield from _walk(child)


CPU_TEMP_PRIORITY = {"CPU Package": 0, "Core (Tctl/Tdie)": 0, "Core Max": 1, "Core Average": 2}


def read_lhm():
    with urllib.request.urlopen(CFG["sensor_url"], timeout=1.5) as r:
        root = json.load(r)
    out, cpu_pri = {}, 9
    for node in _walk(root):
        sid = node.get("SensorId", "")
        if not sid:
            continue
        val, text, typ = _num(node.get("Value")), node.get("Text", ""), node.get("Type", "")
        if sid.startswith(("/intelcpu/", "/amdcpu/")):
            if typ == "Temperature" and text in CPU_TEMP_PRIORITY and CPU_TEMP_PRIORITY[text] < cpu_pri:
                out["cpu_t"], cpu_pri = val, CPU_TEMP_PRIORITY[text]
            elif typ == "Load" and text == "CPU Total":
                out["cpu_l"] = val
            elif typ == "Power" and text in ("CPU Package", "Package"):
                out["cpu_w"] = val
            elif typ == "Clock" and text.startswith(("Core #", "P-Core #", "E-Core #")) and val:
                out["cpu_mhz"] = max(out.get("cpu_mhz", 0), val)
        elif sid.startswith(("/gpu-nvidia/", "/gpu-amd/")):
            if typ == "Temperature" and text == "GPU Core":
                out["gpu_t"] = val
            elif typ == "Temperature" and text == "GPU Hot Spot":
                out["gpu_hot"] = val
            elif typ == "Load" and text == "GPU Core":
                out["gpu_l"] = val
            elif typ == "Power" and text in ("GPU Package", "GPU Power"):
                out["gpu_w"] = val
            elif typ == "SmallData" and text == "GPU Memory Used":
                out["vram_used"] = val
            elif typ == "SmallData" and text == "GPU Memory Total":
                out["vram_total"] = val
        elif typ == "Temperature" and sid.startswith(("/nvme/", "/hdd/", "/ssd/")) and "ssd_t" not in out:
            out["ssd_t"] = val
    return out


def read_nvsmi():
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu,power.draw,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3, creationflags=subprocess.CREATE_NO_WINDOW)
        t, l, w, mu, mt = [_num(x) for x in r.stdout.strip().splitlines()[0].split(",")]
        return {"gpu_t": t, "gpu_l": l, "gpu_w": w, "vram_used": mu, "vram_total": mt}
    except Exception:
        return {}


_nvsmi_cache = {"t": 0.0, "data": {}}


def read_sensors():
    try:
        data = read_lhm()
        data["src"] = "LHM"
    except Exception:
        data = {"src": "basic"}
    if data.get("gpu_t") is None:
        if time.time() - _nvsmi_cache["t"] > 2:
            _nvsmi_cache.update(t=time.time(), data=read_nvsmi())
        for k, v in _nvsmi_cache["data"].items():
            if data.get(k) is None:
                data[k] = v
    if data.get("cpu_l") is None:
        data["cpu_l"] = psutil.cpu_percent()
    vm = psutil.virtual_memory()
    data.update(ram_p=vm.percent, ram_used=vm.used / 2**30, ram_total=vm.total / 2**30)
    return data


# ---------------------------------------------------------------- temp dashboard
def fmt(v, unit="", nd=0):
    return "--" if v is None else f"{v:.{nd}f}{unit}"


def bar(d, x, y, w, h, frac, color):
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=(45, 50, 64))
    if frac:
        fw = max(h, int(w * max(0.0, min(1.0, frac))))
        d.rounded_rectangle([x, y, x + fw, y + h], radius=h // 2, fill=color)


def panel(d, x, y, w, h, title, temp, load, sub):
    d.rounded_rectangle([x, y, x + w, y + h], radius=14, fill=PANEL)
    d.text((x + 16, y + 10), title, font=F_SMALL, fill=DIM)
    tc = temp_color(temp)
    d.text((x + 14, y + 34), fmt(temp), font=F_BIG, fill=tc)
    d.text((x + 20 + d.textlength(fmt(temp), font=F_BIG), y + 46), "°C", font=F_MID, fill=tc)
    d.text((x + 16, y + 112), f"{T['load']} {fmt(load, '%')}", font=F_SMALL, fill=FG)
    bar(d, x + 16, y + 142, w - 32, 12, (load or 0) / 100, load_color(load))
    d.text((x + 16, y + 162), sub, font=F_TINY, fill=DIM)


def render_temp(s):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    pw = (W - 30) // 2
    ghz = (s.get("cpu_mhz") or 0) / 1000 or None
    cpu_sub = "  ".join(p for p in (fmt(s.get("cpu_w"), " W"), fmt(ghz, " GHz", 2)) if p[0] != "-")
    vram = ""
    if s.get("vram_used") and s.get("vram_total"):
        vram = f"VRAM {s['vram_used'] / 1024:.1f}/{s['vram_total'] / 1024:.0f}G"
    gpu_sub = "  ".join(p for p in (fmt(s.get("gpu_w"), " W"), vram) if p and p[0] != "-")
    panel(d, 10, 10, pw, 192, "CPU", s.get("cpu_t"), s.get("cpu_l"), cpu_sub)
    panel(d, 20 + pw, 10, pw, 192, "GPU", s.get("gpu_t"), s.get("gpu_l"), gpu_sub)

    y = 212
    d.rounded_rectangle([10, y, W - 10, y + 52], radius=14, fill=PANEL)
    d.text((24, y + 14), "RAM", font=F_SMALL, fill=DIM)
    bar(d, 80, y + 20, 230, 12, s["ram_p"] / 100, load_color(s["ram_p"]))
    d.text((322, y + 14), f"{s['ram_used']:.1f} / {s['ram_total']:.0f} GB", font=F_SMALL, fill=FG)

    d.text((14, y + 62), datetime.now().strftime("%H:%M:%S"), font=F_MID, fill=FG)
    extras = []
    if s.get("ssd_t") is not None:
        extras.append(f"SSD {s['ssd_t']:.0f}°C")
    if s.get("gpu_hot") is not None:
        extras.append(f"Hot {s['gpu_hot']:.0f}°C")
    if s.get("src") != "LHM":
        extras.append(T["nolhm"])
    t = "   ".join(extras)
    d.text((W - 14 - d.textlength(t, font=F_TINY), y + 74), t, font=F_TINY, fill=DIM)
    return im


# ---------------------------------------------------------------- window / app capture
def fit(img):
    """Letterbox img into W x H."""
    img = img.copy()
    img.thumbnail((W, H), Image.LANCZOS)
    out = Image.new("RGB", (W, H), (0, 0, 0))
    out.paste(img, ((W - img.width) // 2, (H - img.height) // 2))
    return out


def message_screen(text):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text(((W - d.textlength(text, font=F_SMALL)) // 2, H // 2 - 12), text, font=F_SMALL, fill=DIM)
    return im


def enum_windows(pred):
    hits = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and pred(hwnd):
            hits.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return hits


def window_title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def find_window(title_part):
    hits = enum_windows(lambda h: title_part.lower() in window_title(h).lower())
    return hits[0] if hits else None


def capture_window(hwnd):
    """Capture a window's client area even if covered or off-screen (PrintWindow, PW_RENDERFULLCONTENT)."""
    rc = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rc))
    w, h = rc.right, rc.bottom
    if w < 10 or h < 10:
        return None
    hdc = user32.GetDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mdc, bmp)
    try:
        user32.PrintWindow(hwnd, mdc, 3)  # PW_CLIENTONLY | PW_RENDERFULLCONTENT
        bmi = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mdc, bmp, 0, h, buf, bmi, 0)
        return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    finally:
        gdi32.SelectObject(mdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, hdc)


def render_window(state, mode):
    hwnd, title = state.hwnd, mode.get("title", "")
    if (not hwnd or not user32.IsWindow(hwnd)) and title:
        hwnd = state.hwnd = find_window(title)
    if not hwnd or not user32.IsWindow(hwnd):
        return message_screen(T["nowin"])
    if user32.IsIconic(hwnd):
        return message_screen(T["minimized"])
    img = capture_window(hwnd)
    if img is None:  # fall back to grabbing the screen area
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    return fit(img)


def find_browser():
    candidates = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
    ]
    return next((c for c in candidates if os.path.exists(c)), None)


APP_PROFILE = os.path.join(HERE, "app_profile")
_launch = {"app": 0.0, "srv": 0.0}


def _url_up(url):
    try:
        urllib.request.urlopen(url, timeout=1)
        return True
    except Exception:
        return False


def find_app_window():
    """The browser app window we launched, identified by our private profile directory."""
    def ours(hwnd):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            return APP_PROFILE.lower() in " ".join(psutil.Process(pid.value).cmdline()).lower()
        except Exception:
            return False
    hits = enum_windows(ours)
    return hits[0] if hits else None


def ensure_server(mode):
    url = mode.get("url", "")
    if mode.get("server_dir") and not _url_up(url) and time.time() - _launch["srv"] > 15:
        _launch["srv"] = time.time()
        subprocess.Popen(mode.get("server_cmd", ["node", "server.js"]), cwd=mode["server_dir"],
                         creationflags=subprocess.CREATE_NO_WINDOW)
        log.info("started app server in %s", mode["server_dir"])


def ensure_app(mode):
    url = mode["url"]
    ensure_server(mode)
    hwnd = find_app_window()
    if hwnd:
        return hwnd
    browser = mode.get("browser") or find_browser()
    if browser and time.time() - _launch["app"] > 15 and _url_up(url):
        _launch["app"] = time.time()
        w, h = mode.get("size", [960, 671])
        x, y = mode.get("pos", [-4000, 0])
        subprocess.Popen([browser, f"--app={url}", f"--user-data-dir={APP_PROFILE}",
                          f"--window-size={w},{h}", f"--window-position={x},{y}",
                          "--no-first-run", "--no-default-browser-check",
                          "--disable-features=CalculateNativeWinOcclusion",
                          "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                          "--disable-background-timer-throttling"])
        log.info("launched app window for %s", url)
    return None


def render_app(mode):
    hwnd = ensure_app(mode)
    if not hwnd:
        return message_screen(T["starting"])
    bar_h = round(mode.get("titlebar", 31) * user32.GetDpiForWindow(hwnd) / 96)  # app caption is drawn in-client
    img = None if user32.IsIconic(hwnd) else capture_window(hwnd)
    if img is None or img.height <= bar_h + 20:
        # minimized or shrunk (e.g. by Win+D or a display change): put it back off-screen at its size
        w, h = mode.get("size", [960, 671])
        x, y = mode.get("pos", [-4000, 0])
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
        user32.SetWindowPos(hwnd, 0, x, y, w, h, 0x0010 | 0x0004)  # SWP_NOACTIVATE | SWP_NOZORDER
        return message_screen(T["starting"])
    return fit(img.crop((0, bar_h, img.width, img.height)))


# ---------------------------------------------------------------- agents (FOUNDRY GOD /api/state)
_feed = {"data": None, "mode": None}


def agents_mode(cfg):
    """The config of the agents mode (falls back to an "app" mode that runs FOUNDRY GOD)."""
    modes = cfg["modes"].values()
    return (next((m for m in modes if m.get("type") == "agents"), None)
            or next((m for m in modes if m.get("type") == "app" and m.get("url")), None))


def agents_feed_thread(cfg):
    """Polls the agent list in the background so neither screen ever waits on the network."""
    mode = agents_mode(cfg)
    if not mode:
        return
    base = mode.get("url", "http://127.0.0.1:3377").rstrip("/")
    while True:
        try:
            with urllib.request.urlopen(base + "/api/state", timeout=2) as r:
                _feed["data"] = json.load(r)
        except Exception:
            _feed["data"] = None
            if _feed["mode"] == "agents":  # only start the server when the agents screen is wanted
                ensure_server(mode)
        time.sleep(mode.get("poll", 1.0))


def render_agents(mode):
    _feed["mode"] = "agents"
    if CFG.get("theme", "foundry") == "foundry":
        return fg_theme.render_agents(_feed["data"], mode.get("server_dir", ""), mode.get("rows", 5))
    return message_screen("theme: foundry only")


# ---------------------------------------------------------------- modes / hotkeys
class State:
    def __init__(self, mode):
        self.lock = threading.Lock()
        self.mode = mode
        self.hwnd = None


def hotkey_thread(cfg, state):
    mods = 0x4000  # MOD_NOREPEAT
    for part in cfg.get("hotkey", "ctrl+alt").lower().split("+"):
        mods |= {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}.get(part.strip(), 0)
    keys = {}
    for i, key in enumerate(cfg["modes"]):
        if user32.RegisterHotKey(None, i + 1, mods, ord(key.upper()[0])):
            keys[i + 1] = key
        else:
            log.warning("hotkey %s+%s is already used by another program", cfg.get("hotkey"), key)
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312 and msg.wParam in keys:  # WM_HOTKEY
            key = keys[msg.wParam]
            mode = cfg["modes"][key]
            with state.lock:
                state.mode = key
                if mode["type"] == "window":
                    title = mode.get("title", "")
                    state.hwnd = find_window(title) if title else user32.GetForegroundWindow()
            log.info("mode -> %s (%s)", key, mode["type"])


def render_mode(state, cfg):
    with state.lock:
        key = state.mode
    mode = cfg["modes"].get(key, {"type": "temp"})
    kind = mode["type"]
    if kind == "app":
        return render_app(mode), 0.0
    if kind == "window":
        return render_window(state, mode), 0.0  # as fast as USB allows (~2-3 fps)
    if kind == "agents":
        return render_agents(mode), mode.get("interval", 1.0)
    if kind == "image":
        return fit(Image.open(mode["path"]).convert("RGB")), 1.0
    _feed["mode"] = kind
    if CFG.get("theme", "foundry") == "foundry":
        return fg_theme.render_temp(read_sensors(), _feed["data"]), mode.get("interval", 1.0)
    return render_temp(read_sensors()), mode.get("interval", 1.0)


def main():
    state = State(str(CFG.get("start_mode", "1")))
    threading.Thread(target=hotkey_thread, args=(CFG, state), daemon=True).start()
    threading.Thread(target=agents_feed_thread, args=(CFG,), daemon=True).start()
    lcd = None
    while True:
        try:
            if lcd is None:
                lcd = AX206()
                lcd.set_backlight(CFG.get("backlight", 7))
                log.info("display connected %dx%d", lcd.width, lcd.height)
            t0 = time.time()
            frame, interval = render_mode(state, CFG)
            lcd.show(frame)
            time.sleep(max(0.02, interval - (time.time() - t0)))
        except KeyboardInterrupt:
            break
        except Exception as e:
            log.warning("display error: %s", e, exc_info=not isinstance(e, OSError))
            try:
                if lcd:
                    lcd.close()
            except Exception:
                pass
            lcd = None
            time.sleep(3)


if __name__ == "__main__":
    if "--once" in sys.argv:
        s = read_sensors()
        print(json.dumps(s, ensure_ascii=False, indent=1))
        img = render_temp(s)
        img.save(os.path.join(HERE, "preview.png"))
        try:
            AX206().show(img)
        except Exception as e:
            print("screen not available:", e)
    else:
        main()
