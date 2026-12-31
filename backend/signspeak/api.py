"""The Sign-Speak HTTP endpoints we use. Docs: https://docs.sign-speak.com"""

import asyncio
import os
import uuid
from pathlib import Path

import httpx
from dotenv import load_dotenv

BASE_URL = "https://api.sign-speak.com/v1"
POLL_SECONDS = 1.0


class SignSpeakError(Exception):
    """An error reported by the API. Branch on `code`; `message` is for people."""

    def __init__(self, code: str, message: str, request_id: str | None = None):
        self.code = code
        self.request_id = request_id
        super().__init__(f"{code}: {message}" + (f" ({request_id})" if request_id else ""))


def live_config(
    model: str = "iris.5.glance", interim_model: str = "iris.5.glimpse", hands_free: bool = False
) -> tuple[dict, list[str]]:
    """Session config for live captions, and the preview features it needs.

    The fast interim model shows words early; `model` then locks each phrase in.
    `hands_free` lets the API detect when signing starts and stops. It costs extra
    for every connected minute.
    """
    slr = {
        "model": model,
        "interim": {"model": interim_model, "rate_hz": 3},
        "fps": 30,
        "continuous": True,
    }
    beta = ["slr-continuous"]
    if hands_free:
        slr["sign_activity_detection"] = {"enabled": True, "autotrigger": True}
        beta.append("sign-activity-detection")
    return {"modalities": ["slr"], "slr": slr}, beta


class SignSpeakAPI:
    def __init__(self, api_key: str | None = None):
        load_dotenv()
        api_key = api_key or os.getenv("SIGN_SPEAK_API_KEY")
        if not api_key:
            raise SignSpeakError("missing_api_key", "Set SIGN_SPEAK_API_KEY in .env (see .env.example).")
        self._auth = {"Authorization": f"Bearer {api_key}"}
        self._http = httpx.AsyncClient(timeout=httpx.Timeout(30, write=300))

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self._http.aclose()

    async def _request(self, method: str, path: str, *, headers: dict | None = None, **kwargs) -> httpx.Response:
        response = await self._http.request(
            method, httpx.URL(BASE_URL + "/").join(path), headers=self._auth | (headers or {}), **kwargs
        )
        if response.is_error:
            try:
                body = response.json()
                error = body["error"]
                raise SignSpeakError(error["code"], error["message"], body.get("request_id"))
            except (ValueError, KeyError, TypeError):
                raise SignSpeakError(f"http_{response.status_code}", response.text[:300]) from None
        return response

    # --- Video file -> text, as a background job ---

    async def upload(self, path: str | Path) -> str:
        """Upload a video and return its file id once Sign-Speak has checked it."""
        with open(path, "rb") as f:
            # `purpose` has to come before `file`; httpx sends `data` fields first.
            response = await self._request("POST", "files", data={"purpose": "input"}, files={"file": f})
        file = response.json()
        while file["status"] == "processing":
            await asyncio.sleep(POLL_SECONDS)
            file = (await self._request("GET", f"files/{file['id']}")).json()
        if file["status"] == "rejected":
            raise SignSpeakError(file["error"]["code"], file["error"]["message"])
        return file["id"]

    async def delete_file(self, file_id: str) -> None:
        await self._request("DELETE", f"files/{file_id}")

    async def translate(self, file_id: str, model: str = "iris.5.glance") -> dict:
        """Translate an uploaded video. The result has `text` and timed `segments`."""
        response = await self._request(
            "POST",
            "sign/translations",
            json={"model": model, "input": {"file_id": file_id}},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        return await self._finish("sign/translations", response.json())

    # --- Text -> signing avatar video, as a background job ---

    async def generate(self, text: str, model: str = "slg.3.md", avatar: str = "default-female") -> dict:
        """Make a video of an avatar signing `text`. `output.url` is a short-lived download link."""
        response = await self._request(
            "POST",
            "sign/generations",
            json={"model": model, "input": {"text": text}, "avatar": avatar},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        return await self._finish("sign/generations", response.json())

    async def _finish(self, path: str, job: dict) -> dict:
        while job["status"] in ("queued", "in_progress"):
            await asyncio.sleep(POLL_SECONDS)
            job = (await self._request("GET", f"{path}/{job['id']}")).json()
        if job["status"] != "completed":
            error = job.get("error") or {}
            raise SignSpeakError(error.get("code", job["status"]), error.get("message", "The job did not finish."))
        return job

    # --- Real-time sessions (used by LiveSession) ---

    async def create_client_secret(self, session: dict, beta: list[str]) -> dict:
        """Mint a short-lived secret that opens one real-time call with this config."""
        headers = {"Sign-Speak-Beta": ", ".join(beta)} if beta else {}
        response = await self._request("POST", "realtime/client_secrets", json={"session": session}, headers=headers)
        return response.json()

    async def open_call(self, client_secret: str, sdp_offer: str) -> tuple[str, str]:
        """Send the WebRTC offer. Returns the call's path and the SDP answer."""
        response = await self._request(
            "POST",
            "realtime/calls",
            content=sdp_offer,
            headers={"Authorization": f"Bearer {client_secret}", "Content-Type": "application/sdp"},
        )
        return response.headers["Location"], response.text

    async def hang_up(self, client_secret: str, call_path: str) -> None:
        await self._request("DELETE", call_path, headers={"Authorization": f"Bearer {client_secret}"})
