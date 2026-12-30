"""Deck maison : le telephone affiche des touches, ce serveur les execute sur le PC.
Python 3.9+ sous Windows, aucune dependance. Touches et profils : config.json (relu a chaque changement).
"""
import ctypes, hmac, ipaddress, json, logging, os, queue, re, secrets, socket, struct, subprocess, sys, threading, time, webbrowser, zlib
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
WIN = os.name == "nt"
PORT = 8765
HOLD_TIMEOUT = 1.5      # une touche maintenue est relachee si le telephone ne repond plus
log = logging.getLogger("deck")

# ---------------------------------------------------------------- clavier
VK = {
    "space": 0x20, "enter": 0x0D, "escape": 0x1B, "tab": 0x09, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "shift": 0xA0, "ctrl": 0xA2, "alt": 0xA4, "rshift": 0xA1, "rctrl": 0xA3, "altgr": 0xA5, "win": 0x5B, "capslock": 0x14,
    "printscreen": 0x2C, "numdot": 0x6E, "numplus": 0x6B, "numminus": 0x6D,
    "oem_period": 0xBE, "oem_comma": 0xBC, "oem_2": 0xBF, "oem_3": 0xC0,
    "mute": 0xAD, "voldown": 0xAE, "volup": 0xAF, "next": 0xB0, "prev": 0xB1, "stop": 0xB2, "playpause": 0xB3,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 25)})
VK.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
EXTENDED = {0x2E, 0x2D, 0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22, 0xA3, 0xA5, 0x5B, 0x2C, *range(0xAD, 0xB4)}

U16, U32, I32, PTR = ctypes.c_uint16, ctypes.c_uint32, ctypes.c_int32, ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", U16), ("wScan", U16), ("dwFlags", U32), ("time", U32), ("dwExtraInfo", PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", I32), ("dy", I32), ("mouseData", U32), ("dwFlags", U32), ("time", U32), ("dwExtraInfo", PTR)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", U32), ("u", _U)]


if WIN:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.SendInput.argtypes = [U32, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = U32
    user32.MapVirtualKeyW.argtypes = [U32, U32]
    user32.MapVirtualKeyW.restype = U32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(U32)]
    kernel32.OpenProcess.argtypes = [U32, I32, U32]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, U32, ctypes.c_wchar_p, ctypes.POINTER(U32)]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    gdi32, advapi32, shell32 = ctypes.WinDLL("gdi32"), ctypes.WinDLL("advapi32"), ctypes.WinDLL("shell32")
    H = ctypes.c_void_p
    advapi32.OpenProcessToken.argtypes = [H, U32, ctypes.POINTER(H)]
    advapi32.GetTokenInformation.argtypes = [H, ctypes.c_int, H, U32, ctypes.POINTER(U32)]
    user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.FindWindowW.restype = H
    user32.SendMessageTimeoutW.argtypes = [H, U32, PTR, ctypes.c_ssize_t, U32, U32, ctypes.POINTER(PTR)]
    user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    user32.GetDC.argtypes, user32.GetDC.restype = [H], H
    user32.ReleaseDC.argtypes = [H, H]
    gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = [H], H
    gdi32.CreateCompatibleBitmap.argtypes, gdi32.CreateCompatibleBitmap.restype = [H, I32, I32], H
    gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [H, H], H
    gdi32.BitBlt.argtypes = [H, I32, I32, I32, I32, H, I32, I32, U32]
    gdi32.GetDIBits.argtypes = [H, H, U32, U32, H, H, U32]
    gdi32.DeleteObject.argtypes = gdi32.DeleteDC.argtypes = [H]
    shell32.SHGetKnownFolderPath.argtypes = [H, U32, H, ctypes.POINTER(H)]
    ctypes.windll.ole32.CoTaskMemFree.argtypes = [H]


def send_key(name, up):
    vk = VK[name]
    flags = (0x0002 if up else 0) | (0x0001 if vk in EXTENDED else 0)
    if not WIN:
        log.info("[simulation] %s %s", name, "relachee" if up else "enfoncee")
        return
    ev = INPUT(type=1)
    ev.ki = KEYBDINPUT(vk, user32.MapVirtualKeyW(vk, 0), flags, 0, 0)
    if user32.SendInput(1, ctypes.byref(ev), ctypes.sizeof(INPUT)) != 1:
        raise OSError("Windows a refuse la touche (fenetre lancee en administrateur ?)")


def keys_down(keys):
    for k in keys:
        send_key(k, False)


def keys_up(keys):
    for k in reversed(keys):
        send_key(k, True)


def foreground_exe():
    """Nom de l'exe au premier plan, en minuscules."""
    if not WIN:
        return os.environ.get("DECK_FAKE_EXE", "")
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = U32()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, 0, pid.value)
    if not h:
        return ""
    try:
        buf, n = ctypes.create_unicode_buffer(1024), U32(1024)
        ok = kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
        return buf.value.rsplit("\\", 1)[-1].lower() if ok else ""
    finally:
        kernel32.CloseHandle(h)


# ---------------------------------------------------------------- sans clavier
# Windows ignore les touches simulees quand la fenetre active tourne en administrateur (Genshin par ex.).
# Le son, la capture et le bureau passent alors par d'autres fonctions de Windows, sans rien envoyer au jeu.
APPCOMMAND = {"mute": 8, "voldown": 9, "volup": 10, "next": 11, "prev": 12, "stop": 13, "playpause": 14}


def keyboard_blocked():
    """Vrai si la fenetre active est plus privilegiee que ce serveur."""
    if not WIN or shell32.IsUserAnAdmin():
        return False
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid, token, up, n = U32(), H(), U32(), U32()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, 0, pid.value)
    if not h:
        return True
    try:
        if not advapi32.OpenProcessToken(h, 0x0008, ctypes.byref(token)):
            return True
        try:
            ok = advapi32.GetTokenInformation(token, 20, ctypes.byref(up), 4, ctypes.byref(n))
            return bool(ok and up.value)
        finally:
            kernel32.CloseHandle(token)
    finally:
        kernel32.CloseHandle(h)


def media_command(name):
    """Demande a la barre des taches de regler le son ou la lecture."""
    tray = user32.FindWindowW("Shell_TrayWnd", None)
    if not tray or not user32.SendMessageTimeoutW(tray, 0x0319, tray, APPCOMMAND[name] << 16, 2, 500, ctypes.byref(PTR())):
        raise OSError("Windows n'a pas repondu pour le son")


def screenshots_folder():
    guid = bytes.fromhex("84debdb794df8246a7d857a52620b86f")      # dossier Captures d'ecran
    out = H()
    if shell32.SHGetKnownFolderPath(guid, 0x8000, None, ctypes.byref(out)) == 0:
        path = Path(ctypes.wstring_at(out.value))
        ctypes.windll.ole32.CoTaskMemFree(out)
    else:
        path = Path.home() / "Pictures" / "Screenshots"
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_png(path, w, h, bgrx):
    rgb = bytearray(w * h * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgrx[2::4], bgrx[1::4], bgrx[0::4]
    rows = b"".join(b"\0" + rgb[i:i + w * 3] for i in range(0, len(rgb), w * 3))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))


def screenshot():
    x, y, w, h = (user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))     # tous les ecrans
    screen = user32.GetDC(None)
    mem = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(mem, bmp)
    try:
        ok = gdi32.BitBlt(mem, 0, 0, w, h, screen, x, y, 0x40CC0020)
        gdi32.SelectObject(mem, old)
        head = ctypes.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0), 64)
        buf = ctypes.create_string_buffer(w * h * 4)
        if not ok or gdi32.GetDIBits(mem, bmp, 0, h, buf, head, 0) != h:
            raise OSError("capture d'ecran impossible")
    finally:
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, screen)
    path = screenshots_folder() / time.strftime("Deck %Y-%m-%d %H%M%S.png")
    save_png(path, w, h, buf.raw)
    log.info("capture : %s", path)
    try:
        import winsound
        winsound.PlaySound(str(ROOT / "sons" / "declic.wav"), 0x20000 | 0x0001 | 0x0002)     # fichier, sans attendre
    except (ImportError, RuntimeError) as e:
        log.error("son : %s", e)
    return "Capture enregistrée"


def without_keyboard(keys):
    if len(keys) == 1 and keys[0] in APPCOMMAND:
        media_command(keys[0])
    elif keys == ["win", "printscreen"]:
        return screenshot()
    elif keys == ["win", "d"]:
        subprocess.Popen(["powershell", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).ToggleDesktop()"],
                         creationflags=0x08000000, close_fds=True)
    else:
        raise OSError("Windows bloque cette touche : le jeu au premier plan tourne en administrateur.")


# ---------------------------------------------------------------- configuration
class Config:
    def __init__(self, path):
        self.path, self.mtime, self.data, self.buttons = path, None, {"profils": []}, {}
        self.error = ""
        self.reload()

    def reload(self):
        """Relit le fichier s'il a change. Un fichier invalide laisse l'ancienne version en place."""
        try:
            m = self.path.stat().st_mtime_ns
            if m == self.mtime:
                return False
            self.mtime = m
            data = json.loads(self.path.read_text("utf-8-sig"))
            buttons = {}
            for p in data["profils"]:
                for s in p["sections"]:
                    for b in s["touches"]:
                        bid = f"{p['id']}/{b['id']}"
                        if bid in buttons:
                            raise ValueError(f"identifiant en double : {bid}")
                        if sum(k in b for k in ("clavier", "ouvrir", "verrouiller")) != 1:
                            raise ValueError(f"{bid} : il faut une seule action")
                        for k in b.get("clavier", []):
                            if k not in VK:
                                raise ValueError(f"{bid} : touche inconnue « {k} »")
                        buttons[bid] = b
            self.data, self.buttons, self.error = data, buttons, ""
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.error = f"config.json : {e}"
            log.error(self.error)
        return True

    def public(self):
        """Ce que voit le telephone : jamais les chemins ni les commandes."""
        return {"erreur": self.error, "profils": [{
            "id": p["id"], "nom": p["nom"],
            "sections": [{"nom": s.get("nom", ""), "touches": [{
                "id": f"{p['id']}/{b['id']}", "nom": b["nom"], "icone": b.get("icone", ""),
                "mode": "maintien" if b.get("maintien") else "repetition" if b.get("repetition") else "securite" if b.get("securite") else "appui",
                "delai": b["securite"] if type(b.get("securite")) is int else 450,
            } for b in s["touches"]]} for s in p["sections"]]} for p in self.data["profils"]]}

    def profile_for(self, exe):
        ps = self.data["profils"]
        for p in ps:
            if exe and exe in [a.lower() for a in p.get("applis", [])]:
                return p["id"]
        return ps[0]["id"] if ps else ""


# ---------------------------------------------------------------- execution
class Runner:
    def __init__(self):
        self.lock, self.held = threading.Lock(), {}
        self.keyboard = threading.Lock()

    def tap(self, b):
        if "clavier" in b:
            ms = min(int(b.get("duree_ms", 60)), 5000)
            with self.keyboard:
                if WIN and b["clavier"] == ["win", "printscreen"]:
                    return screenshot()       # toujours par le deck : on sait ainsi si l'image est bien enregistree
                if keyboard_blocked():
                    return without_keyboard(b["clavier"])
                try:
                    keys_down(b["clavier"])
                    time.sleep(ms / 1000)
                finally:
                    keys_up(b["clavier"])
        elif b.get("verrouiller"):
            if WIN:
                user32.LockWorkStation()
        else:
            target = b["ouvrir"]
            # %LOCALAPPDATA% etc. sont remplaces, sauf dans les adresses (steam://..., https://...)
            target = [x if "://" in x else os.path.expandvars(x) for x in target] if isinstance(target, list) \
                else target if "://" in target else os.path.expandvars(target)
            if not WIN:
                log.info("[simulation] ouvrir %s", target)
            elif isinstance(target, list):
                subprocess.Popen(target, close_fds=True)
            else:
                os.startfile(target)

    def hold(self, bid, b):
        with self.lock:
            new = bid not in self.held
            if new and keyboard_blocked():
                raise OSError("Windows bloque cette touche : le jeu au premier plan tourne en administrateur.")
            self.held[bid] = (time.monotonic(), b["clavier"])
            if new:
                keys_down(b["clavier"])

    def release(self, bid):
        with self.lock:
            h = self.held.pop(bid, None)
            if h:
                keys_up(h[1])

    def release_stale(self, limit=HOLD_TIMEOUT):
        now = time.monotonic()
        with self.lock:
            for bid in [k for k, (t, _) in self.held.items() if now - t > limit]:
                keys_up(self.held.pop(bid)[1])


# ---------------------------------------------------------------- diffusion aux telephones
class Hub:
    def __init__(self):
        self.lock, self.clients, self.active = threading.Lock(), set(), ""

    def join(self):
        q = queue.Queue(maxsize=50)
        with self.lock:
            self.clients.add(q)
        return q

    def leave(self, q):
        with self.lock:
            self.clients.discard(q)

    def send(self, msg):
        with self.lock:
            for q in self.clients:
                try:
                    q.put_nowait(msg)
                except queue.Full:
                    pass


def watcher(cfg, runner, hub):
    n = 0
    while True:
        try:
            runner.release_stale()
            n += 1
            if n % 5 == 0 and cfg.reload():
                hub.send({"type": "config"})
            prof = cfg.profile_for(foreground_exe())
            if prof != hub.active:
                hub.active = prof
                hub.send({"type": "profil", "id": prof})
        except Exception:
            log.exception("surveillance")
        time.sleep(0.25)


# ---------------------------------------------------------------- web
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
        ".png": "image/png", ".mp4": "video/mp4", ".json": "application/json"}


def lan_addresses():
    out = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))       # aucun paquet envoye : donne juste la carte utilisee
        out.append(s.getsockname()[0])
    except OSError:
        pass
    finally:
        s.close()
    try:
        out += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return [a for a in dict.fromkeys(out) if not a.startswith(("127.", "169.254."))]


def make_handler(cfg, runner, hub, token):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True
        timeout = 60

        def log_message(self, *a):
            pass

        def reply(self, code, body=b"", ctype="application/json", extra=()):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def client_ip(self):
            return ipaddress.ip_address(self.client_address[0])

        def authed(self):
            try:
                c = SimpleCookie(self.headers.get("Cookie", ""))
            except Exception:
                return False
            return "deck" in c and hmac.compare_digest(c["deck"].value.encode(), token.encode())

        def file(self, folder, name):
            p = ROOT / folder / name
            if not re.fullmatch(r"[\w-]+\.\w+", name) or p.suffix not in MIME or not p.is_file():
                return self.reply(404, {"erreur": "introuvable"})
            data = p.read_bytes()
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if m and int(m[1]) < len(data):
                a, b = int(m[1]), min(int(m[2] or len(data) - 1), len(data) - 1)
                return self.reply(206, data[a:b + 1], MIME[p.suffix], [("Content-Range", f"bytes {a}-{b}/{len(data)}")])
            self.reply(200, data, MIME[p.suffix])

        def do_GET(self):
            ip = self.client_ip()
            if not (ip.is_private or ip.is_loopback):
                return self.reply(403, {"erreur": "reseau local uniquement"})
            u = urlsplit(self.path)
            # Page du QR code : seulement depuis le PC lui-meme, sous son nom local
            if u.path in ("/pc", "/qrcode.js", "/pc.json"):
                host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
                if not ip.is_loopback or host not in ("localhost", "127.0.0.1"):
                    return self.reply(403, {"erreur": "a ouvrir sur le PC"})
                if u.path == "/pc":
                    return self.file("web", "pc.html")
                if u.path == "/qrcode.js":
                    return self.file("web", "qrcode.js")
                return self.reply(200, {"liens": [f"http://{a}:{PORT}/?k={token}" for a in lan_addresses()]})
            k = parse_qs(u.query).get("k", [""])[0]
            if u.path == "/" and k:
                if not hmac.compare_digest(k.encode(), token.encode()):
                    time.sleep(1)
                    return self.reply(403, "Lien invalide : rescanne le QR code affiché sur le PC.".encode(), "text/plain; charset=utf-8")
                return self.reply(303, b"", "text/plain", [("Location", "/"), (
                    "Set-Cookie", f"deck={token}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax")])
            if not self.authed():
                return self.reply(401, "Téléphone non associé : scanne le QR code affiché sur le PC.".encode(), "text/plain; charset=utf-8")
            if u.path == "/":
                return self.file("web", "index.html")
            if u.path == "/veille.mp4":
                return self.file("web", "veille.mp4")
            if u.path.startswith("/icones/"):
                return self.file("icones", u.path[8:])
            if u.path == "/api/config":
                return self.reply(200, cfg.public())
            if u.path == "/api/flux":
                return self.stream()
            self.reply(404, {"erreur": "introuvable"})

        def stream(self):
            q = hub.join()
            try:
                self.close_connection = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                msg = {"type": "profil", "id": hub.active}
                while True:
                    self.wfile.write(f"data: {json.dumps(msg)}\n\n".encode())
                    self.wfile.flush()
                    try:
                        msg = q.get(timeout=3)
                    except queue.Empty:
                        msg = {"type": "ping"}
            except OSError:
                pass
            finally:
                hub.leave(q)

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 < n <= 2000:
                self.close_connection = True
                return self.reply(400, {"erreur": "requete invalide"})
            raw = self.rfile.read(n)
            # L'en-tete maison empeche un autre site d'envoyer des touches a la place du telephone
            if not self.authed() or self.headers.get("X-Deck") != "1":
                return self.reply(401, {"erreur": "non associe"})
            if self.path != "/api/touche":
                return self.reply(404, {"erreur": "introuvable"})
            try:
                d = json.loads(raw)
                bid, phase, message = d["id"], d["phase"], None
                b = cfg.buttons.get(bid)
                if phase == "relache":
                    runner.release(bid)
                elif b is None:
                    return self.reply(404, {"erreur": "touche inconnue"})
                elif phase == "maintien" and b.get("maintien") and "clavier" in b:
                    runner.hold(bid, b)
                elif phase == "appui" and not b.get("maintien"):
                    message = runner.tap(b)
                else:
                    return self.reply(400, {"erreur": "requete invalide"})
                self.reply(200, {"ok": True, "message": message or ""})
            except (ValueError, KeyError, TypeError):
                self.reply(400, {"erreur": "requete invalide"})
            except OSError as e:
                log.error("%s : %s", bid, e)
                self.reply(500, {"erreur": str(e)})
    return H


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not WIN     # sous Windows, cette option laisserait deux serveurs sur le meme port

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            log.exception("requete")


def load_token():
    f = ROOT / "cle.txt"
    if f.is_file() and len(f.read_text().strip()) >= 20:
        return f.read_text().strip()
    t = secrets.token_urlsafe(24)
    f.write_text(t)
    return t


def main():
    quiet = "--discret" in sys.argv
    if WIN:
        try:
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))     # captures en pleine resolution
        except (AttributeError, OSError):
            pass
    handlers = [logging.FileHandler(ROOT / "deck.log", mode="w", encoding="utf-8")]
    if sys.stdout:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S", handlers=handlers)
    if not (ROOT / "config.json").exists():
        (ROOT / "config.json").write_bytes((ROOT / "config.exemple.json").read_bytes())
    cfg, runner, hub, token = Config(ROOT / "config.json"), Runner(), Hub(), load_token()
    page = f"http://localhost:{PORT}/pc"
    try:
        srv = Server(("0.0.0.0", PORT), make_handler(cfg, runner, hub, token))
    except OSError as e:
        log.error("Port %s indisponible, le deck tourne sans doute deja (%s)", PORT, e)
        if not quiet:
            webbrowser.open(page)
        return
    hub.active = cfg.profile_for(foreground_exe())
    threading.Thread(target=watcher, args=(cfg, runner, hub), daemon=True).start()
    log.info("Deck pret. QR code : %s  (Ctrl+C pour arreter)", page)
    if not quiet:
        webbrowser.open(page)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        runner.release_stale(-1)


if __name__ == "__main__":
    main()
