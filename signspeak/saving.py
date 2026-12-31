"""Saves what a run produced in its own folder, so it can be checked afterwards."""

import json
import threading
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import av
import numpy as np


def _srt_time(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    return f"{ms // 3_600_000:02}:{ms // 60_000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


class RunFolder:
    """One folder per run, such as `outputs/2026-12-30_23-40-12`, created when first needed."""

    def __init__(self, root: Path):
        self._root = root
        self._path: Path | None = None
        self._captions: dict[str, list[dict]] = {}
        self._events = None
        self._video: _VideoWriter | None = None

    @property
    def path(self) -> Path | None:
        """The folder, or None if nothing was saved."""
        return self._path

    def _file(self, name: str) -> Path:
        if self._path is None:
            base = self._root / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            path, n = base, 1
            while True:
                try:
                    path.mkdir(parents=True)
                    break
                except FileExistsError:  # another run started in the same second
                    n += 1
                    path = base.with_name(f"{base.name}_{n}")
            self._path = path
        return self._path / name

    def add_event(self, event: dict, video_time: float | None) -> None:
        """Append to events.jsonl. `video_time` is how far into the video it arrived."""
        if self._events is None:
            self._events = self._file("events.jsonl").open("w", encoding="utf-8")
        line = {
            "received_at": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "video_time": None if video_time is None else round(video_time, 3),
            "event": event,
        }
        self._events.write(json.dumps(line, ensure_ascii=False) + "\n")
        self._events.flush()

    def set_captions(self, item_id: str, segments: list[dict], offset: float = 0) -> None:
        """Set the captions of one signing turn, which began `offset` seconds into the video."""
        self._captions[item_id] = [s | {"start": s["start"] + offset, "end": s["end"] + offset} for s in segments]

    def write_captions(self) -> None:
        segments = [s for item in self._captions.values() for s in item if s["text"].strip()]
        if segments:
            cues = (
                f"{i}\n{_srt_time(s['start'])} --> {_srt_time(s['end'])}\n{s['text']}\n"
                for i, s in enumerate(segments, 1)
            )
            self._file("captions.srt").write_text("\n".join(cues), encoding="utf-8")

    def write_result(self, result: dict) -> None:
        self._file("result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    def record_frame(self, image: np.ndarray, video_time: float) -> None:
        """Add a frame to video.mp4. Safe to call from another thread."""
        if self._video is None:
            self._video = _VideoWriter(self._file("video.mp4"), image)
        self._video.write(image, video_time)

    def close(self) -> None:
        self.write_captions()
        if self._events:
            self._events.close()
        if self._video:
            self._video.close()


class _VideoWriter:
    """H.264 with each frame's real time, so playback stays in step if the camera slows down."""

    def __init__(self, path: Path, image: np.ndarray):
        self._lock = threading.Lock()
        self._last_pts = -1
        self._container = av.open(str(path), "w")
        self._stream = self._container.add_stream("libx264", rate=30, options={"preset": "veryfast", "crf": "23"})
        self._stream.height, self._stream.width = image.shape[:2]
        self._stream.pix_fmt = "yuv420p"
        self._stream.codec_context.time_base = Fraction(1, 1000)

    def write(self, image: np.ndarray, seconds: float) -> None:
        with self._lock:
            if self._container is None:  # a last frame can arrive while closing
                return
            frame = av.VideoFrame.from_ndarray(image, format="bgr24").reformat(format="yuv420p")
            self._last_pts = max(self._last_pts + 1, round(seconds * 1000))
            frame.pts, frame.time_base = self._last_pts, Fraction(1, 1000)
            self._container.mux(self._stream.encode(frame))

    def close(self) -> None:
        with self._lock:
            self._container.mux(self._stream.encode(None))
            self._container.close()
            self._container = None
