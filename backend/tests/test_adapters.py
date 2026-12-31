"""The real adapters against canned answers in the shape the services document."""

import asyncio
import base64
import json

import httpx
import pytest

from app.models import Step, Story, Thing
from app.services import ServiceError
from app.services.gemini import Gemini
from app.services.pictures import RunwarePictures
from app.services.signing import SignSpeakSigning
from app.services.vision import GeminiVision
from app.storyteller import GeminiStoryteller, picture_prompt


def fake(client: httpx.AsyncClient, handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=client.base_url, headers=client.headers, transport=httpx.MockTransport(handler)
    )


def test_runware_request_and_errors():
    seen = {}

    def handler(request):
        seen["task"], seen["auth"] = json.loads(request.content)[0], request.headers["authorization"]
        if seen["task"]["seed"] == 2:
            return httpx.Response(400, json={"errors": [{"code": "invalidApiKey", "message": "secret details"}]})
        data = {"taskType": "imageInference", "imageBase64Data": base64.b64encode(b"jpg").decode()}
        return httpx.Response(200, json={"data": [data | {"NSFWContent": seen["task"]["seed"] == 3}]})

    pictures = RunwarePictures("key", "runware:100@1")
    pictures._http = fake(pictures._http, handler)
    assert asyncio.run(pictures.draw("a kite", 1)) == (b"jpg", "image/jpeg")
    assert seen["auth"] == "Bearer key" and seen["task"]["model"] == "runware:100@1"
    assert seen["task"]["width"] % 64 == 0 and seen["task"]["height"] % 64 == 0
    for seed in (2, 3):
        with pytest.raises(ServiceError):
            asyncio.run(pictures.draw("a kite", seed))


def test_gemini_vision_turns_boxes_into_fractions():
    found = {"objects": [
        {"label": "red kite", "word": "kite", "box_2d": [100, 200, 300, 600]},
        {"label": "broken", "word": "x", "box_2d": [1, 2]},
    ]}  # fmt: skip

    def handler(request):
        body = json.loads(request.content)
        assert body["store"] is False and "$ref" not in json.dumps(body)
        output = {"type": "model_output", "content": [{"type": "text", "text": json.dumps(found)}]}
        return httpx.Response(200, json={"steps": [{"type": "thought", "signature": "x"}, output]})

    gemini = Gemini("key", "gemini-helium")
    gemini._http = fake(gemini._http, handler)
    objects = asyncio.run(GeminiVision(gemini).look(b"jpg", "image/jpeg", "A {kite}."))
    assert len(objects) == 1
    kite = objects[0]
    assert (kite.x, kite.y) == (0.2, 0.1) and kite.w == pytest.approx(0.4) and kite.h == pytest.approx(0.2)


def test_gemini_plans_a_picture_and_the_looks_are_kept():
    asked = []

    def handler(request):
        asked.append(json.loads(request.content)["input"][0]["text"])
        plan = {"title": "Kite", "description": "Ana flies a kite.", "new_things": [{"name": "Ana", "look": "red coat"}]}
        output = {"type": "model_output", "content": [{"type": "text", "text": json.dumps(plan)}]}
        return httpx.Response(200, json={"steps": [output]})

    gemini = Gemini("key", "gemini-helium")
    gemini._http = fake(gemini._http, handler)
    steps = [Step(text=t, source="sign") for t in ("First.", "Second.", "Third.")]
    story = Story(mode="cocreate", steps=steps, things=[Thing(name="Bo", look="gray cat")])
    plan = asyncio.run(GeminiStoryteller(gemini).plan(story, steps[1]))
    assert "First." in asked[0] and "Third." not in asked[0]
    story.things += plan.new_things
    steps[1].description = plan.description
    prompt = picture_prompt(story, steps[1])
    assert prompt.startswith("Warm hand-painted") and "red coat" in prompt and "gray cat" not in prompt


def test_avatar_download_does_not_leak_the_key():
    def api(request):
        assert request.headers["authorization"] == "Bearer s8k_sk_x"
        body = json.loads(request.content)
        assert body["input"] == {"text": "Hello"}
        return httpx.Response(202, json={"id": "slggen_1", "status": "completed",
                                         "output": {"url": "https://files.example/video.mp4"}})  # fmt: skip

    def storage(request):
        assert "authorization" not in request.headers
        return httpx.Response(200, content=b"mp4")

    signing = SignSpeakSigning("s8k_sk_x")
    signing._api._http = httpx.AsyncClient(transport=httpx.MockTransport(api))
    signing._downloads = httpx.AsyncClient(transport=httpx.MockTransport(storage))
    assert asyncio.run(signing.avatar_video("Hello")) == b"mp4"


def test_gemini_on_google_cloud_signs_requests(monkeypatch):
    class Credentials:
        valid, token = False, None

        def refresh(self, _):
            self.valid, self.token = True, "token"

    monkeypatch.setattr(
        "app.services.gemini.service_account.Credentials.from_service_account_file", lambda *_, **__: Credentials()
    )

    def handler(request):
        assert request.url == "https://aiplatform.googleapis.com/v1/projects/p/locations/global/interactions"
        assert request.headers["authorization"] == "Bearer token"
        assert json.loads(request.content)["store"] is False
        output = {"type": "model_output", "content": [{"type": "text", "text": "{}"}]}
        return httpx.Response(200, json={"steps": [output]})

    gemini = Gemini.on_google_cloud("file.json", "p", "global", "gemini-helium")
    gemini._http = httpx.AsyncClient(
        base_url=gemini._http.base_url, auth=gemini._http.auth, transport=httpx.MockTransport(handler)
    )
    assert asyncio.run(gemini.json([], {})) == "{}"


@pytest.mark.parametrize("works", [True, False])
def test_uploaded_video_is_deleted_from_sign_speak(tmp_path, works):
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path))
        if request.method == "DELETE":
            return httpx.Response(204)
        if request.url.path.endswith("/files"):
            return httpx.Response(201, json={"id": "file_1", "status": "ready"})
        if not works:
            return httpx.Response(422, json={"error": {"code": "unsupported_media", "message": "x"}})
        done = {"id": "job_1", "status": "completed", "text": "I have a dog.", "usage": {"input_seconds": 4}}
        return httpx.Response(202, json=done)

    path = tmp_path / "video"
    path.write_bytes(b"video")
    signing = SignSpeakSigning("key")
    signing._api._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    if works:
        assert asyncio.run(signing.read_video(path)) == ("I have a dog.", 4)
    else:
        with pytest.raises(ServiceError):
            asyncio.run(signing.read_video(path))
    assert calls[-1] == ("DELETE", "/v1/files/file_1")
