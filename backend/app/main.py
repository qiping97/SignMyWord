"""The web server: the JSON API under /api, and the built frontend."""

import asyncio
import base64
import hashlib
import hmac
import logging
import re
import tempfile
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .assistant import GeminiAssistant, MockAssistant, Question
from .config import ROOT, Settings, load_settings
from .limits import Limits
from .models import Mode, PracticeClip, Step, Story, Style, Version, new_id
from .services import ServiceError
from .services.dictionary import Dictionary, LookupResult
from .services.gemini import Gemini
from .services.pictures import MockPictures, RunwarePictures
from .services.signing import MockSigning, SignSpeakSigning
from .services.vision import GeminiVision, MockVision
from .store import Store, StoryGone
from .storyteller import STYLES, GeminiStoryteller, MockStoryteller, PhotoPlan, picture_prompt

log = logging.getLogger("signmyworld")
VIDEO_LIMIT = 200 * 1024 * 1024  # about three minutes from a phone
PHOTOS_WAITING = 20
YEAR = 365 * 24 * 3600


def make_gemini(settings: Settings) -> Gemini | None:
    if settings.use_google_cloud:
        path = ROOT / settings.google_credentials
        if not path.is_file() or not settings.google_project:
            raise RuntimeError("Google Cloud needs GOOGLE_APPLICATION_CREDENTIALS and GOOGLE_CLOUD_PROJECT in .env.")
        return Gemini.on_google_cloud(
            str(path), settings.google_project, settings.google_location, settings.gemini_model
        )
    return Gemini(settings.gemini_key, settings.gemini_model) if settings.gemini_key else None


class Services:
    """Everything the requests share. A service without a key gets its mock."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.store = Store(settings.data_dir)
        self.store.fail_unfinished()
        self.dictionary = Dictionary(settings.signbank_dir)
        self.limits = Limits()
        self.signing = SignSpeakSigning(settings.sign_speak_key) if settings.sign_speak_key else MockSigning()
        self.pictures = (
            RunwarePictures(settings.runware_key, settings.runware_model) if settings.runware_key else MockPictures()
        )
        self.gemini = make_gemini(settings)
        self.storyteller = GeminiStoryteller(self.gemini) if self.gemini else MockStoryteller()
        self.assistant = GeminiAssistant(settings) if self.gemini else MockAssistant()
        self.vision = GeminiVision(self.gemini) if self.gemini else MockVision()
        self.avatar_dir = settings.data_dir / "avatar"
        self.avatar_dir.mkdir(parents=True, exist_ok=True)
        self.avatar_jobs: dict[str, str] = {}  # id -> "working", or what went wrong
        self.readings: dict[tuple[str, str], dict | None] = {}  # (owner, id) -> the result, None while working
        self.photos: dict[str, bytes] = {}  # step id -> the photo shared with it, only until its picture is planned
        self._tasks: set[asyncio.Task] = set()

    def run(self, work) -> None:
        """Run a coroutine in the background, keeping a reference so it isn't lost."""
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        for service in (self.signing, self.pictures, self.gemini):
            if service:
                await service.close()
        self.store.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.services = Services(getattr(app.state, "settings", None) or load_settings())
    yield
    await app.state.services.close()


app = FastAPI(title="SignMyWorld", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


# Every endpoint is async: they share one database connection, which must stay on one thread.

# --- Who is asking ---


def get_services(request: Request) -> Services:
    return request.app.state.services


Shared = Annotated[Services, Depends(get_services)]


def _pass_for(code: str) -> str:
    return hashlib.sha256(f"signmyworld:{code}".encode()).hexdigest()


def _may_enter(services: Services, access: str | None) -> bool:
    code = services.settings.access_code
    return not code or hmac.compare_digest(access or "", _pass_for(code))


def _set_cookie(response: Response, services: Services, name: str, value: str) -> None:
    response.set_cookie(
        name, value, max_age=YEAR, httponly=True, samesite="lax", secure=services.settings.secure_cookies
    )


def get_owner(services: Shared, access: Annotated[str | None, Cookie()] = None,
              owner: Annotated[str | None, Cookie()] = None) -> str:  # fmt: skip
    """The browser's id. Stories belong to it, so visitors can't see each other's."""
    if not _may_enter(services, access):
        raise HTTPException(401, "Enter the access code first.")
    if not owner or not re.fullmatch(r"[0-9a-f]{32}", owner):
        raise HTTPException(401, "Reload the page to start.")
    return owner


Owner = Annotated[str, Depends(get_owner)]


@app.exception_handler(ServiceError)
async def service_error(_: Request, error: ServiceError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 502)


@app.exception_handler(StoryGone)
async def gone(_: Request, error: StoryGone) -> JSONResponse:
    return JSONResponse({"detail": "This story no longer exists."}, 404)


@app.get("/api/config")
async def config(services: Shared, response: Response, access: Annotated[str | None, Cookie()] = None,
           owner: Annotated[str | None, Cookie()] = None) -> dict:  # fmt: skip
    if not owner:
        _set_cookie(response, services, "owner", uuid.uuid4().hex)
    return {
        "entered": _may_enter(services, access),
        "mocks": {
            "recognition": services.signing.mock,
            "avatar": services.signing.mock,
            "pictures": services.pictures.mock,
            "storyteller": services.storyteller.mock,
        },
    }


class EnterRequest(BaseModel):
    code: str = Field(max_length=200)


@app.post("/api/enter")
async def enter(body: EnterRequest, services: Shared, response: Response) -> dict:
    code = services.settings.access_code
    if code and not hmac.compare_digest(body.code.strip().encode(), code.encode()):
        await asyncio.sleep(1)  # slows down guessing
        raise HTTPException(403, "That code isn't right.")
    _set_cookie(response, services, "access", _pass_for(code))
    return {"entered": True}


# --- Stories ---


class Source(BaseModel):
    story_id: str
    step_id: str


class NewStory(BaseModel):
    mode: Mode
    start_from: Source | None = None  # a picture to reuse


@app.post("/api/stories")
async def create_story(body: NewStory, services: Shared, owner: Owner) -> Story:
    """An empty story, or one that starts with a copy of an earlier picture."""
    story = Story(mode=body.mode)
    step = None
    if body.start_from:
        source = services.store.load(owner, body.start_from.story_id)
        original = source and source.step(body.start_from.step_id)
        media = original and original.media_id and services.store.media(owner, original.media_id)
        if not media:
            raise HTTPException(404, "This picture no longer exists.")
        story.title, story.style, story.seed, story.things = source.title, source.style, source.seed, source.things
        story.look = source.look
        step = original.model_copy(update={"id": new_id(), "note": None, "clip_id": None, "previous": None, "status": "ready"})
        # Its own copy of the file, so deleting either story leaves the other whole.
        step.media_id = services.store.add_media(owner, story.id, media.path.read_bytes(), media.mime)
        step.finding = story.mode != "visualize" and step.objects is None
        story.steps = [step]
    services.store.save(owner, story)
    if step and step.finding:
        services.run(_find_objects(services, owner, story.id, step.id))
    return story


class StorySummary(BaseModel):
    id: str
    title: str
    mode: Mode
    saved: bool
    updated_at: float
    steps: list[Step]


@app.get("/api/stories")
async def list_stories(services: Shared, owner: Owner) -> list[StorySummary]:
    return [
        StorySummary(
            id=s.id, title=s.title, mode=s.mode, saved=s.saved, updated_at=s.updated_at,
            steps=[step for step in s.steps if step.media_id],
        )
        for s in services.store.list(owner)
        if s.steps
    ]


@app.get("/api/stories/{story_id}")
async def get_story(story_id: str, services: Shared, owner: Owner) -> Story:
    story = services.store.load(owner, story_id)
    if story is None:
        raise StoryGone
    return story


class StoryChange(BaseModel):
    style: Style | None = None  # for pictures drawn from now on
    saved: bool | None = None


@app.patch("/api/stories/{story_id}")
async def change_story(story_id: str, body: StoryChange, services: Shared, owner: Owner) -> Story:
    async with services.store.edit(owner, story_id) as story:
        if body.style:
            story.style, story.look = body.style, ""
        story.saved = story.saved if body.saved is None else body.saved
    return story


@app.delete("/api/stories/{story_id}", status_code=204)
async def delete_story(story_id: str, services: Shared, owner: Owner) -> None:
    await services.store.delete(owner, story_id)


# --- Steps: one sentence, one picture ---


class Sentence(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class NewStep(Sentence):
    source: Literal["sign", "ai"]
    photo: str = Field(default="", max_length=3_000_000)  # an optional JPEG in base64, showing what the sentence is about


@app.post("/api/stories/{story_id}/steps")
async def add_step(story_id: str, body: NewStep, services: Shared, owner: Owner) -> Story:
    step = Step(text=body.text.strip(), source=body.source)
    photo = _photo(body.photo)
    async with services.store.edit(owner, story_id) as story:
        if any(s.status == "drawing" for s in story.steps):
            raise HTTPException(409, "The last picture is still being drawn.")
        services.limits.spend(owner, "picture")
        story.steps.append(step)
    if photo:
        while len(services.photos) >= PHOTOS_WAITING:  # left from drawings that failed
            services.photos.pop(next(iter(services.photos)))
        services.photos[step.id] = photo
    services.run(_draw(services, owner, story_id, step.id))
    return story


def _photo(text: str) -> bytes | None:
    if not text:
        return None
    try:
        data = base64.b64decode(text, validate=True)
    except ValueError:
        data = b""
    if not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(415, "This photo can't be used. Please try a JPG or PNG.")
    return data


def _step(story: Story, step_id: str) -> Step:
    step = story.step(step_id)
    if step is None:
        raise HTTPException(404, "This step doesn't exist.")
    if step.status == "drawing" or step.finding:
        raise HTTPException(409, "This picture is still being worked on.")
    return step


class StepChange(Sentence):
    style: Style | None = None


@app.put("/api/stories/{story_id}/steps/{step_id}")
async def change_step(story_id: str, step_id: str, body: StepChange, services: Shared, owner: Owner) -> Story:
    """Correct a sentence or pick another style, and redraw the picture."""
    async with services.store.edit(owner, story_id) as story:
        step = _step(story, step_id)
        _start_redraw(services, owner, story, step)
        step.text = body.text.strip()
        if body.style:
            story.style, story.look = body.style, ""
    services.run(_draw(services, owner, story_id, step_id))
    return story


def _version(story: Story, step: Step) -> Version | None:
    if not step.media_id:
        return None
    kept = step.model_dump(include={"text", "description", "media_id", "objects", "wish"})
    return Version(**kept, style=story.style, look=story.look)


def _start_redraw(services: Services, owner: str, story: Story, step: Step) -> None:
    """Keep the current picture for undo, and make room for a new one."""
    services.limits.spend(owner, "picture")
    if current := _version(story, step):
        if step.previous:
            services.store.remove_media(owner, step.previous.media_id)
        step.previous = current
    step.status, step.note, step.media_id, step.objects = "drawing", None, None, None


@app.post("/api/stories/{story_id}/steps/{step_id}/undo")
async def undo_redraw(story_id: str, step_id: str, services: Shared, owner: Owner) -> Story:
    """Go back to the picture before the last redraw. Undoing twice brings the redraw back."""
    async with services.store.edit(owner, story_id) as story:
        step = _step(story, step_id)
        if step.previous is None:
            raise HTTPException(409, "There is nothing to undo.")
        earlier, step.previous = step.previous, _version(story, step)
        step.text, step.description, step.wish = earlier.text, earlier.description, earlier.wish
        step.media_id, step.objects = earlier.media_id, earlier.objects
        story.style, story.look = earlier.style, earlier.look
        step.status, step.note = "ready", None
    return story


@app.post("/api/stories/{story_id}/steps/{step_id}/retry")
async def retry_step(story_id: str, step_id: str, services: Shared, owner: Owner) -> Story:
    """Try again whatever failed: drawing the picture, or finding the things in it."""
    async with services.store.edit(owner, story_id) as story:
        step = _step(story, step_id)
        services.limits.spend(owner, "picture")
        step.note = None
        if step.media_id:
            step.finding = True
        else:
            step.status = "drawing"
    work = _find_objects if step.media_id else _draw
    services.run(work(services, owner, story_id, step_id))
    return story


@app.post("/api/stories/{story_id}/clips")
async def save_clip(story_id: str, services: Shared, owner: Owner, clip: Annotated[UploadFile, File()],
                    step_id: Annotated[str, Form()] = "",
                    text: Annotated[str, Form(max_length=4000)] = "") -> Story:  # fmt: skip
    """Keep a signing video, with a step or as practice. The page sends one only when the user asks to."""
    data = await _read(clip, VIDEO_LIMIT)
    mime = _video_type(data)
    if not mime:
        raise HTTPException(415, "This video format can't be saved.")
    async with services.store.edit(owner, story_id) as story:
        step = story.step(step_id)
        if step_id and step is None:
            raise HTTPException(404, "This step doesn't exist.")
        services.limits.spend(owner, "clip")
        clip_id = services.store.add_media(owner, story_id, data, mime)
        if step is None:
            story.practice.append(PracticeClip(clip_id=clip_id, text=text))
        else:
            if step.clip_id:
                services.store.remove_media(owner, step.clip_id)
            step.clip_id = clip_id
    return story


@app.delete("/api/stories/{story_id}/clips/{clip_id}")
async def delete_clip(story_id: str, clip_id: str, services: Shared, owner: Owner) -> Story:
    async with services.store.edit(owner, story_id) as story:
        kept = [s.clip_id for s in story.steps] + [p.clip_id for p in story.practice]
        if clip_id not in kept:
            raise HTTPException(404, "This video doesn't exist.")
        for step in story.steps:
            if step.clip_id == clip_id:
                step.clip_id = None
        story.practice = [p for p in story.practice if p.clip_id != clip_id]
        services.store.remove_media(owner, clip_id)
    return story


class Rejected(BaseModel):
    rejected: str = Field(default="", max_length=4000)


@app.post("/api/stories/{story_id}/suggestion")
async def suggest(story_id: str, body: Rejected, services: Shared, owner: Owner) -> Sentence:
    """An idea for the next sentence. It joins the story only when the user adds it."""
    story = services.store.load(owner, story_id)
    if story is None:
        raise StoryGone
    if not story.steps:
        raise HTTPException(409, "Sign the first sentence yourself.")
    services.limits.spend(owner, "suggest")
    text = await services.storyteller.suggest(story, body.rejected)
    if not text:
        raise ServiceError("No idea came back. Please try again.")
    return Sentence(text=text)


# --- The helper ---


class ChatLine(BaseModel):
    role: Literal["user", "helper"]
    text: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    step_id: str
    message: str = Field(min_length=1, max_length=1000)
    history: list[ChatLine] = Field(default=[], max_length=20)  # the page keeps it; it isn't stored
    understood: list[Annotated[str, Field(max_length=4000)]] = Field(default=[], max_length=20)
    watched: list[Annotated[str, Field(max_length=300)]] = Field(default=[], max_length=20)


class ChatReply(BaseModel):
    text: str
    sign: str  # show this in ASL
    ideas: list[str]  # possible next sentences
    story: Story


@app.post("/api/stories/{story_id}/chat")
async def chat(story_id: str, body: ChatRequest, services: Shared, owner: Owner) -> ChatReply:
    story = services.store.load(owner, story_id)
    if story is None:
        raise StoryGone
    step = _step(story, body.step_id)
    services.limits.spend(owner, "chat")
    media = services.store.media(owner, step.media_id) if step.media_id else None
    picture = (media.path.read_bytes(), media.mime) if media and media.mime == "image/jpeg" else None
    history = [(line.role, line.text) for line in body.history]
    answer = await services.assistant.reply(
        story, step, Question(body.message, history, body.understood, body.watched, picture)
    )
    if answer.redraw:
        async with services.store.edit(owner, story_id) as story:
            step = _step(story, body.step_id)
            _start_redraw(services, owner, story, step)
            step.wish, step.variant = answer.change, step.variant + 1
            named = answer.style.lower()
            if named in STYLES:
                story.style, story.look = named, ""
            elif answer.style:
                story.look = answer.style
        services.run(_draw(services, owner, story_id, step.id))
    return ChatReply(text=answer.text, sign=answer.sign, ideas=answer.ideas, story=story)


async def _draw(services: Services, owner: str, story_id: str, step_id: str) -> None:
    try:
        story = services.store.load(owner, story_id)
        if story is None:
            return
        step = story.step(step_id)
        photo = services.photos.get(step_id)
        before = step.previous
        planned = step.description not in ("", step.text)
        plan = None
        # Another style shows the same scene, so planning it again would only take time.
        same_scene = before and planned and (before.text, before.wish) == (step.text, step.wish)
        if not same_scene:
            try:
                plan = await services.storyteller.plan(story, step, photo)
                services.photos.pop(step_id, None)
            except ServiceError as error:
                if photo:  # drawing without it would ignore what the user shared, so let them try again
                    async with services.store.edit(owner, story_id) as story:
                        step = story.step(step_id)
                        step.status, step.note = "failed", "Your photo couldn't be read just now."
                    return
                log.warning("Drawing the sentence as it is: %s", error)
        async with services.store.edit(owner, story_id) as story:
            step = story.step(step_id)
            if not same_scene:
                step.description = plan.description if plan else step.text
            if plan:
                if isinstance(plan, PhotoPlan):
                    step.photo_details = plan.photo_details
                known = {t.name.lower() for t in story.things}
                story.things += [t for t in plan.new_things if t.name.lower() not in known]
                if step is story.steps[0]:
                    story.title = plan.title[:80]
            elif step is story.steps[0]:
                story.title = step.text[:40]
        try:
            data, mime = await services.pictures.draw(picture_prompt(story, step), story.seed + step.variant)
        except ServiceError as error:
            async with services.store.edit(owner, story_id) as story:
                step = story.step(step_id)
                step.status, step.note = "failed", str(error)
            return
        async with services.store.edit(owner, story_id) as story:
            step = story.step(step_id)
            step.media_id = services.store.add_media(owner, story_id, data, mime)
            step.status, step.finding = "ready", story.mode != "visualize"
            finding = step.finding
    except StoryGone:
        return
    except Exception:
        log.exception("Drawing failed")
        await _give_up(services, owner, story_id, step_id)
        return
    if finding:
        await _find_objects(services, owner, story_id, step_id)


async def _find_objects(services: Services, owner: str, story_id: str, step_id: str) -> None:
    try:
        story = services.store.load(owner, story_id)
        if story is None:
            return
        step = story.step(step_id)
        media = services.store.media(owner, step.media_id)
        objects, note = None, None
        try:
            objects = await services.vision.look(media.path.read_bytes(), media.mime, step.text)
        except ServiceError as error:
            note = str(error)
        async with services.store.edit(owner, story_id) as story:
            step = story.step(step_id)
            step.finding, step.objects, step.note = False, objects, note
    except StoryGone:
        return
    except Exception:
        log.exception("Finding objects failed")
        await _give_up(services, owner, story_id, step_id)


async def _give_up(services: Services, owner: str, story_id: str, step_id: str) -> None:
    """After an unexpected error, leave the story usable."""
    try:
        async with services.store.edit(owner, story_id) as story:
            step = story.step(step_id)
            step.status, step.finding = "ready" if step.media_id else "failed", False
            step.note = "Something went wrong. Please try again."
    except StoryGone:
        pass


# --- Language support ---


@app.get("/api/dictionary")
async def look_up(q: str, services: Shared, owner: Owner) -> LookupResult:
    return services.dictionary.lookup(q[:300])


@app.get("/api/dictionary/{sign_id}")
async def sign_gif(sign_id: str, services: Shared, owner: Owner) -> FileResponse:
    path = services.dictionary.path(sign_id)
    if path is None:
        raise HTTPException(404, "This sign isn't in the dictionary.")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=604800"})


class AvatarRequest(BaseModel):
    text: str = Field(min_length=1, max_length=300)


@app.post("/api/avatar")
async def request_avatar(body: AvatarRequest, services: Shared, owner: Owner) -> dict:
    """Start an avatar video. The same sentence is only made, and paid for, once."""
    text = " ".join(body.text.split())
    avatar_id = hashlib.sha256(text.encode()).hexdigest()
    ready = (services.avatar_dir / f"{avatar_id}.mp4").exists()
    if not ready and services.avatar_jobs.get(avatar_id) != "working":
        services.limits.spend(owner, "avatar")
        services.avatar_jobs[avatar_id] = "working"
        services.run(_make_avatar(services, avatar_id, text))
    return {"id": avatar_id, "ready": ready}


async def _make_avatar(services: Services, avatar_id: str, text: str) -> None:
    try:
        async with asyncio.timeout(180):
            video = await services.signing.avatar_video(text)
        path = services.avatar_dir / f"{avatar_id}.mp4"
        path.with_suffix(".part").write_bytes(video)
        path.with_suffix(".part").rename(path)
        services.avatar_jobs.pop(avatar_id, None)
    except ServiceError as error:
        services.avatar_jobs[avatar_id] = str(error)
    except TimeoutError:
        services.avatar_jobs[avatar_id] = "The avatar is taking too long. Please try again."
    except Exception:
        log.exception("Avatar failed")
        services.avatar_jobs[avatar_id] = "The avatar couldn't sign this."


@app.get("/api/avatar/{avatar_id}")
async def avatar_status(avatar_id: str, services: Shared, owner: Owner) -> dict:
    job = services.avatar_jobs.get(avatar_id)
    ready = job is None and _avatar_path(services, avatar_id) is not None
    if job is None and not ready:
        raise HTTPException(404, "Ask for this video again.")
    return {"id": avatar_id, "ready": ready, "problem": job if job not in (None, "working") else None}


@app.get("/api/avatar/{avatar_id}/video")
async def avatar_video(avatar_id: str, services: Shared, owner: Owner) -> FileResponse:
    path = _avatar_path(services, avatar_id)
    if path is None:
        raise HTTPException(404, "This video isn't ready.")
    return FileResponse(path, media_type="video/mp4")


def _avatar_path(services: Services, avatar_id: str):
    path = services.avatar_dir / f"{avatar_id}.mp4"
    return path if re.fullmatch(r"[0-9a-f]{64}", avatar_id) and path.exists() else None


@app.post("/api/live")
async def live(services: Shared, owner: Owner) -> dict:
    """A one-time secret for the browser to open a recognition session with."""
    services.limits.spend(owner, "live")
    return await services.signing.live_secret()


@app.post("/api/videos")
async def read_video(services: Shared, owner: Owner, video: Annotated[UploadFile, File()]) -> dict:
    """Start recognizing a recorded video. Ask for the result with the id."""
    data = await _read(video, VIDEO_LIMIT)
    if not _video_type(data):
        raise HTTPException(415, "Please use an MP4, MOV or WebM video.")
    services.limits.spend(owner, "video")
    reading_id = uuid.uuid4().hex
    services.readings[owner, reading_id] = None
    services.run(_read_signs(services, owner, reading_id, data))
    return {"id": reading_id}


async def _read_signs(services: Services, owner: str, reading_id: str, data: bytes) -> None:
    text, seconds, problem = "", 0, None
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "video"
            await asyncio.to_thread(path.write_bytes, data)
            async with asyncio.timeout(600):
                text, seconds = await services.signing.read_video(path)
        if not text:
            problem = "No signs were recognized. Try a video where the hands and face are easy to see."
    except ServiceError as error:
        problem = str(error)
    except TimeoutError:
        problem = "Reading this video took too long. Try a shorter one."
    except Exception:
        log.exception("Reading a video failed")
        problem = "This video couldn't be read."
    services.readings[owner, reading_id] = {"text": text, "seconds": seconds, "problem": problem}


@app.get("/api/videos/{reading_id}")
async def reading(reading_id: str, services: Shared, owner: Owner) -> dict:
    if (owner, reading_id) not in services.readings:
        raise HTTPException(404, "Please upload this video again.")
    result = services.readings[owner, reading_id]
    if result is None:
        return {"ready": False}
    del services.readings[owner, reading_id]
    return {"ready": True, **result}


@app.get("/api/media/{media_id}")
async def media(media_id: str, services: Shared, owner: Owner) -> FileResponse:
    found = services.store.media(owner, media_id)
    if found is None:
        raise HTTPException(404, "Not found.")
    return FileResponse(
        found.path,
        media_type=found.mime,
        headers={"Cache-Control": "private, max-age=604800", "X-Content-Type-Options": "nosniff"},
    )


async def _read(upload: UploadFile, limit: int) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"This file is too big. The limit is {limit // 1024 // 1024} MB.")
    return data


def _video_type(data: bytes) -> str | None:
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    return "video/mp4" if data[4:8] == b"ftyp" else None  # also .mov from a phone


# --- The frontend, last so it doesn't shadow the API ---

_dist = Settings().frontend_dir
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True))
