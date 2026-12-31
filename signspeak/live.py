"""A live recognition session: streams a video track over WebRTC and yields the API's events.

Python plays the part the browser plays in Sign-Speak's guide:
https://docs.sign-speak.com/guides/realtime
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator

import httpx
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription, VideoStreamTrack

from .api import SignSpeakAPI, SignSpeakError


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


class LiveSession:
    """Use as `async with LiveSession(api, track, *live_config()) as session:`.

    Wait for the `session.admitted` event before calling `start()`.
    """

    def __init__(self, api: SignSpeakAPI, track: VideoStreamTrack, config: dict, beta: list[str]):
        self._api = api
        self._track = track
        self._config = config
        self._beta = beta
        self._events: asyncio.Queue[dict] = asyncio.Queue()
        self._pc: RTCPeerConnection | None = None
        self._call_path: str | None = None

    async def __aenter__(self):
        try:
            await self._connect()
        except BaseException:
            await self._close()
            raise
        return self

    async def __aexit__(self, *exc):
        await self._close()

    async def _connect(self) -> None:
        minted = await self._api.create_client_secret(self._config, self._beta)
        self._secret = minted["client_secret"]["value"]
        ice_servers = [RTCIceServer(**server) for server in minted["ice_servers"]]

        self._pc = pc = RTCPeerConnection(RTCConfiguration(iceServers=ice_servers))
        self._channel = pc.createDataChannel("sign-speak-events")
        self._channel.on("message", lambda message: self._events.put_nowait(json.loads(message)))
        pc.on("connectionstatechange", self._on_connection_change)

        # The server reads the first media section as audio and the second as video,
        # so the offer needs an audio section even though we send no sound.
        pc.addTransceiver("audio")
        pc.addTrack(self._track)

        await pc.setLocalDescription(await pc.createOffer())  # also gathers all ICE candidates
        self._call_path, answer = await self._api.open_call(self._secret, pc.localDescription.sdp)
        await pc.setRemoteDescription(RTCSessionDescription(sdp=answer, type="answer"))

    def _on_connection_change(self) -> None:
        if self._pc.connectionState in ("failed", "closed"):
            error = {"code": "connection_failed", "message": "The WebRTC connection was lost."}
            self._events.put_nowait({"type": "error", "fatal": True, "error": error})

    async def _close(self) -> None:
        if self._call_path:
            try:
                await self._api.hang_up(self._secret, self._call_path)
            except (SignSpeakError, httpx.HTTPError):
                pass  # already ended; closing the connection below ends it too
        if self._pc:
            await self._pc.close()

    def _send(self, event_type: str) -> None:
        self._channel.send(json.dumps({"type": event_type, "event_id": str(uuid.uuid4())}))

    def start(self) -> None:
        """The person starts signing. Billing runs from here to `stop()`."""
        self._send("slr.start")

    def stop(self) -> None:
        """The person is done; `slr.transcript.done` follows with the final text."""
        self._send("slr.stop")

    async def events(self) -> AsyncIterator[dict]:
        """Yield events until the session ends. A fatal error raises SignSpeakError."""
        while True:
            event = await self._events.get()
            if event["type"] == "error" and event.get("fatal"):
                raise SignSpeakError(event["error"]["code"], event["error"]["message"])
            yield event
            if event["type"] == "session.ended":
                return
