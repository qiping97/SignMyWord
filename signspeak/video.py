"""Video sources that can be streamed over WebRTC: the camera, or a file played in real time."""

import asyncio
import time
from collections.abc import Callable

import cv2
import numpy as np
from aiortc import VideoStreamTrack
from av import VideoFrame

# Sign-Speak recommends about 640x480: much faster than 1080p, at similar accuracy.
MAX_WIDTH, MAX_HEIGHT = 640, 480


def _fit(image: np.ndarray) -> np.ndarray:
    """Shrink to fit the maximum size, keeping the shape. Encoders need even sides."""
    height, width = image.shape[:2]
    scale = min(MAX_WIDTH / width, MAX_HEIGHT / height, 1)
    size = (int(width * scale) // 2 * 2, int(height * scale) // 2 * 2)
    return image if size == (width, height) else cv2.resize(image, size, interpolation=cv2.INTER_AREA)


class _CaptureTrack(VideoStreamTrack):
    """Sends about 30 frames a second. `latest` is the last frame sent, for a preview."""

    def __init__(self, source: int | str, error: str):
        super().__init__()
        self._capture = cv2.VideoCapture(source)
        self.latest: np.ndarray | None = None
        self.on_frame: Callable[[np.ndarray, float], None] | None = None  # called in a worker thread
        self._started_at: float | None = None
        if not self._capture.isOpened():
            raise RuntimeError(error)

    def video_time(self) -> float | None:
        """Seconds since the video started, or None if it hasn't."""
        return None if self._started_at is None else time.monotonic() - self._started_at

    def _next_image(self) -> np.ndarray:
        raise NotImplementedError

    def _capture_image(self) -> np.ndarray:
        image = self._next_image()
        if self.on_frame and self._started_at is not None:
            self.on_frame(image, self.video_time())
        return image

    async def recv(self) -> VideoFrame:
        pts, time_base = await self.next_timestamp()  # waits until the next frame is due
        self.latest = await asyncio.to_thread(self._capture_image)
        frame = VideoFrame.from_ndarray(self.latest, format="bgr24")
        frame.pts, frame.time_base = pts, time_base
        return frame


class CameraTrack(_CaptureTrack):
    def __init__(self, index: int = 0):
        super().__init__(
            index,
            f"Could not open camera {index}. On macOS, allow your terminal app (or Cursor) in "
            "System Settings > Privacy & Security > Camera, then restart it.",
        )
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, MAX_WIDTH)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, MAX_HEIGHT)

    def _next_image(self) -> np.ndarray:
        ok, image = self._capture.read()
        if ok:
            if self._started_at is None:
                self._started_at = time.monotonic()
            return _fit(image)
        if self.latest is None:
            raise RuntimeError("The camera opened but returned no picture.")
        return self.latest


class FileTrack(_CaptureTrack):
    """Holds the first frame until `play()`, then plays at normal speed and sets `finished`."""

    def __init__(self, path: str):
        super().__init__(path, f"Could not open video {path}")
        self.finished = asyncio.Event()
        self._loop = asyncio.get_running_loop()
        self._upcoming = self._read()
        if self._upcoming is None:
            raise RuntimeError(f"No video frames in {path}")
        self._image = self._upcoming[1]

    def _read(self) -> tuple[float, np.ndarray] | None:
        """The next frame and when it is due, in seconds from the start."""
        ok, image = self._capture.read()
        return (self._capture.get(cv2.CAP_PROP_POS_MSEC) / 1000, _fit(image)) if ok else None

    def play(self) -> None:
        self._started_at = time.monotonic()

    def _next_image(self) -> np.ndarray:
        if self._started_at is not None and self._upcoming is not None:
            elapsed = self.video_time()
            # Catch up to the clock, so any frame rate plays at the right speed.
            while self._upcoming is not None and self._upcoming[0] <= elapsed:
                self._image = self._upcoming[1]
                self._upcoming = self._read()
            if self._upcoming is None:
                self._loop.call_soon_threadsafe(self.finished.set)
        return self._image
