import json
import logging
import mimetypes
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import core
import linkedin
import site_guides

PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
STATIC = Path(__file__).parent / "static"
pool = ThreadPoolExecutor(max_workers=1)
lock = threading.Lock()
jobs = {}
scan_id = None
failure = ""


def enqueue(kind, function):
    with lock:
        if sum(row["state"] in {"queued", "running"} for row in jobs.values()) >= 12:
            raise ValueError("في مهام كتير مستنية. جرّب بعد ما تخلص.")
        identifier = uuid4().hex
        jobs[identifier] = {"state": "queued", "kind": kind}
        for old in list(jobs)[:-48]:
            if jobs[old]["state"] in {"done", "error"}:
                del jobs[old]

    def report(message):
        with lock:
            jobs[identifier]["stage"] = message

    def run():
        token = core.writing.report_stage.set(report)
        with lock:
            jobs[identifier].update(state="running")
        try:
            result = function()
            with lock:
                jobs[identifier].update(state="done", result=result)
            if kind in {"draft", "revision"}:
                threading.Thread(target=core.notify_draft, args=(result,), daemon=True).start()
        except Exception as exc:
            logging.exception("Agent job failed")
            message = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else "المهمة فشلت. راجع runtime/agent.log."
            with lock:
                jobs[identifier].update(state="error", error=message)
        finally:
            core.writing.report_stage.reset(token)
    pool.submit(run)
    return identifier


def _inbox_pending():
    if not core.INBOX.exists():
        return False
    return any(not p.name.startswith(".") and not p.is_symlink() for p in core.INBOX.iterdir())


def classify_inbox():
    global failure
    try:
        core.intake_inbox()
    except ValueError as exc:
        errors.append(str(exc))
    moved, errors = [], []
    for relative in core.assets(core.INBOX):
        try:
            path = core.asset_path(relative)
            if path.suffix.lower() == ".zip":
                continue
            info = path.stat()
            if time.time() - max(info.st_mtime, info.st_ctime) < 3:
                continue
            target = core.classify(path)
            if target is not None:
                moved.append(target.name)
        except FileNotFoundError:
            continue
        except RuntimeError as exc:
            errors.append(str(exc))
    failure = errors[0] if errors else ""
    if failure:
        raise RuntimeError(failure)
    return moved


def schedule_scan():
    global scan_id
    if not _inbox_pending():
        return scan_id
    with scan_lock:
        if scan_id and jobs.get(scan_id, {}).get("state") in {"queued", "running"}:
            return scan_id
        scan_id = enqueue("scan", classify_inbox)
        return scan_id


scan_lock = threading.Lock()


def background():
    count = 0
    while True:
        try:
            scan_error = jobs.get(scan_id, {}).get("state") == "error"
            if (not scan_error or count % 12 == 0) and core.model_ready():
                schedule_scan()
            if count % 12 == 0:
                core.reminder()
        except (OSError, ValueError):
            logging.exception("Background task failed")
        count += 1
        time.sleep(10)


def profile(data):
    notes = data.get("notes", "").strip()
    published = [{"title": p["title"], "links": p.get("links", [])} for p in core.final_posts()[:10]] if data.get("include_published") else []
    if not notes and not published:
        raise ValueError("اكتب نبذة عنك وإنجازاتك الأول.")
    links = [url for row in published for url in row["links"]] + core.writing.urls(notes)
    rules = site_guides.prompt(site_guides.select(links))
    result = core.ask(
        rules + "\nPrepare English LinkedIn profile suggestions strictly from the user's supplied notes and "
        "optional published achievements. Produce: (1) a concise, specific Headline without buzzwords; "
        "(2) a natural first-person About in plain text without AI clichés or fabricated experience/metrics; "
        "and (3) suggested Featured items (projects, hackathons, or certificates) for the user to add manually.",
        {"notes": notes[:5000], "published_achievements": published},
        {"headline": core.STRING, "about": core.STRING, "featured": core.STRING},
        tokens=900,
    )
    return core.save_profile({"notes": notes, **result})


def state():
    posts = core.final_posts()
    published = {p["id"]: p for p in posts}
    drafts = []
    for path in core.DRAFTS.glob("*/post.json"):
        if path.parent.name.startswith("."):
            continue
        try:
            draft = core.read_json(path)
        except (OSError, ValueError):
            logging.warning("Skipping unreadable draft file: %s", path)
            continue
        if draft["id"] in published:
            draft.update(status="published", url=published[draft["id"]]["url"])
        drafts.append({k: v for k, v in draft.items() if k != "context"})
    categories = {k: core.assets(core.CATEGORIES / k) for k in core.KINDS}
    all_assets = [item for items in categories.values() for item in items]
    inbox_items = core.assets(core.INBOX)
    if core.INBOX.exists():
        for p in sorted(core.INBOX.iterdir(), key=lambda x: x.name.casefold()):
            if p.is_dir() and not p.name.startswith(".") and not p.is_symlink():
                inbox_items.append(p.relative_to(core.DATA).as_posix() + "/")
    return {
        "inbox": inbox_items,
        "categories": categories,
        "asset_meta": core.asset_meta(all_assets),
        "drafts": sorted(drafts, key=lambda d: d["updated_at"], reverse=True),
        "posts": posts,
        "preferences": core.preferences(),
        "profile": core.saved_profile(),
        "reminder": core.reminder_status(),
        "scan_error": failure,
    }


class Handler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        # OAuth callback query strings contain an authorization code.
        if urlsplit(self.path).path != linkedin.CALLBACK_PATH:
            super().log_request(code, size)

    def send(self, status, data, mime="application/json"):
        body = json.dumps(data, ensure_ascii=False).encode() if mime == "application/json" else data
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return self.headers.get("Host") == f"127.0.0.1:{PORT}" and self.headers.get("Origin", ORIGIN) == ORIGIN

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == linkedin.CALLBACK_PATH and self.headers.get("Host") == f"localhost:{PORT}":
            result = linkedin.complete(parse_qs(url.query))
            self.send_response(303)
            self.send_header("Location", ORIGIN + "/#linkedin=" + result)
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        if not self.allowed():
            self.send(403, {"error": "الواجهة محلية فقط."})
            return
        data = parse_qs(url.query)
        try:
            if url.path in {"/", "/app.js", "/style.css", "/favicon.svg"}:
                path = STATIC / ("index.html" if url.path == "/" else url.path[1:])
                mime = mimetypes.guess_type(path)[0]
                self.send(200, path.read_bytes(), mime + "; charset=utf-8")
            elif url.path == "/api/state":
                self.send(200, state())
            elif url.path == "/api/status":
                self.send(200, {"ready": core.model_ready(), "model": core.MODEL})
            elif url.path == "/api/preferences":
                self.send(200, core.preferences())
            elif url.path == "/api/asset/preview":
                self.send(200, core.preview_asset(data.get("path", [""])[0]))
            elif url.path == "/api/linkedin/status":
                self.send(200, linkedin.status())
            elif url.path == "/api/job":
                with lock:
                    job = jobs.get(data.get("id", [""])[0], {}).copy()
                self.send(200, job) if job else self.send(404, {"error": "المهمة مش موجودة."})
            elif url.path == "/api/media":
                relative = data.get("path", [""])[0]
                path = core.asset_path(relative)
                allowed = path.is_relative_to(core.CATEGORIES) or path.parent.name == "media" and (
                    path.is_relative_to(core.DRAFTS) or path.is_relative_to(core.FINAL))
                if not allowed or path.suffix.lower() not in core.IMAGES:
                    raise ValueError("المعاينة متاحة للصور المرفقة فقط.")
                if path.stat().st_size > core.MAX_UPLOAD:
                    raise ValueError("الصورة أكبر من حد المعاينة.")
                self.send(200, path.read_bytes(), mimetypes.guess_type(path)[0] or "application/octet-stream")
            else:
                self.send(404, {"error": "الصفحة مش موجودة."})
        except (OSError, ValueError) as exc:
            self.send(400, {"error": str(exc)})

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            self.send(403, {"error": "الواجهة محلية فقط."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 1 or size > 31 * 1024**2:
                raise ValueError("حجم الطلب غير صالح.")
            data = json.loads(self.rfile.read(size))
            actions = {
                "/api/draft": ("draft", core.new_draft),
                "/api/revise": ("revision", core.revise),
                "/api/save": ("save", core.save_draft),
                "/api/draft/restore": ("restore", core.restore_draft),
                "/api/draft/delete": ("delete", core.delete_draft),
                "/api/record": ("record", core.record_post),
                "/api/profile": ("profile", profile),
                "/api/upload": ("upload", lambda d: core.upload(d["files"])),
                "/api/category": ("category", lambda d: core.move_category(d["path"], d["category"])),
                "/api/asset/delete": ("asset_delete", lambda d: core.delete_asset(d["path"])),
                "/api/asset/rescan": ("asset_rescan", lambda d: core.rescan_asset(d["path"])),
                "/api/linkedin/publish": ("publish", linkedin.publish),
            }
            if self.path in actions:
                kind, function = actions[self.path]
                self.send(202, {"job": enqueue(kind, lambda: function(data))})
            elif self.path == "/api/preferences":
                self.send(200, core.save_preferences(data))
            elif self.path == "/api/reminder/snooze":
                self.send(200, core.snooze_reminder())
            elif self.path == "/api/scan":
                self.send(202, {"job": schedule_scan()})
            elif self.path == "/api/linkedin/connect":
                self.send(200, linkedin.open_auth(data))
            elif self.path == "/api/linkedin/disconnect":
                self.send(200, linkedin.disconnect())
            elif self.path == "/api/folder":
                directories = {"originals": core.ARCHIVE / "original imports", "inbox": core.INBOX, "final": core.FINAL, "categories": core.CATEGORIES}
                if data.get("name") not in directories:
                    raise ValueError("الفولدر غير معروف.")
                directory = directories[data["name"]]
                subprocess_args = [shutil.which("xdg-open") or "xdg-open", str(directory)]
                subprocess.Popen(subprocess_args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.send(200, {})
            elif self.path == "/api/pick-project":
                picker = shutil.which("kdialog")
                if not picker:
                    raise ValueError("اكتب المسار يدويًا. أداة اختيار الفولدر مش موجودة.")
                result = subprocess.run([picker, "--getexistingdirectory", str(core.ROOT.parent)],
                                        capture_output=True, text=True, timeout=180)
                self.send(200, {"path": result.stdout.strip() if result.returncode == 0 else ""})
            else:
                self.send(404, {"error": "العملية مش موجودة."})
        except subprocess.TimeoutExpired:
            self.send(400, {"error": "انتهى وقت اختيار الفولدر."})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.send(400, {"error": str(exc)})


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    core.init()
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as server:
        threading.Thread(target=background, daemon=True).start()
        print(f"LinkedIn Agent · {ORIGIN}/", flush=True)
        server.serve_forever()
