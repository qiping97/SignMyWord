"""The whole API on mock services."""

import base64
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.models import Step, Story
from app.services import ServiceError
from app.store import Store
from app.storyteller import PhotoPlan, PicturePlan


@pytest.fixture
def settings(tmp_path):
    signs = tmp_path / "signs"
    signs.mkdir()
    for name in ("DOGsnap", "DOGslap", "HAPPY", "CAT", "CAN", "ICE-CREAMu"):
        (signs / f"{name}.gif").write_bytes(b"GIF89a")
    return Settings(sign_speak_key="", gemini_key="", use_google_cloud=False, runware_key="", access_code="", secure_cookies=False,
                    data_dir=tmp_path / "data", signbank_dir=signs)  # fmt: skip


@pytest.fixture
def client(settings):
    app.state.settings = settings
    with TestClient(app) as client:
        client.get("/api/config")  # sets the owner cookie
        yield client


def start(client, mode="visualize"):
    response = client.post("/api/stories", json={"mode": mode})
    assert response.status_code == 200, response.text
    return response.json()


def settle(client, story_id):
    """Wait for the background work on a story."""
    for _ in range(200):
        story = client.get(f"/api/stories/{story_id}").json()
        if not any(s["status"] == "drawing" or s["finding"] for s in story["steps"]):
            return story
        time.sleep(0.02)
    raise AssertionError("The story never settled")


def tell(client, story, text, source="sign"):
    response = client.post(f"/api/stories/{story['id']}/steps", json={"text": text, "source": source})
    assert response.status_code == 200, response.text
    return settle(client, story["id"])


def test_visualize_only_draws(client):
    story = tell(client, start(client), "I played with my dog.")
    [step] = story["steps"]
    assert step["status"] == "ready" and step["objects"] is None and step["text"] == "I played with my dog."
    assert client.get(f"/api/media/{step['media_id']}").headers["content-type"].startswith("image/svg")


def test_learn_makes_the_picture_interactive(client):
    [step] = tell(client, start(client, "learn"), "I played with my dog.")["steps"]
    dog = next(o for o in step["objects"] if o["word"] == "dog")
    assert 0 <= dog["x"] <= 1 and dog["x"] + dog["w"] <= 1.01
    found = client.get("/api/dictionary", params={"q": dog["word"]}).json()
    assert [s["id"] for s in found["signs"]] == ["DOGslap", "DOGsnap"]
    assert client.get("/api/dictionary/DOGsnap").content == b"GIF89a"


def test_a_saved_picture_can_be_reused_in_another_mode(client):
    story = tell(client, start(client), "I played with my dog.")
    url = f"/api/stories/{story['id']}"
    assert client.patch(url, json={"saved": True, "style": "comic"}).json()["saved"]
    assert client.get("/api/stories").json()[0]["saved"]
    source = {"story_id": story["id"], "step_id": story["steps"][0]["id"]}
    copy = client.post("/api/stories", json={"mode": "learn", "start_from": source}).json()
    copy = settle(client, copy["id"])
    assert copy["mode"] == "learn" and copy["style"] == "comic" and copy["steps"][0]["objects"] and not copy["saved"]
    assert client.get(url).json()["steps"][0]["objects"] is None  # the original is untouched
    client.delete(url)
    assert client.get(f"/api/media/{copy['steps'][0]['media_id']}").status_code == 200
    assert client.post("/api/stories", json={"mode": "learn", "start_from": source}).status_code == 404


def test_changing_the_style_redraws(client):
    story = tell(client, start(client), "I have a dog.")
    step = story["steps"][0]
    body = {"text": step["text"], "style": "photo"}
    assert client.put(f"/api/stories/{story['id']}/steps/{step['id']}", json=body).status_code == 200
    changed = settle(client, story["id"])
    assert changed["style"] == "photo" and changed["steps"][0]["media_id"] != step["media_id"]
    bad = client.patch(f"/api/stories/{story['id']}", json={"style": "ignore the rules"})
    assert bad.status_code == 422


def test_cocreate_continues_with_a_suggestion_or_signing(client):
    story = start(client, "cocreate")
    url = f"/api/stories/{story['id']}"
    assert client.post(f"{url}/suggestion", json={}).status_code == 409
    story = tell(client, story, "I have a dog.")
    first = client.post(f"{url}/suggestion", json={}).json()["text"]
    second = client.post(f"{url}/suggestion", json={"rejected": first}).json()["text"]
    assert first and second and first != second
    assert len(client.get(url).json()["steps"]) == 1  # an idea isn't part of the story yet
    story = tell(client, story, second + " It was fun.", "ai")
    story = tell(client, story, "A cat came.")
    assert [s["source"] for s in story["steps"]] == ["sign", "ai", "sign"]
    assert all(s["media_id"] and s["objects"] for s in story["steps"])


def test_correcting_a_sentence_redraws_only_its_picture(client):
    story = tell(client, tell(client, start(client, "cocreate"), "I have a dog."), "It slept.")
    first, second = story["steps"]
    response = client.put(f"/api/stories/{story['id']}/steps/{first['id']}", json={"text": "I have a cat."})
    assert response.status_code == 200
    changed = settle(client, story["id"])["steps"]
    assert changed[0]["text"] == "I have a cat." and changed[0]["media_id"] != first["media_id"]
    assert "cat" in [o["word"] for o in changed[0]["objects"]]
    assert changed[1] == second


def test_visitors_cannot_see_each_other(client):
    story = tell(client, start(client), "My secret dog.")
    media = f"/api/media/{story['steps'][0]['media_id']}"
    client.cookies.clear()
    client.get("/api/config")
    assert client.get(f"/api/stories/{story['id']}").status_code == 404
    assert client.get(media).status_code == 404
    assert client.delete(f"/api/stories/{story['id']}").status_code == 204
    assert client.get("/api/stories").json() == []


def test_deleting_removes_files(client, settings):
    story = tell(client, start(client), "A dog.")
    assert list((settings.data_dir / "media").iterdir())
    client.delete(f"/api/stories/{story['id']}")
    assert not list((settings.data_dir / "media").iterdir())


def test_access_code(settings):
    settings.access_code = "sunflower"
    app.state.settings = settings
    with TestClient(app) as client:
        assert client.get("/api/config").json()["entered"] is False
        assert client.get("/api/stories").status_code == 401
        assert client.post("/api/live").status_code == 401
        assert client.post("/api/enter", json={"code": "wrong"}).status_code == 403
        assert client.post("/api/enter", json={"code": "sunflower"}).status_code == 200
        assert client.get("/api/stories").status_code == 200


def test_unfinished_work_is_released_after_a_restart(tmp_path):
    store = Store(tmp_path)
    story = Story(mode="learn", steps=[Step(text="A dog.", source="sign")])
    store.save("owner", story)
    store.fail_unfinished()
    [step] = store.load("owner", story.id).steps
    assert step.status == "failed" and "restarted" in step.note


def test_avatar_mock_explains_itself(client):
    job = client.post("/api/avatar", json={"text": "Hello"}).json()
    time.sleep(0.1)
    assert "Mock" in client.get(f"/api/avatar/{job['id']}").json()["problem"]
    assert client.get("/api/avatar/..%2F..%2Fx/video").status_code == 404


def test_uploaded_video_is_read_and_not_kept(client, settings):
    mp4 = b"\0\0\0\x18ftypmp42" + b"0" * 100
    reading = client.post("/api/videos", files={"video": ("a.mp4", mp4)}).json()
    for _ in range(100):
        answer = client.get(f"/api/videos/{reading['id']}").json()
        if answer["ready"]:
            break
        time.sleep(0.02)
    assert answer["text"] and answer["problem"] is None
    assert client.get(f"/api/videos/{reading['id']}").status_code == 404
    assert not list((settings.data_dir / "media").iterdir())
    assert client.post("/api/videos", files={"video": ("a.mp4", b"not a video")}).status_code == 415


def test_signing_videos_are_saved_and_deleted_on_request(client, settings):
    webm = b"\x1a\x45\xdf\xa3" + b"0" * 100
    story = tell(client, start(client, "learn"), "I have a dog.")
    url, step = f"/api/stories/{story['id']}/clips", story["steps"][0]
    first = client.post(url, files={"clip": webm}, data={"step_id": step["id"]}).json()["steps"][0]["clip_id"]
    story = client.post(url, files={"clip": webm}, data={"step_id": step["id"]}).json()
    clip = story["steps"][0]["clip_id"]
    assert client.get(f"/api/media/{first}").status_code == 404  # replaced
    assert client.get(f"/api/media/{clip}").headers["content-type"] == "video/webm"
    story = client.post(url, files={"clip": webm}, data={"text": "dog"}).json()
    [practice] = story["practice"]
    assert practice["text"] == "dog"
    assert client.delete(f"{url}/{step['media_id']}").status_code == 404  # a picture isn't a clip
    client.delete(f"{url}/{clip}")
    story = client.delete(f"{url}/{practice['clip_id']}").json()
    assert story["steps"][0]["clip_id"] is None and story["practice"] == []
    assert len(list((settings.data_dir / "media").iterdir())) == 1  # only the picture
    assert client.post(url, files={"clip": b"nope"}).status_code == 415


def ask(client, story, message, **more):
    body = {"step_id": story["steps"][-1]["id"], "message": message, **more}
    response = client.post(f"/api/stories/{story['id']}/chat", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_helper_redraws_in_any_style_and_it_can_be_undone(client, settings):
    story = tell(client, start(client), "I have a dog.")
    before = story["steps"][0]
    assert ask(client, story, "Make it a Van Gogh painting")["story"]["steps"][0]["status"] == "drawing"
    changed = settle(client, story["id"])
    assert "van gogh" in changed["look"] and changed["steps"][0]["media_id"] != before["media_id"]
    undo = f"/api/stories/{story['id']}/steps/{before['id']}/undo"
    undone = client.post(undo).json()
    assert undone["steps"][0]["media_id"] == before["media_id"] and undone["look"] == ""
    assert client.get(f"/api/media/{before['media_id']}").status_code == 200
    assert "van gogh" in client.post(undo).json()["look"]  # and back again
    ask(client, story, "make it blue")
    settle(client, story["id"])
    assert len(list((settings.data_dir / "media").iterdir())) == 2  # only one step back is kept


def test_pictures_start_as_watercolor_and_the_helper_can_pick_another_of_our_styles(client):
    story = tell(client, start(client), "I have a dog.")
    assert story["style"] == "watercolor"
    ask(client, story, "make it blue")
    settle(client, story["id"])
    ask(client, story, "Make it Pixel")
    changed = settle(client, story["id"])
    assert changed["style"] == "pixel" and changed["look"] == ""


def test_a_photo_guides_the_picture_and_is_not_kept(client, settings, monkeypatch):
    services, seen = app.state.services, []

    async def plan(story, step, photo):
        seen.append((photo, step.photo_details))
        if len(seen) == 1:
            raise ServiceError("busy")
        kept = {"title": "Dog", "description": f"{step.text} {len(seen)}", "new_things": []}
        return PhotoPlan(**kept, photo_details="a small brown dog") if photo else PicturePlan(**kept)

    monkeypatch.setattr(services.storyteller, "plan", plan)
    story = start(client, "learn")
    url = f"/api/stories/{story['id']}/steps"
    body = {"text": "I have a dog.", "source": "sign"}
    for bad in ("not base64!", base64.b64encode(b"<svg>").decode()):
        assert client.post(url, json={**body, "photo": bad}).status_code == 415
    jpeg = b"\xff\xd8\xff photo"
    client.post(url, json={**body, "photo": base64.b64encode(jpeg).decode()})
    [step] = settle(client, story["id"])["steps"]
    assert step["status"] == "failed" and "photo" in step["note"]
    client.post(f"{url}/{step['id']}/retry")  # still has the photo
    assert settle(client, story["id"])["steps"][0]["status"] == "ready" and not services.photos
    client.put(f"{url}/{step['id']}", json={"text": "My dog ran."})
    settle(client, story["id"])
    assert seen == [(jpeg, ""), (jpeg, ""), (None, "a small brown dog")]
    assert all(jpeg not in f.read_bytes() for f in settings.data_dir.rglob("*") if f.is_file())


def test_only_a_changed_scene_is_planned_again(client, monkeypatch):
    storyteller, planned = app.state.services.storyteller, []
    plan = storyteller.plan

    async def counted(story, step, photo):
        planned.append(step.text)
        result = await plan(story, step, photo)
        return result.model_copy(update={"description": f"A scene: {step.text}"})

    monkeypatch.setattr(storyteller, "plan", counted)
    story = tell(client, start(client), "I have a dog.")
    url = f"/api/stories/{story['id']}/steps/{story['steps'][0]['id']}"
    client.put(url, json={"text": "I have a dog.", "style": "pixel"})
    assert settle(client, story["id"])["steps"][0]["description"] == "A scene: I have a dog." and len(planned) == 1
    client.put(url, json={"text": "I have a cat."})
    assert settle(client, story["id"])["steps"][0]["description"] == "A scene: I have a cat." and len(planned) == 2


def test_helper_offers_only_what_the_mode_has(client):
    story = tell(client, start(client), "I have a dog.")
    assert ask(client, story, "how do I sign dog?")["sign"] == ""
    story = tell(client, start(client, "learn"), "I have a dog.")
    assert ask(client, story, "how do I sign dog?")["sign"] == "dog" and not ask(client, story, "an idea?")["ideas"]
    story = tell(client, start(client, "cocreate"), "I have a dog.")
    answer = ask(client, story, "any idea?", history=[{"role": "helper", "text": "Hi"}], understood=["dog"])
    assert answer["ideas"] and len(answer["story"]["steps"]) == 1


def test_helper_knows_what_was_watched_and_practiced(client):
    story = tell(client, start(client, "learn"), "I have a dog.")
    text = ask(client, story, "How is my signing?", watched=["dog", "cat"], understood=["My dog ran."])["text"]
    assert "cat" in text and "My dog ran." in text


def test_searching_a_phrase_does_not_show_the_sign_for_its_last_word(client):
    def found(**params):
        return client.get("/api/dictionary", params=params).json()["signs"]

    assert found(q="Dogs") and found(q="the dog") and found(q="ice cream")
    assert not found(q="brown dog") and not found(q="watering can")  # never just the last word
