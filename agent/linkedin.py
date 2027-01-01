import json
import mimetypes
import os
import re
import secrets
import subprocess
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import core

CALLBACK_PATH = "/linkedin/callback"
REDIRECT_URI = "http://localhost:8765" + CALLBACK_PATH
ORIGIN = "http://127.0.0.1:8765"
AUTH = "https://www.linkedin.com/oauth/v2/"
API = "https://api.linkedin.com/v2/"
SCOPES = "openid profile w_member_social"
pending_lock = threading.Lock()
pending = None
latest_state = None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


http = build_opener(NoRedirect())


def request(url, body=None, headers=None, method=None):
    req = Request(url, data=body, headers=headers or {}, method=method)
    return http.open(req, timeout=30)


def json_request(url, payload, bearer):
    return request(url, json.dumps(payload).encode() if payload is not None else None, {
        "Authorization": "Bearer " + bearer, "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
    })


def session_path():
    return core.SETTINGS / "linkedin-session.json"


def session():
    path = session_path()
    if path.exists():
        if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_uid != os.getuid():
            raise ValueError("ملف ربط LinkedIn لازم يكون خاص بمستخدمك وبصلاحية 600.")
        return core.read_json(path)
    return {}


def status():
    info = session()
    connected = info.get("expires_at", 0) > time.time() + 30
    return {"connected": connected, "name": info.get("name", "") if connected else "",
            "expired": bool(info) and not connected}


def open_auth(data):
    global pending, latest_state
    client_id = str(data.get("client_id", "")).strip()
    secret = str(data.get("client_secret", "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,100}", client_id) or not 4 <= len(secret) <= 240:
        raise ValueError("راجع الـClient ID والـClient Secret.")
    state = secrets.token_urlsafe(32)
    query = urlencode({"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT_URI,
                       "state": state, "scope": SCOPES})
    with pending_lock:
        pending = (state, time.monotonic() + 600, client_id, secret)
        latest_state = state
    try:
        subprocess.Popen(["brave", AUTH + "authorization?" + query],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        with pending_lock:
            if latest_state == state:
                pending = latest_state = None
        raise ValueError("مش قادر أفتح Brave من الأداة.")
    return {}


def complete(params):
    global pending
    state = params.get("state", [""])[0]
    with pending_lock:
        if not pending or not secrets.compare_digest(state.encode(), pending[0].encode()):
            return "invalid"
        _, deadline, client_id, secret = pending
        pending = None
    if deadline <= time.monotonic():
        return "expired"
    if params.get("error"):
        return "denied"
    code = params.get("code", [""])[0]
    if not code:
        return "invalid"
    try:
        body = urlencode({"grant_type": "authorization_code", "code": code, "client_id": client_id,
                          "client_secret": secret, "redirect_uri": REDIRECT_URI}).encode()
        with request(AUTH + "accessToken", body, {"Content-Type": "application/x-www-form-urlencoded"}) as response:
            auth = json.load(response)
        token = auth["access_token"]
        scopes = auth.get("scope")
        if scopes and "w_member_social" not in scopes.replace(",", " ").split():
            return "scope"
        with json_request(API + "userinfo", None, token) as response:
            person = json.load(response)
        if not re.fullmatch(r"[A-Za-z0-9_-]+", person["sub"]):
            return "failed"
        with pending_lock:
            if latest_state != state:
                return "invalid"
            core.write_json(session_path(), {"token": token, "sub": person["sub"], "name": person.get("name", ""),
                                           "expires_at": time.time() + int(auth["expires_in"])})
    except (OSError, KeyError, ValueError, TypeError):
        return "failed"
    return "connected"


def disconnect():
    global pending, latest_state
    with pending_lock:
        pending = latest_state = None
        session_path().unlink(missing_ok=True)
    return {}


IMAGE_MIMES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}


def image_asset(path, author, token):
    payload = {"registerUploadRequest": {
        "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"], "owner": author,
        "serviceRelationships": [{"relationshipType": "OWNER", "identifier": "urn:li:userGeneratedContent"}],
    }}
    with json_request(API + "assets?action=registerUpload", payload, token) as response:
        value = json.load(response)["value"]
    endpoint = value["uploadMechanism"]["com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"]["uploadUrl"]
    parsed = urlsplit(endpoint)
    if (not core.public_link(endpoint) or parsed.hostname not in {"api.linkedin.com", "www.linkedin.com"}
            or not parsed.path.startswith(("/mediaUpload/", "/dms-uploads/"))):
        raise ValueError("LinkedIn رجّع عنوان رفع غير متوقع.")
    mime = IMAGE_MIMES.get(path.suffix.lower()) or mimetypes.guess_type(path)[0] or "application/octet-stream"
    with request(endpoint, path.read_bytes(),
                 {"Authorization": "Bearer " + token, "Content-Type": mime},
                 method="PUT"):
        pass
    return {"status": "READY", "media": value["asset"]}


def publish(data):
    path, draft = core.load_draft(data)
    if draft["status"] != "approved" or data.get("version") != draft.get("version") or data.get("confirm_public") is not True:
        raise ValueError("اعتمد المسودة ووافق على نشر النسخة الحالية الأول.")
    identifier = draft["id"]
    receipt = path.parent / "linkedin-submission.json"
    if posted := next((post for post in core.final_posts() if post["id"] == identifier), None):
        return posted
    if receipt.exists():
        stored = core.read_json(receipt)
        if stored.get("url"):
            return core.record_post(data | {"url": stored["url"]}, publication="LinkedIn API")
        raise ValueError("نتيجة المحاولة السابقة مش مؤكدة. راجع حساب LinkedIn قبل تسجيل البوست يدويًا.")
    info = session()
    if info.get("expires_at", 0) <= time.time() + 30:
        raise ValueError("اربط حساب LinkedIn الأول أو جدّد الربط من شاشة الإعدادات.")
    files = draft["files"]
    if len(files) > 1:
        raise ValueError("النشر المباشر يدعم صورة واحدة حاليًا. استخدم النشر اليدوي للصور المتعددة.")
    token = info["token"]
    author = "urn:li:person:" + info["sub"]
    content = {"shareCommentary": {"text": draft["caption"]}, "shareMediaCategory": "NONE"}
    if files:
        image = path.parent / "media" / files[0]
        if image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif"} or image.stat().st_size > 10 * 1024**2:
            raise ValueError("استخدم صورة PNG أو JPG أو GIF بحجم لحد 10 ميجابايت، أو انشر يدويًا.")
        try:
            content.update(shareMediaCategory="IMAGE", media=[image_asset(image, author, token)])
        except (OSError, KeyError, ValueError):
            raise ValueError("LinkedIn ماقبلش رفع الصورة. راجع إذن النشر أو انشر من المتصفح.") from None
    payload = {"author": author, "lifecycleState": "PUBLISHED",
               "specificContent": {"com.linkedin.ugc.ShareContent": content},
               "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}}
    core.write_json(receipt, {"attempted_at": core.now()})
    try:
        with json_request(API + "ugcPosts", payload, token) as response:
            urn = response.headers.get("X-RestLi-Id", "")
    except HTTPError as exc:
        if 400 <= exc.code < 500 and exc.code not in {408, 409, 422}:
            receipt.unlink(missing_ok=True)
            if exc.code == 401:
                session_path().unlink(missing_ok=True)
            raise ValueError(f"LinkedIn رفض النشر (HTTP {exc.code}). راجع الصلاحيات أو اتصل من جديد.") from None
        raise ValueError("LinkedIn مرجعش تأكيد واضح. راجع حسابك قبل ما تحاول تاني.") from None
    except (OSError, URLError):
        raise ValueError("الاتصال انقطع وقت النشر. راجع حسابك قبل ما تحاول تاني.") from None
    if not re.fullmatch(r"urn:li:(?:activity|share|ugcPost):\d+", urn):
        raise ValueError("المنصة ما رجعتش رابط البوست. راجع حسابك وسجّل الرابط يدويًا.")
    url = "https://www.linkedin.com/feed/update/" + urn
    core.write_json(receipt, {"url": url})
    return core.record_post(data | {"url": url}, publication="LinkedIn API")
