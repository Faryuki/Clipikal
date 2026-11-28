#!/usr/bin/env python3
"""
Clip Downloader - web lokal untuk mengunduh POTONGAN video YouTube.

Cara kerja: server kecil di komputermu (127.0.0.1) yang memanggil yt-dlp + ffmpeg.
Hanya butuh Python 3.8+ (tanpa pip install). yt-dlp dan ffmpeg dipasang terpisah.
"""
import base64
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORT = int(os.environ.get("CLIPPER_PORT", "8787"))
BASE = Path(__file__).resolve().parent
DL_DIR = Path(os.environ.get("CLIPPER_DIR", str(BASE / "downloads"))).resolve()
WM_DIR = Path(os.environ.get("CLIPPER_WM_DIR", str(BASE / "watermarks"))).resolve()
WM_EXT = {".png", ".jpg", ".jpeg", ".webp"}
MAX_LAYERS = 4
INDEX = BASE / "index.html"
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov"}
YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
            "youtu.be", "www.youtu.be"}
QUALITIES = {"best": None, "2160": 2160, "1440": 1440, "1080": 1080, "720": 720, "480": 480}
BROWSERS = {"chrome", "edge", "firefox", "brave", "opera", "vivaldi"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

JOBS = {}
JOB_ORDER = []
JOBS_LOCK = threading.Lock()
RUN_LOCK = threading.Lock()  # unduhan dijalankan satu per satu

HINTS = [
    (r"sign in to confirm|not a bot|cookies", "YouTube meminta verifikasi login. Pilih browser di kolom 'Cookies browser' (yang sudah login YouTube), lalu coba lagi."),
    (r"ffmpeg.*(not found|not installed)|ffprobe and ffmpeg", "ffmpeg tidak ditemukan. Jalankan install_tools.bat, lalu tutup dan buka ulang aplikasi."),
    (r"http error 403|forbidden", "Akses ditolak (403). Perbarui yt-dlp dengan menjalankan update_ytdlp.bat, lalu coba lagi."),
    (r"requested format is not available", "Kualitas yang diminta tidak tersedia. Coba kualitas lebih rendah, atau tunggu YouTube selesai memproses video."),
    (r"live event will begin|premieres in|is upcoming", "Siaran belum dimulai atau belum selesai. Tunggu sampai selesai dan VOD-nya diproses."),
    (r"private video|members-only|join this channel", "Video privat atau khusus member. Coba pilih cookies browser dari akun yang punya akses."),
    (r"bad image|_mei|pyd|dll", "yt-dlp.exe rusak atau diblokir antivirus. Pakai versi pip: jalankan 'py -m pip install -U \"yt-dlp[default]\"' lalu buka ulang start.bat."),
    (r"javascript runtime|js runtime|n challenge|deno", "yt-dlp butuh JavaScript runtime untuk YouTube. Jalankan 'winget install DenoLand.Deno', tutup lalu buka ulang start.bat."),
    (r"video unavailable|has been removed", "Video tidak tersedia atau sudah dihapus."),
]


# ---------------------------------------------------------------- util waktu / url
def parse_ts(value):
    """'3:25:00', '25:00', '1500', '3:25:00.5' -> detik (float)."""
    s = str(value if value is not None else "").strip()
    if not s:
        raise ValueError("Waktu masih kosong.")
    parts = s.split(":")
    if len(parts) > 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
        raise ValueError("Format waktu salah: '%s'. Pakai jam:menit:detik, contoh 3:25:00." % s)
    secs = 0.0
    for p in parts:
        secs = secs * 60 + float(p)
    return secs


def fmt_ts(t):
    t = max(0.0, round(float(t), 2))
    whole = int(t)
    frac = round(t - whole, 2)
    text = "%02d:%02d:%02d" % (whole // 3600, whole % 3600 // 60, whole % 60)
    if frac:
        text += ".%02d" % int(round(frac * 100))
    return text


def fmt_tag(t):
    whole = int(max(0.0, t))
    return "%02d%02d%02d" % (whole // 3600, whole % 3600 // 60, whole % 60)


def clean_url(u):
    u = str(u or "").strip()
    p = urllib.parse.urlparse(u)
    if p.scheme not in ("http", "https") or (p.hostname or "").lower() not in YT_HOSTS:
        raise ValueError("Link harus dari YouTube (youtube.com atau youtu.be).")
    return u


# ---------------------------------------------------------------- dependensi
def ytdlp_cmd():
    """Utamakan yt-dlp versi pip (python -m yt_dlp); .exe hanya sebagai cadangan."""
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        pass
    exe = shutil.which("yt-dlp")
    return [exe] if exe else None


def run_quick(args, timeout=15):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def deps_status():
    cmd = ytdlp_cmd()
    ytdlp_ver, ytdlp_err = None, None
    if cmd:
        rc, out, err = run_quick(cmd + ["--version"], timeout=30)
        if rc == 0 and out:
            ytdlp_ver = out.splitlines()[0]
        else:
            ytdlp_err = (err or out or "yt-dlp gagal dijalankan")[:300]
    ff = shutil.which("ffmpeg")
    ff_ver = None
    if ff:
        rc, out, _ = run_quick([ff, "-version"])
        m = re.search(r"ffmpeg version (\S+)", out or "")
        ff_ver = m.group(1) if m else "terpasang"
    return {"ytdlp": ytdlp_ver, "ytdlp_error": ytdlp_err,
            "ytdlp_via": ("exe" if cmd and cmd[0] != sys.executable else "pip") if cmd else None,
            "ffmpeg": ff_ver, "dir": str(DL_DIR), "port": PORT}


def last_lines(text, n=6):
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    return "\n".join(lines[-n:])


def hint_for(text):
    low = (text or "").lower()
    for pattern, msg in HINTS:
        if re.search(pattern, low):
            return msg
    return None


def cookie_args(browser):
    b = str(browser or "").lower()
    return ["--cookies-from-browser", b] if b in BROWSERS else []


# ---------------------------------------------------------------- info video
def get_info(url, browser):
    cmd = ytdlp_cmd()
    if not cmd:
        raise RuntimeError("yt-dlp belum terpasang. Jalankan install_tools.bat.")
    url = clean_url(url)
    args = cmd + ["--no-playlist", "--skip-download", "--dump-single-json", "--no-warnings"]
    args += cookie_args(browser) + ["--", url]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=120,
                           encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Pengecekan terlalu lama (lebih dari 2 menit). Cek koneksi internet.")
    if r.returncode != 0:
        msg = last_lines(r.stderr)
        h = hint_for(msg)
        raise RuntimeError((h + "\n\n" if h else "") + msg)
    d = json.loads(r.stdout)
    heights = sorted({f.get("height") for f in d.get("formats", [])
                      if f.get("height") and f.get("vcodec") not in (None, "none")})
    return {
        "id": d.get("id"),
        "title": d.get("title"),
        "uploader": d.get("uploader") or d.get("channel"),
        "duration": d.get("duration"),
        "live_status": d.get("live_status"),
        "heights": heights,
        "max_height": heights[-1] if heights else None,
    }


# ---------------------------------------------------------------- unduh
def build_args(p):
    """Validasi input dan susun perintah yt-dlp. Mengembalikan (args, durasi_detik, label)."""
    cmd = ytdlp_cmd()
    if not cmd:
        raise ValueError("yt-dlp belum terpasang. Jalankan install_tools.bat.")
    url = clean_url(p.get("url"))
    s = parse_ts(p.get("start"))
    e = parse_ts(p.get("end"))
    try:
        mb = max(0.0, float(p.get("margin_before") or 0))
        ma = max(0.0, float(p.get("margin_after") or 0))
    except (TypeError, ValueError):
        raise ValueError("Margin harus berupa angka (detik).")
    s = max(0.0, s - mb)
    e = e + ma
    if e <= s:
        raise ValueError("Waktu selesai harus setelah waktu mulai.")
    if e - s > 7200:
        raise ValueError("Maksimal 2 jam per potongan.")

    q = str(p.get("quality") or "1080")
    if q not in QUALITIES:
        raise ValueError("Kualitas tidak dikenal.")
    compat = bool(p.get("compat", True))
    cap = QUALITIES[q]
    sort = "res:%d" % cap if cap else "res"
    if compat:
        sort += ",vcodec:h264,acodec:m4a"

    raw_name = str(p.get("name") or "")
    name = re.sub(r"[^\w\-. ()]", "", raw_name, flags=re.UNICODE).strip()[:80]
    base = name if name else "%(title).60s"
    tag = "%s-%s" % (fmt_tag(s), fmt_tag(e))
    outtmpl = "%s_%s.%%(ext)s" % (base, tag)

    args = cmd + [
        "--no-playlist", "--newline", "--no-warnings", "--windows-filenames",
        "--concurrent-fragments", "4",
        "--download-sections", "*%s-%s" % (fmt_ts(s), fmt_ts(e)),
        "-f", "bv*+ba/b", "-S", sort,
        "--merge-output-format", "mp4",
        "-P", str(DL_DIR), "-o", outtmpl,
    ]
    if p.get("precise", True):
        args.append("--force-keyframes-at-cuts")
    args += cookie_args(p.get("cookies"))
    args += ["--", url]
    label = "%s sampai %s" % (fmt_ts(s), fmt_ts(e))
    return args, e - s, label


def snapshot():
    out = {}
    for f in DL_DIR.iterdir():
        if f.is_file() and f.suffix.lower() in VIDEO_EXT:
            out[f.name] = f.stat().st_mtime_ns
    return out


def kill_tree(proc):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=NO_WINDOW)
        else:
            proc.terminate()
    except Exception:  # noqa: BLE001
        pass


def add_log(job, line):
    job["log"].append(line[:300])
    if len(job["log"]) > 400:
        del job["log"][:100]


def run_job(job, args, seg_secs):
    with RUN_LOCK:
        if job["status"] == "cancelled":
            return
        job["status"] = "running"
        job["message"] = "Memulai"
        before = snapshot()
        try:
            proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", bufsize=1, creationflags=NO_WINDOW)
        except Exception as exc:  # noqa: BLE001
            job["status"] = "error"
            job["error"] = "Gagal menjalankan yt-dlp: %s" % exc
            return
        job["proc"] = proc
        for raw in proc.stdout:
            line = raw.strip()
            if not line:
                continue
            add_log(job, line)
            m = re.search(r"\[download\]\s+([\d.]+)%", line)
            if m:
                job["percent"] = min(99.0, float(m.group(1)))
                job["message"] = "Mengunduh"
                continue
            m = re.search(r"time=(\d+):(\d\d):(\d\d(?:\.\d+)?)", line)
            if m and seg_secs:
                t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                job["percent"] = min(99.0, t / seg_secs * 100)
                job["message"] = "Memotong dan mengunduh"
                continue
            if "[Merger]" in line or "Merging" in line:
                job["message"] = "Menggabungkan audio dan video"
            elif line.startswith("[") or line.startswith("ERROR"):
                job["message"] = line[:120]
        rc = proc.wait()
        job["proc"] = None
        if job["status"] == "cancelled":
            job["message"] = "Dibatalkan"
            return
        if rc == 0:
            changed = [(m, n) for n, m in snapshot().items() if before.get(n) != m]
            job["file"] = max(changed)[1] if changed else None
            job["status"] = "done"
            job["percent"] = 100.0
            job["message"] = "Selesai"
        else:
            tail = last_lines("\n".join(job["log"]), 8)
            job["status"] = "error"
            job["error"] = tail or "yt-dlp berhenti dengan kode %s" % rc
            job["hint"] = hint_for("\n".join(job["log"]))
            job["message"] = "Gagal"


def queue_job(args, seg_secs, label, url=None):
    DL_DIR.mkdir(parents=True, exist_ok=True)
    job = {
        "id": uuid.uuid4().hex[:8], "status": "queued", "percent": 0.0,
        "message": "Mengantri", "log": [], "file": None, "error": None, "hint": None,
        "created": time.time(), "label": label, "url": url, "proc": None,
    }
    with JOBS_LOCK:
        JOBS[job["id"]] = job
        JOB_ORDER.insert(0, job["id"])
        del JOB_ORDER[30:]
    threading.Thread(target=run_job, args=(job, args, seg_secs), daemon=True).start()
    return job["id"]


def start_job(p):
    args, seg_secs, label = build_args(p)
    return queue_job(args, seg_secs, label, p.get("url"))


# ---------------------------------------------------------------- layout 9:16 dua layar
def _even(n):
    return int(n) // 2 * 2


def fit_crop(b, panel_h, sw, sh):
    """Kotak crop (px sumber) disesuaikan agar rasionya persis sama dengan panel 1080 x panel_h."""
    try:
        x = int(round(float(b["x"])))
        y = int(round(float(b["y"])))
        w = int(round(float(b["w"])))
    except (KeyError, TypeError, ValueError):
        raise ValueError("Koordinat kotak crop tidak valid.")
    x = min(max(0, x), sw - 32)
    y = min(max(0, y), sh - 32)
    w = max(32, min(w, sw - x))
    h = w * panel_h / 1080.0
    if y + h > sh:
        h = sh - y
        w = h * 1080.0 / panel_h
    w, h = max(32, _even(w)), max(32, _even(h))
    x, y = _even(x), _even(y)
    w = min(w, _even(sw - x))
    h = min(h, _even(sh - y))
    return x, y, w, h


def build_compose_args(p):
    ff = shutil.which("ffmpeg")
    if not ff:
        raise ValueError("ffmpeg belum terpasang. Jalankan install_tools.bat.")
    src = safe_file(str(p.get("name") or ""))
    if not src:
        raise ValueError("File sumber tidak ditemukan di folder downloads.")
    try:
        sw, sh = int(p.get("src_w") or 0), int(p.get("src_h") or 0)
        hf, hg = int(p.get("h_face")), int(p.get("h_game"))
        crf = int(p.get("crf") or 18)
        duration = float(p.get("duration") or 0)
    except (TypeError, ValueError):
        raise ValueError("Pengaturan layout tidak valid.")
    if not (64 <= sw <= 8192 and 64 <= sh <= 8192):
        raise ValueError("Ukuran video sumber tidak valid.")
    if not (200 <= hf <= 1400 and 200 <= hg <= 1400) or hf + hg > 1920:
        raise ValueError("Tinggi facecam + gameplay harus 200-1400 px dan totalnya tidak lebih dari 1920 px.")
    crf = min(28, max(14, crf))
    duration = max(0.0, min(duration, 7200.0))
    fx, fy, fw, fh = fit_crop(p.get("face") or {}, hf, sw, sh)
    gx, gy, gw, gh = fit_crop(p.get("game") or {}, hg, sw, sh)

    if p.get("bg", "blur") == "black":
        bg = "[s3]scale=1080:1920,drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill[bg];"
    else:
        bg = ("[s3]crop=%d:%d:%d:%d,scale=1080:1920:force_original_aspect_ratio=increase,"
              "crop=1080:1920,scale=270:480,boxblur=6:2,scale=1080:1920,eq=brightness=-0.06[bg];"
              % (gw, gh, gx, gy))
    layers = parse_layers(p.get("wm"))
    graph = (
        "[0:v]split=3[s1][s2][s3];"
        "[s1]crop=%d:%d:%d:%d,scale=1080:%d:flags=lanczos[face];"
        "[s2]crop=%d:%d:%d:%d,scale=1080:%d:flags=lanczos[game];"
        "%s"
        "[bg][face]overlay=0:0[t];[t][game]overlay=0:%d[c0];"
    ) % (fw, fh, fx, fy, hf, gw, gh, gx, gy, hg, bg, hf)
    for i, (_f, w, x, y, op) in enumerate(layers, start=1):
        graph += ("[%d:v]format=rgba,scale=%d:-1,colorchannelmixer=aa=%.2f[w%d];"
                  "[c%d][w%d]overlay=%d:%d[c%d];") % (i, w, op, i, i - 1, i, x, y, i)
    graph += "[c%d]format=yuv420p[out]" % len(layers)

    stem = re.sub(r"[^\w\-. ()]", "", src.stem, flags=re.UNICODE).strip()[:80] or "clip"
    out = DL_DIR / ("%s_9x16.mp4" % stem)
    n = 2
    while out.exists():
        out = DL_DIR / ("%s_9x16_%d.mp4" % (stem, n))
        n += 1
    args = [ff, "-y", "-hide_banner", "-loglevel", "error", "-stats", "-i", str(src)]
    for lf, *_rest in layers:
        args += ["-i", str(lf)]
    args += ["-filter_complex", graph, "-map", "[out]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    label = "Layout 9:16: %s" % src.name
    if layers:
        label += " (+%d watermark)" % len(layers)
    return args, duration, label


def start_compose(p):
    args, seg, label = build_compose_args(p)
    return queue_job(args, seg, label)


def public_job(j):
    out = {k: v for k, v in j.items() if k != "proc"}
    out["log"] = j["log"][-12:]
    return out


def cancel_job(job_id):
    j = JOBS.get(job_id)
    if not j:
        raise ValueError("Unduhan tidak ditemukan.")
    if j["status"] in ("queued", "running"):
        j["status"] = "cancelled"
        j["message"] = "Dibatalkan"
        if j.get("proc"):
            kill_tree(j["proc"])


# ---------------------------------------------------------------- file
def list_files():
    DL_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for f in DL_DIR.iterdir():
        if f.is_file() and f.suffix.lower() in VIDEO_EXT:
            st = f.stat()
            items.append({"name": f.name, "size": st.st_size, "mtime": st.st_mtime})
    items.sort(key=lambda x: -x["mtime"])
    return items


def safe_file(name):
    p = (DL_DIR / name).resolve()
    if p.parent != DL_DIR or not p.is_file() or p.suffix.lower() not in VIDEO_EXT:
        return None
    return p


# ---------------------------------------------------------------- watermark
def sniff_ext(raw):
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if raw[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    return None


def save_watermark(name, data_url):
    m = re.match(r"data:image/(?:png|jpeg|webp);base64,(.+)$", str(data_url or ""), re.S)
    if not m:
        raise ValueError("Data gambar tidak valid.")
    try:
        raw = base64.b64decode(m.group(1), validate=True)
    except Exception:  # noqa: BLE001
        raise ValueError("Data gambar rusak.")
    if len(raw) > 6_000_000:
        raise ValueError("Gambar terlalu besar (maksimal 6 MB).")
    ext = sniff_ext(raw)
    if not ext:
        raise ValueError("Format gambar harus PNG, JPG, atau WebP.")
    stem = re.sub(r"[^\w\-. ()]", "", Path(str(name or "logo")).stem, flags=re.UNICODE).strip()[:60] or "logo"
    WM_DIR.mkdir(parents=True, exist_ok=True)
    out, n = WM_DIR / (stem + ext), 2
    while out.exists():
        out = WM_DIR / ("%s_%d%s" % (stem, n, ext))
        n += 1
    out.write_bytes(raw)
    return out.name


def list_watermarks():
    WM_DIR.mkdir(parents=True, exist_ok=True)
    items = [{"name": f.name, "size": f.stat().st_size, "mtime": f.stat().st_mtime}
             for f in WM_DIR.iterdir() if f.is_file() and f.suffix.lower() in WM_EXT]
    items.sort(key=lambda x: -x["mtime"])
    return items


def safe_wm(name):
    p = (WM_DIR / str(name or "")).resolve()
    if p.parent != WM_DIR or not p.is_file() or p.suffix.lower() not in WM_EXT:
        return None
    return p


def parse_layers(raw):
    layers = []
    for it in (raw or [])[:MAX_LAYERS]:
        f = safe_wm(it.get("file"))
        if not f:
            raise ValueError("File watermark tidak ditemukan: %s" % it.get("file"))
        try:
            w = int(round(float(it.get("w"))))
            x = int(round(float(it.get("x"))))
            y = int(round(float(it.get("y"))))
            op = float(it.get("opacity", 1))
        except (TypeError, ValueError):
            raise ValueError("Pengaturan watermark tidak valid.")
        layers.append((f, min(1080, max(16, w)), min(1080, max(-1080, x)),
                       min(1920, max(-1920, y)), min(1.0, max(0.05, op))))
    return layers


def open_folder():
    DL_DIR.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(DL_DIR))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(DL_DIR)])
    else:
        subprocess.Popen(["xdg-open", str(DL_DIR)])


# ---------------------------------------------------------------- http
class Handler(BaseHTTPRequestHandler):
    server_version = "ClipDownloader/1.0"

    def log_message(self, *args):
        pass

    def host_ok(self):
        h = (self.headers.get("Host") or "").lower()
        return h in ("127.0.0.1:%d" % PORT, "localhost:%d" % PORT)

    def send_json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def fail(self, msg, status=400):
        self.send_json({"error": msg}, status)

    def do_GET(self):
        if not self.host_ok():
            return self.fail("Host tidak diizinkan.", 403)
        path = urllib.parse.urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                body = INDEX.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif path == "/api/status":
                self.send_json(deps_status())
            elif path == "/api/jobs":
                with JOBS_LOCK:
                    self.send_json({"jobs": [public_job(JOBS[i]) for i in JOB_ORDER]})
            elif path == "/api/files":
                self.send_json({"files": list_files(), "dir": str(DL_DIR)})
            elif path == "/api/watermarks":
                self.send_json({"files": list_watermarks(), "dir": str(WM_DIR)})
            elif path.startswith("/wm/"):
                self.serve_wm(urllib.parse.unquote(path[len("/wm/"):]))
            elif path.startswith("/files/"):
                self.serve_file(urllib.parse.unquote(path[len("/files/"):]))
            else:
                self.fail("Tidak ditemukan.", 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            self.fail(str(exc), 500)

    def do_POST(self):
        if not self.host_ok() or self.headers.get("X-Clipper") != "1":
            return self.fail("Permintaan ditolak.", 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            path = urllib.parse.urlparse(self.path).path
            if n > (9_000_000 if path == "/api/watermark/upload" else 100_000):
                return self.fail("Permintaan terlalu besar.", 413)
            data = json.loads(self.rfile.read(n) or b"{}")
            if path == "/api/info":
                self.send_json(get_info(data.get("url"), data.get("cookies")))
            elif path == "/api/download":
                self.send_json({"id": start_job(data)})
            elif path == "/api/watermark/upload":
                self.send_json({"name": save_watermark(data.get("name"), data.get("data"))})
            elif path == "/api/watermark/delete":
                f = safe_wm(data.get("name"))
                if not f:
                    return self.fail("Watermark tidak ditemukan.", 404)
                f.unlink()
                self.send_json({"ok": True})
            elif path == "/api/compose":
                self.send_json({"id": start_compose(data)})
            elif path == "/api/cancel":
                cancel_job(str(data.get("id")))
                self.send_json({"ok": True})
            elif path == "/api/delete":
                f = safe_file(str(data.get("name") or ""))
                if not f:
                    return self.fail("File tidak ditemukan.", 404)
                f.unlink()
                self.send_json({"ok": True})
            elif path == "/api/open-folder":
                open_folder()
                self.send_json({"ok": True})
            else:
                self.fail("Tidak ditemukan.", 404)
        except ValueError as exc:
            self.fail(str(exc), 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            self.fail(str(exc), 500)

    def serve_wm(self, name):
        f = safe_wm(name)
        if not f:
            return self.fail("Watermark tidak ditemukan.", 404)
        body = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def serve_file(self, name):
        f = safe_file(name)
        if not f:
            return self.fail("File tidak ditemukan.", 404)
        size = f.stat().st_size
        start, end, status = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
            if m:
                a, b = m.groups()
                if a == "" and b != "":
                    start = max(0, size - int(b))
                else:
                    start = int(a) if a else 0
                    end = min(int(b), size - 1) if b else size - 1
                status = 206
        if start > end or start >= size:
            self.send_response(416)
            self.send_header("Content-Range", "bytes */%d" % size)
            self.end_headers()
            return
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if status == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        if "download=1" in (urllib.parse.urlparse(self.path).query or ""):
            self.send_header("Content-Disposition",
                             "attachment; filename*=UTF-8''%s" % urllib.parse.quote(f.name))
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)


def main():
    DL_DIR.mkdir(parents=True, exist_ok=True)
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        print("Port %d sedang dipakai. Tutup aplikasi lain atau jalankan dengan CLIPPER_PORT=8788." % PORT)
        sys.exit(1)
    url = "http://localhost:%d" % PORT
    st = deps_status()
    print("Clip Downloader berjalan di %s" % url)
    print("Folder hasil : %s" % DL_DIR)
    print("yt-dlp       : %s" % (("%s (via %s)" % (st["ytdlp"], st["ytdlp_via"])) if st["ytdlp"] else
                                  ("RUSAK: " + st["ytdlp_error"]) if st["ytdlp_error"] else
                                  "BELUM TERPASANG (jalankan start.bat lagi)"))
    print("ffmpeg       : %s" % (st["ffmpeg"] or "BELUM TERPASANG (jalankan install_tools.bat)"))
    print("Tekan Ctrl+C untuk berhenti.")
    if os.environ.get("CLIPPER_NO_BROWSER") != "1":
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBerhenti.")


if __name__ == "__main__":
    main()
