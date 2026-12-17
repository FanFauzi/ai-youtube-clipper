"""Browser authorization, local credential storage and serialized token rotation."""
import base64
from dataclasses import asdict, replace
import hashlib
import json
import os
from pathlib import Path
import secrets
from threading import Lock
import time
from urllib.parse import urlencode

from cryptography.fernet import Fernet, InvalidToken
from dotenv import dotenv_values
from fastapi import HTTPException
from sqlalchemy import select

from database_models import SocialCredential
import social_platforms as api


KEYS = {
    "youtube": ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"),
    "facebook": ("FACEBOOK_APP_ID", "FACEBOOK_APP_SECRET"),
    "tiktok": ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"),
}
ENV_FILE = Path(__file__).with_name(".env")
CLIENT_KEYS = frozenset(key for pair in KEYS.values() for key in pair)
AUTH = {
    "youtube": "https://accounts.google.com/o/oauth2/v2/auth",
    "facebook": "https://www.facebook.com/v27.0/dialog/oauth",
    "tiktok": "https://www.tiktok.com/v2/auth/authorize/",
}
SCOPES = {
    "youtube": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly",
    "tiktok": "user.info.basic,video.upload,video.list",
}
FACEBOOK_SCOPES = {"pages": ("pages_show_list",), "publish": api.FB_PUBLISH, "insights": api.FB_INSIGHTS}
accounts = {}
locks = {p: Lock() for p in KEYS}
pending = {}
pending_lock = Lock()
retry_at = {}
storage = None
cipher = None
storage_error = False


def start_storage(factory):
    global storage, cipher, storage_error
    storage, cipher, storage_error = factory, None, False
    key = os.getenv("SOCIAL_TOKEN_KEY", "").strip()
    if not key:
        return
    try:
        cipher = Fernet(key.encode())
        with factory() as db:
            for row in db.scalars(select(SocialCredential)):
                data = json.loads(cipher.decrypt(row.encrypted.encode()))
                if data.pop("platform") == row.platform and row.platform in KEYS:
                    accounts[row.platform] = api.Account(**data)
    except (InvalidToken, TypeError, ValueError, KeyError):
        storage_error = True
        cipher = None
        accounts.clear()


def stop_storage():
    global storage, cipher
    storage = cipher = None
    accounts.clear()
    retry_at.clear()
    with pending_lock:
        pending.clear()


def _save(platform, account):
    if storage and not storage_error:
        with storage.begin() as db:
            if account and account.oauth and cipher:
                value = json.dumps(dict(platform=platform, **asdict(account))).encode()
                db.merge(SocialCredential(platform=platform, encrypted=cipher.encrypt(value).decode()))
            elif (row := db.get(SocialCredential, platform)) is not None:
                db.delete(row)
    if account:
        accounts[platform] = account
    else:
        accounts.pop(platform, None)
    retry_at.pop(platform, None)


def set_account(platform, account):
    with locks[platform]:
        if storage_error:
            raise HTTPException(409, "Periksa SOCIAL_TOKEN_KEY sebelum mengubah akun.")
        _save(platform, account)


def _client_values():
    local = dotenv_values(ENV_FILE, encoding="utf-8-sig", interpolate=False)
    return {key: (os.environ.get(key, local.get(key)) or "").strip() for key in CLIENT_KEYS}


def settings():
    values = _client_values()
    return {"configured": {p: all(values[k] for k in keys) for p, keys in KEYS.items()},
            "persistent": cipher is not None, "storage_error": storage_error}


def _credentials(platform):
    values = _client_values()
    client, secret = (values[key] for key in KEYS[platform])
    if not client or not secret:
        raise HTTPException(409, "Lengkapi " + " dan ".join(KEYS[platform]) + " di backend/.env lalu coba lagi.")
    return {"client_key" if platform == "tiktok" else "client_id": client, "client_secret": secret}


def prune():
    with pending_lock:
        for key, item in list(pending.items()):
            if item["until"] <= time.time():
                pending.pop(key)


def _issue(platform, **data):
    prune()
    ticket = secrets.token_urlsafe(32)
    with pending_lock:
        if len(pending) >= 32:
            raise HTTPException(429, "Terlalu banyak permintaan login. Coba lagi nanti.")
        pending[ticket] = dict(platform=platform, until=time.time() + 600, **data)
    return ticket


def _consume(platform, ticket):
    with pending_lock:
        item = pending.pop(ticket, None)
    if not item or item["platform"] != platform or item["until"] <= time.time():
        raise HTTPException(400, "Sesi login tidak valid atau sudah kedaluwarsa.")
    return item


def begin(platform, origin, facebook_access="pages"):
    credentials = _credentials(platform)
    credentials.pop("client_secret")
    state = secrets.token_urlsafe(32)
    redirect = origin.rstrip("/") + "/oauth.html"
    scope = ",".join(FACEBOOK_SCOPES[facebook_access]) if platform == "facebook" else SCOPES[platform]
    params = dict(credentials, state=state, redirect_uri=redirect, scope=scope, response_type="code")
    verifier = secrets.token_urlsafe(64)
    if platform != "facebook":
        digest = hashlib.sha256(verifier.encode()).digest()
        challenge = digest.hex() if platform == "tiktok" else base64.urlsafe_b64encode(digest).decode().rstrip("=")
        params.update(code_challenge=challenge, code_challenge_method="S256")
    if platform == "youtube":
        params.update(access_type="offline", prompt="consent")
    ticket = _issue(platform, state=state, verifier=verifier, redirect=redirect, scope=scope)
    return dict(url=AUTH[platform] + "?" + urlencode(params), ticket=ticket, state=state)


def _exchange(platform, **fields):
    form = {**_credentials(platform), **fields}
    if platform == "facebook":
        return api.request("GET", api.FB + "/oauth/access_token?" + urlencode(form))
    url = api.TT + "/oauth/token/" if platform == "tiktok" else "https://oauth2.googleapis.com/token"
    return api.request("POST", url, body=urlencode(form).encode(),
                       headers={"Content-Type": "application/x-www-form-urlencoded"})


def finish(platform, ticket, state, code):
    item = _consume(platform, ticket)
    if not code or not secrets.compare_digest(item.get("state", ""), state) or not state:
        raise HTTPException(400, "Konfirmasi OAuth tidak sesuai.")
    try:
        if platform == "facebook":
            short = _exchange(platform, code=code, redirect_uri=item["redirect"])
            token = short["access_token"]
            permissions = api.request("GET", api.FB + "/me/permissions", token)
            granted = {p["permission"] for p in permissions["data"] if p.get("status") == "granted"}
            granted.intersection_update(item["scope"].split(","))
            if "pages_show_list" not in granted:
                raise HTTPException(422, "Izinkan akses daftar Halaman (pages_show_list) saat masuk ke Facebook.")
            fields = "id,name"
            publish = granted.issuperset(api.FB_PUBLISH)
            if publish:
                user = _exchange(platform, grant_type="fb_exchange_token", fb_exchange_token=token)
                token = user["access_token"]
                fields += ",access_token"
            result = api.request("GET", api.FB + f"/me/accounts?fields={fields}&limit=100", token)
            pages = {p["id"]: api.Account(p["id"], p["name"], p["access_token"] if publish else "",
                                          oauth=True, facebook_permissions=sorted(granted))
                     for p in result["data"] if p["id"].isdigit() and (not publish or p.get("access_token"))}
            if not pages:
                raise HTTPException(422, "Meta tidak mengembalikan Halaman. Masuk dengan akun yang mengelola "
                                         "Halaman Facebook dan izinkan akses Halaman saat login.")
            return dict(ticket=_issue(platform, pages=pages),
                        pages=[{"id": p.id, "name": p.name} for p in pages.values()])
        tokens = _exchange(platform, grant_type="authorization_code", code=code,
                           redirect_uri=item["redirect"], code_verifier=item["verifier"])
        identity = api.identify(platform, tokens["access_token"])
        account = replace(identity, oauth=True, refresh=tokens.get("refresh_token", ""),
                          expires=time.time() + int(tokens["expires_in"]))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Login gagal. Periksa izin, alamat pengalihan, dan kredensial aplikasi.") from None
    set_account(platform, account)
    return {"name": account.name}


def choose_page(ticket, page_id):
    account = _consume("facebook", ticket).get("pages", {}).get(page_id)
    if not account:
        raise HTTPException(422, "Halaman tidak tersedia untuk sesi ini.")
    set_account("facebook", account)
    return {"name": account.name}


def current(platform):
    """Refresh before expiry. One caller owns any rotating refresh token."""
    with locks[platform]:
        account = accounts.get(platform)
        now = time.time()
        if not account or not account.expires or account.expires > now + 300:
            return account
        if account.refresh and retry_at.get(platform, 0) <= now:
            try:
                tokens = _exchange(platform, grant_type="refresh_token", refresh_token=account.refresh)
                if tokens.get("open_id", account.id) != account.id or not tokens["access_token"]:
                    raise ValueError("Identity changed")
                fresh = replace(account, token=tokens["access_token"],
                                refresh=tokens.get("refresh_token") or account.refresh,
                                expires=now + int(tokens["expires_in"]))
                _save(platform, fresh)
                return fresh
            except Exception:
                retry_at[platform] = now + 60
        return account if account.expires > now else None


def maintain():
    prune()
    for platform in list(accounts):
        current(platform)
