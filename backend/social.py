"""Local, single-process outbox with one delivery record per destination."""
from contextlib import contextmanager
import logging
import threading
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm.exc import StaleDataError

from database_models import Project, SocialPost, WorkItem
import highlights
import hook_performance as performance
import job_queue
import quick_clips
import social_insights
import social_oauth as oauth
import social_platforms as providers
import upload_prep
import video_service

Platform = Literal["youtube", "facebook", "tiktok"]
accounts = oauth.accounts
FB_PUBLISH_REQUIRED = "Hubungkan ulang Halaman Facebook dengan pilihan Terbitkan Reels."
changed = threading.Event()


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(max_length=100, pattern=r"^[^<>\r\n]*$")
    caption: str = Field(max_length=5000, pattern=r"^[^<>]*$")
    tags: str = Field(default="", max_length=500, pattern=r"^[^<>\r\n]*$")
    visibility: Literal["private", "unlisted", "public"] = "private"
    kids: bool | None = None
    targets: list[Platform] = Field(default_factory=list, max_length=3)


class Edit(BaseModel):
    revision: int
    content: Content
    planned: float | None = Field(default=None, ge=0, le=253402300799, allow_inf_nan=False)


class Retention(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    revision: int
    platform: Platform
    age: Literal["1", "2", "4", "8", "16", "32"] | None = None
    percent: float | None = Field(ge=0, le=1000)


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    platform: Platform
    ticket: str | None = Field(None, max_length=128)
    project_id: str | None = Field(None, max_length=36)
    revision: str | None = Field(None, max_length=64)


class Submit(BaseModel):
    revision: int
    destinations: dict[Platform, str]
    confirmed: Literal[True]
    due: float | None = Field(default=None, allow_inf_nan=False)


def signature(path):
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def clip(db, item_id):
    item = db.get(WorkItem, item_id)
    if item and item.state == "done" and item.kind == "render":
        project = db.get(Project, item.project_id)
        if project and project.video_path:
            path = job_queue.download_path(project.video_path, item, "best")
            if path.is_file():
                return item, project, path
    raise HTTPException(404, "Hasil render sudah tidak tersedia.")


def local_file(post_id):
    return video_service.STORAGE_ROOT / ("social-" + post_id) / "source.mp4"


def media(db, post):
    path = clip(db, post.render_id)[2] if post.render_id else local_file(post.id)
    if not path.is_file() or signature(path) != post.signature:
        raise HTTPException(409, "Video hilang atau berubah. Buat postingan baru.")
    return path


def exported_hook(db, post):
    """Use the SRT next to the exact published variant, even for pre-feature exports."""
    if not post.render_id:
        return None
    try:
        item, project, path = clip(db, post.render_id)
        if signature(path) != post.signature:
            return None
        srt = path.with_suffix(".srt")
        if srt.stat().st_size > 1_000_000:
            return None
        segments = quick_clips.read_srt(srt.read_text(encoding="utf-8"))
        variant = "refined" if (item.options.get("refinement") or {}).get("state") == "accepted" else "original"
        return performance.profile(project, job_queue.export_id(item), item.options.get("settings", {}),
                                   performance.intro(segments, 0, 5), variant,
                                   (item.options.get("potential") or {}).get("score"))
    except (HTTPException, OSError, ValueError, AttributeError):
        return None


def load(db, post_id, revision=None):
    row = db.get(SocialPost, post_id)
    if not row:
        raise HTTPException(404, "Postingan tidak ditemukan.")
    if revision is not None and row.revision != revision:
        raise HTTPException(409, "Postingan sudah berubah. Muat ulang daftar.")
    return row


def public(row):
    return dict(id=row.id, render_id=row.render_id, source=row.source, content=row.content, state=row.state,
                deliveries=row.deliveries, revision=row.revision, updated=row.updated, due=row.due)


def commit(db, row):
    row.updated = time.time()
    try:
        # Capture exactly the revision confirmed by the editor, before another
        # tab or the delivery thread can commit a newer version.
        db.flush()
        result = public(row)
        db.commit()
    except StaleDataError:
        db.rollback()
        raise HTTPException(409, "Postingan sudah berubah. Muat ulang daftar.") from None
    return result


def enqueue(db, row, command):
    if row.state not in ("draft", "finished"):
        raise HTTPException(409, "Postingan sedang diproses.")
    content = row.content
    retry = row.state == "finished"
    targets = [p for p in content["targets"]
               if not retry or row.deliveries[p]["state"] == "failed"]
    if not content["title"] or not targets or set(targets) != set(command.destinations):
        raise HTTPException(422, "Periksa judul dan tujuan pengiriman.")
    if "youtube" in targets and content["kids"] is None:
        raise HTTPException(422, "Tentukan penonton YouTube terlebih dahulu.")
    if retry and command.due is not None:
        raise HTTPException(422, "Percobaan ulang hanya tersedia untuk kirim sekarang.")
    if command.due is not None and command.due <= time.time():
        raise HTTPException(422, "Jadwal telah lewat. Pilih ulang waktu pengiriman.")
    media(db, row)
    profile = exported_hook(db, row)
    deliveries = dict(row.deliveries)
    for target in targets:
        account = oauth.current(target)
        if not account or account.id != command.destinations[target]:
            raise HTTPException(409, "Akun tujuan berubah atau belum terhubung. Periksa kembali.")
        if not account.can_publish:
            raise HTTPException(409, FB_PUBLISH_REQUIRED)
        deliveries[target] = dict(state="waiting", account=account.id, name=account.name)
        if profile:
            deliveries[target]["profile"] = profile
    row.deliveries = deliveries
    row.state = "queued"
    row.due = command.due or time.time()
    result = commit(db, row)
    changed.set()
    return result


def deliver(factory, post_id):
    # Persist 'sending' before network I/O. An interrupted transfer must not be replayed.
    with factory() as db:
        row = load(db, post_id)
        if row.state != "queued" or row.due > time.time():
            return
        row.state = "sending"
        pending = commit(db, row)["deliveries"]
    for target, record in pending.items():
        if record["state"] != "waiting":
            continue
        account = oauth.current(target)
        with factory() as db:
            row = load(db, post_id)
            try:
                if not account or record["account"] != account.id:
                    raise providers.Rejected("Hubungkan kembali akun tujuan.")
                if not account.can_publish:
                    raise providers.Rejected(FB_PUBLISH_REQUIRED)
                path = media(db, row)
                video = path.open("rb")
            except (HTTPException, providers.Rejected, OSError) as exc:
                message = str(exc) if isinstance(exc, providers.Rejected) else "Video tidak tersedia."
                row.deliveries = {**row.deliveries, target: dict(record, state="failed", message=message)}
                commit(db, row)
                continue
            with video:
                row.deliveries = {**row.deliveries, target: dict(record, state="sending")}
                content = commit(db, row)["content"]
                try:
                    remote = providers.SEND[target](account, video, path.stat().st_size, content)
                    if not remote:
                        raise ValueError("Missing remote ID")
                    result = dict(record, state="processing", remote=str(remote), sent_at=time.time())
                except providers.Rejected as exc:
                    result = dict(record, state="failed", message=str(exc))
                except Exception:
                    result = dict(record, state="uncertain", message="Cek platform sebelum mengirim ulang.")
        with factory() as db:
            row = load(db, post_id)
            row.deliveries = {**row.deliveries, target: result}
            commit(db, row)
    with factory() as db:
        row = load(db, post_id)
        row.state = "finished"
        commit(db, row)


def recover(factory):
    with factory() as db:
        for row in db.scalars(select(SocialPost).where(SocialPost.state.in_(("queued", "sending")))):
            # Resume future work only with the same restored OAuth identities.
            if (row.state == "queued" and row.due > time.time() and oauth.cipher
                    and all(p in accounts and accounts[p].id == d["account"]
                            for p, d in row.deliveries.items())):
                continue
            for name, item in list(row.deliveries.items()):
                if item["state"] in ("waiting", "sending"):
                    state = "uncertain" if item["state"] == "sending" else "failed"
                    row.deliveries = {**row.deliveries, name: dict(item, state=state, message="Backend dimulai ulang.")}
            row.state = "finished"
            row.updated = time.time()
        db.commit()


@contextmanager
def worker(factory):
    oauth.start_storage(factory)
    recover(factory)
    stopped = threading.Event()

    def run():
        while not stopped.is_set():
            try:
                with factory() as db:
                    post_id = db.scalar(select(SocialPost.id).where(
                        SocialPost.state == "queued", SocialPost.due <= time.time()).order_by(SocialPost.due))
                if post_id:
                    deliver(factory, post_id)
                    continue
            except Exception:
                logging.getLogger(__name__).error("Social outbox could not process a post.")
            changed.wait(3)
            changed.clear()

    def renew():
        while not stopped.is_set():
            oauth.maintain()
            stopped.wait(60)

    refresh = threading.Thread(target=renew, daemon=True, name="social-tokens")
    refresh.start()
    thread = threading.Thread(target=run, daemon=True, name="social-outbox")
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        changed.set()
        thread.join(timeout=3)
        refresh.join(timeout=3)
        oauth.stop_storage()


class Callback(BaseModel):
    ticket: str = Field(max_length=128)
    state: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    code: str = Field(min_length=1, max_length=4096)


class PageChoice(BaseModel):
    ticket: str = Field(max_length=128)
    page_id: str = Field(pattern=r"^[0-9]{1,40}$")


def router(get_db, origin):
    def guard(request: Request):
        if not request.client or request.client.host not in ("127.0.0.1", "::1", "testclient"):
            raise HTTPException(403, "Media sosial hanya tersedia di perangkat lokal.")
        if request.method not in ("GET", "HEAD"):
            if (request.headers.get("origin") not in (None, origin, "http://127.0.0.1:5173")
                    or request.headers.get("X-Clipforge") != "social"
                    or request.url.hostname not in ("localhost", "127.0.0.1", "::1", "testserver")):
                raise HTTPException(403, "Gunakan aplikasi lokal Clipforge.")

    api = APIRouter(prefix="/api/v1/social", dependencies=[Depends(guard)])

    @api.get("/validation")
    def validation(platform: Platform, db=Depends(get_db)):
        account = accounts.get(platform)
        return performance.validation(db, platform, account.id if account else None)

    @api.post("/performance")
    def compare(payload: Comparison, db=Depends(get_db)):
        if payload.ticket and not payload.project_id:
            url, clips = quick_clips.performance_source(payload.ticket)
            source = performance.source_key(url, None)
        elif payload.project_id and payload.revision and not payload.ticket:
            import main
            project = db.get(Project, payload.project_id)
            if not project:
                raise HTTPException(404, "Proyek tidak ditemukan.")
            data, _ = main.highlight_source(project, payload.revision)
            source = performance.source_key(project.source_url, project.id)
            clips = highlights.candidates(data)
            for c in clips:
                c["intro"] = performance.intro(data["segments"], c["start"], c["end"])
        else:
            raise HTTPException(422, "Pilih hasil pencarian atau proyek beserta revisinya.")
        account = accounts.get(payload.platform)
        return performance.evaluate(db, payload.platform, account.id if account else None, source, clips)

    @api.get("")
    def dashboard(db=Depends(get_db)):
        clips = []
        results = db.execute(select(WorkItem, Project).join(Project, Project.id == WorkItem.project_id)
                             .where(WorkItem.kind == "render", WorkItem.state == "done")
                             .order_by(WorkItem.id.desc()))
        for item, project in results:
            if project.video_path and job_queue.download_path(project.video_path, item, "best").is_file():
                clips.append(dict(id=item.id, title=project.title, rank=item.options.get("rank")))
        return dict(oauth=oauth.settings(),
                    accounts={key: dict(id=a.id, name=a.name, oauth=a.oauth, renewable=bool(a.refresh),
                                        can_publish=a.can_publish, can_insights=a.can_insights,
                                        expired=bool(a.expires and a.expires <= time.time()))
                              for key, a in accounts.copy().items()},
                    clips=clips, posts=[public(row) for row in db.scalars(
                        select(SocialPost).order_by(SocialPost.updated.desc()))])

    @api.post("/oauth/{platform}/start")
    def begin_login(platform: Platform, request: Request,
                    facebook_access: Literal["pages", "publish", "insights"] = "pages"):
        return oauth.begin(platform, request.headers.get("origin") or origin, facebook_access)

    @api.post("/oauth/{platform}/finish")
    def finish_login(platform: Platform, payload: Callback):
        return oauth.finish(platform, payload.ticket, payload.state, payload.code)

    @api.post("/oauth/facebook/page")
    def select_page(payload: PageChoice):
        return oauth.choose_page(payload.ticket, payload.page_id)

    @api.put("/accounts/{platform}")
    def connect(platform: Platform, payload: dict):
        token = payload.get("token")
        if not isinstance(token, str) or not token.isascii() or not token.isprintable() or not 8 <= len(token) <= 8192:
            raise HTTPException(422, "Token tidak valid.")
        try:
            account = providers.identify(platform, token.strip())
        except providers.Rejected as exc:
            raise HTTPException(422, str(exc)) from None
        except Exception:
            raise HTTPException(502, "Identitas akun gagal diverifikasi. Periksa koneksi dan izin token.") from None
        oauth.set_account(platform, account)
        return {"name": account.name, "id": account.id}

    @api.delete("/accounts/{platform}", status_code=204)
    def disconnect(platform: Platform):
        oauth.set_account(platform, None)

    @api.post("/clips/{item_id}", status_code=201)
    def create_clip(item_id: int, db=Depends(get_db)):
        item, project, path = clip(db, item_id)
        draft = upload_prep.prepare(
            project.title, path.with_suffix(".srt"), item.options.get("upload_draft"),
            source=project.source_url, clip_id=job_queue.export_id(item))["draft"]
        content = Content(title=draft.title, caption="\n\n".join(filter(None, [draft.description, draft.hashtags])),
                          tags=draft.tags, visibility={"Publik": "public", "Tidak publik": "unlisted"}.get(
                              draft.visibility, "private"), kids={"Untuk anak-anak": True,
                              "Bukan untuk anak-anak": False}.get(draft.audience))
        row = SocialPost(render_id=item_id, source=f"{project.title} · #{item_id}",
                         signature=signature(path), content=content.model_dump())
        db.add(row)
        return commit(db, row)

    @api.post("/files", status_code=201)
    async def create_file(file: UploadFile, db=Depends(get_db)):
        if not (file.filename or "").lower().endswith(".mp4"):
            raise HTTPException(415, "Pilih video MP4.")
        post_id = str(uuid4())
        path, name, _, _ = await video_service.save_upload(file, "social-" + post_id)
        title = name[:-4].replace("<", "").replace(">", "").replace("\n", " ").replace("\r", " ")
        row = SocialPost(id=post_id, source=name[:250], signature=signature(path),
                         content=Content(title=title[:100], caption="").model_dump())
        db.add(row)
        return commit(db, row)

    @api.get("/posts/{post_id}/video")
    def preview(post_id: str, db=Depends(get_db)):
        return FileResponse(media(db, load(db, post_id)), media_type="video/mp4",
                            headers={"Cache-Control": "private, no-store"})

    @api.put("/posts/{post_id}")
    def edit(post_id: str, payload: Edit, db=Depends(get_db)):
        row = load(db, post_id, payload.revision)
        if row.state != "draft":
            raise HTTPException(409, "Hanya draf yang bisa diedit.")
        row.content = payload.content.model_dump()
        row.content["targets"] = list(dict.fromkeys(payload.content.targets))
        row.due = payload.planned
        return commit(db, row)

    @api.post("/posts/{post_id}/send", status_code=202)
    def send(post_id: str, payload: Submit, db=Depends(get_db)):
        return enqueue(db, load(db, post_id, payload.revision), payload)

    @api.post("/posts/{post_id}/cancel")
    def cancel(post_id: str, revision: int, db=Depends(get_db)):
        row = load(db, post_id, revision)
        if row.state != "queued" or row.due <= time.time():
            raise HTTPException(409, "Pengiriman sudah dimulai.")
        row.state, row.deliveries, row.due = "draft", {}, None
        return commit(db, row)

    @api.post("/posts/{post_id}/check")
    def check(post_id: str, db=Depends(get_db)):
        row = load(db, post_id)
        if row.state != "finished":
            raise HTTPException(409, "Tunggu pengiriman selesai.")
        results = row.deliveries.copy()
        revision = row.revision
        db.rollback()
        for target, info in results.items():
            if info["state"] not in ("processing", "inbox"):
                continue
            account = oauth.current(target)
            if not account or account.id != info["account"]:
                info["message"] = "Hubungkan kembali akun yang sama."
                continue
            if not account.can_publish:
                info["message"] = FB_PUBLISH_REQUIRED
                continue
            try:
                info["state"] = providers.check(target, account, info["remote"])
                info.pop("message", None)
            except Exception:
                info["message"] = "Status belum tersedia. Periksa izin dan coba lagi."
        row = load(db, post_id, revision)
        row.deliveries = results
        return commit(db, row)

    @api.post("/posts/{post_id}/insights")
    def insights(post_id: str, platform: Platform | None = None, db=Depends(get_db)):
        row = load(db, post_id)
        if row.state != "finished":
            raise HTTPException(409, "Tunggu pengiriman selesai.")
        results = {key: dict(item) for key, item in row.deliveries.items()}
        revision = row.revision
        db.rollback()
        social_insights.synchronize({key: info for key, info in results.items() if not platform or key == platform})
        row = load(db, post_id, revision)
        for key, info in results.items():
            if platform and key != platform:
                continue
            if (info.get("profile") or {}).get("version") != performance.PROFILE_VERSION:
                profile = exported_hook(db, row)
                if profile:
                    info["profile"] = profile
            performance.observe(key, info)
        row.deliveries = results
        try:
            db.commit()
        except StaleDataError:
            raise HTTPException(409, "Postingan berubah. Periksa kembali.") from None
        return public(row)

    @api.put("/posts/{post_id}/retention")
    def retention(post_id: str, payload: Retention, db=Depends(get_db)):
        row = load(db, post_id, payload.revision)
        platform = payload.platform
        info = dict(row.deliveries.get(platform, {}))
        age = payload.age or performance.age_group(info)
        history = dict(info.get("observations", {}))
        if (row.state != "finished" or not row.render_id or not info.get("profile")
                or not performance.published(platform, info) or age not in history
                or not history[age].get("at")):
            raise HTTPException(409, "Perbarui statistik kiriman publik yang memenuhi syarat.")
        snapshot = dict(history[age])
        if payload.percent is None:
            snapshot.pop("retention", None)
            snapshot.pop("retention_at", None)
            snapshot.pop("entered_at", None)
        else:
            snapshot.update(retention=payload.percent, retention_at=snapshot["at"], entered_at=time.time())
        info["observations"] = {**history, age: snapshot}
        row.deliveries = {**row.deliveries, platform: info}
        return commit(db, row)

    @api.delete("/posts/{post_id}", status_code=204)
    def delete(post_id: str, revision: int, db=Depends(get_db)):
        row = load(db, post_id, revision)
        if row.state in ("queued", "sending"):
            raise HTTPException(409, "Batalkan jadwal atau tunggu pengiriman selesai.")
        path = None if row.render_id else local_file(row.id)
        db.delete(row)
        try:
            db.commit()
        except StaleDataError:
            raise HTTPException(409, "Postingan berubah. Muat ulang daftar.") from None
        if path:
            path.unlink(missing_ok=True)

    return api
