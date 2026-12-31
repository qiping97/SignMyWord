"""Sign-Speak: live recognition sessions and avatar videos."""

import logging
from pathlib import Path

import httpx
from signspeak import SignSpeakAPI, SignSpeakError, live_config

from . import ServiceError

log = logging.getLogger("signmyworld")


class SignSpeakSigning:
    mock = False

    def __init__(self, api_key: str):
        self._api = SignSpeakAPI(api_key)
        self._downloads = httpx.AsyncClient(timeout=60)

    async def close(self) -> None:
        await self._api.__aexit__()
        await self._downloads.aclose()

    async def live_secret(self) -> dict:
        """What the browser needs to open one WebRTC session. The secret key stays here."""
        try:
            minted = await self._api.create_client_secret(*live_config())
        except (SignSpeakError, httpx.HTTPError) as error:
            raise ServiceError(f"Sign recognition isn't available right now ({_reason(error)}).") from error
        return {"secret": minted["client_secret"]["value"], "ice_servers": minted["ice_servers"]}

    async def read_video(self, path: Path) -> tuple[str, float]:
        """What someone signs in a recorded video, and how many seconds it lasts."""
        file_id = None
        try:
            file_id = await self._api.upload(path)
            result = await self._api.translate(file_id)
        except (SignSpeakError, httpx.HTTPError) as error:
            raise ServiceError(f"This video couldn't be read ({_reason(error)}).") from error
        finally:
            if file_id:
                await self._forget(file_id)
        return (result.get("text") or "").strip(), (result.get("usage") or {}).get("input_seconds") or 0

    async def _forget(self, file_id: str) -> None:
        try:
            await self._api.delete_file(file_id)
        except (SignSpeakError, httpx.HTTPError):
            log.warning("Sign-Speak didn't delete an uploaded video")

    async def avatar_video(self, text: str) -> bytes:
        """An MP4 of the avatar signing `text`."""
        try:
            job = await self._api.generate(text)
            # The link is already signed; sending our key to the storage host would leak it.
            response = await self._downloads.get(job["output"]["url"])
            response.raise_for_status()
        except (SignSpeakError, httpx.HTTPError) as error:
            raise ServiceError(f"The avatar couldn't sign this ({_reason(error)}).") from error
        return response.content


class MockSigning:
    """Without a key, the browser makes up a sentence and there is no avatar video."""

    mock = True

    async def close(self) -> None:
        pass

    async def live_secret(self) -> dict:
        return {"mock": True}

    async def read_video(self, path: Path) -> tuple[str, float]:
        return "I played with my dog at the park.", 3

    async def avatar_video(self, text: str) -> bytes:
        raise ServiceError("Mock: add SIGN_SPEAK_API_KEY to see the avatar sign this.")


def _reason(error: Exception) -> str:
    return error.code if isinstance(error, SignSpeakError) else type(error).__name__
