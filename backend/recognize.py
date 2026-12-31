"""Recognize ASL from a camera or a video file and print it as English.

    python backend/recognize.py camera                  live captions; SPACE starts/stops, Q quits
    python backend/recognize.py camera --hands-free     detects signing by itself (costs extra)
    python backend/recognize.py camera --record         also saves the camera video
    python backend/recognize.py file talk.mp4           plays the file and captions it live
    python backend/recognize.py file talk.mp4 --batch   uploads the file and prints the full result

Each run saves its captions in a new folder under outputs/.
"""

import argparse
import asyncio
import shutil
import sys
import textwrap
import warnings
from pathlib import Path

import cv2
import httpx

from signspeak import SignSpeakAPI, SignSpeakError, live_config
from signspeak.live import LiveSession
from signspeak.saving import RunFolder
from signspeak.video import CameraTrack, FileTrack

# aiortc passes its video encoder an option that newer versions ignore.
warnings.filterwarnings("ignore", message="The libvpx encoder did not use these options")

OUTPUTS = Path(__file__).parent.parent / "outputs"
WINDOW = "Sign-Speak live captions"
FINAL_TIMEOUT = 30  # seconds to wait for the last words after signing stops


class Captions:
    """Prints locked phrases on their own lines, with the phrase in progress below them."""

    def __init__(self):
        self.text = ""
        self._item_id = None
        self._printed = 0

    def update(self, event: dict) -> None:
        if event["item_id"] != self._item_id:
            self._item_id, self._printed = event["item_id"], 0
        self.text = event["text"]
        segments = event["segments"]
        done = event["type"] == "slr.transcript.done"
        # Locked phrases always come first and never change, so a count is enough.
        locked = [s for s in segments if done or s.get("status") == "final"]
        for segment in locked[self._printed :]:
            self._clear_line()
            print(f"[{segment['start']:6.1f}s] {segment['text']}")
        self._printed = max(self._printed, len(locked))
        self._show_pending(" ".join(s["text"] for s in segments[len(locked) :]))

    def _show_pending(self, text: str) -> None:
        if sys.stdout.isatty():
            self._clear_line()
            room = shutil.get_terminal_size().columns - 5
            print(f"... {text[-room:]}" if text else "", end="", flush=True)

    @staticmethod
    def _clear_line() -> None:
        if sys.stdout.isatty():
            print("\r\033[K", end="")


def draw(image, status: str, text: str, mirror: bool):
    """The preview picture: the video, a status line and the last two lines of captions."""
    image = cv2.flip(image, 1) if mirror else image.copy()
    height, width = image.shape[:2]
    # OpenCV's built-in font only has ASCII.
    text = text.translate(str.maketrans("\u2018\u2019\u201c\u201d\u2014", "''\"\"-"))
    lines = textwrap.wrap(text, max(10, width // 12))[-2:]
    cv2.rectangle(image, (0, 0), (width, 28), (0, 0, 0), -1)
    cv2.putText(image, status, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 255), 1, cv2.LINE_AA)
    if lines:
        top = height - 28 * len(lines) - 10
        cv2.rectangle(image, (0, top), (width, height), (0, 0, 0), -1)
        for i, line in enumerate(lines):
            cv2.putText(
                image, line, (8, top + 24 + 28 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA
            )
    return image


class LiveApp:
    """Connects a video track, a live session, the terminal captions and the preview window."""

    def __init__(self, track, folder: RunFolder, hands_free: bool = False, preview: bool = True):
        self.track = track
        self.folder = folder
        self.turn_start = 0.0  # when the current signing turn began, in video time
        self.turn_stop: float | None = None
        self.untimed_turn: dict | None = None  # final text whose exact start isn't known yet
        self.billed_seconds = 0.0
        self.is_file = isinstance(track, FileTrack)
        self.hands_free = hands_free
        self.preview = preview
        self.captions = Captions()
        self.status = "Connecting..."
        self.ready = False
        self.signing = False
        self.final_received = asyncio.Event()  # unset while there are words still to come
        self.final_received.set()

    async def run(self, api: SignSpeakAPI, config: dict, beta: list[str]) -> None:
        print("Connecting...")
        async with LiveSession(api, self.track, config, beta) as session:
            self.session = session
            tasks = [asyncio.create_task(self._handle_events()), asyncio.create_task(self._control())]
            try:
                finished, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in finished:
                    task.result()  # re-raises errors
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                cv2.destroyAllWindows()
                print()

    async def _handle_events(self) -> None:
        async for event in self.session.events():
            self.folder.add_event(event, self.track.video_time())
            match event["type"]:
                case "session.waiting":
                    self._set_status(f"Waiting for a free slot (position {event.get('queue_position') or '?'})")
                case "session.admitted":
                    self.ready = True
                    if self.is_file:
                        self._start()
                    else:
                        self._set_idle_status()
                case "slr.started":
                    if self.is_file:
                        self.track.play()
                case "sign_activity_detection.activity":
                    self.signing = event["state"] == "signing"
                    if self.signing:
                        self.turn_start = self.track.video_time() or 0.0
                    else:
                        self.turn_stop = self.track.video_time()
                    self.status = "Signing detected" if self.signing else "Watching for signing - Q quits"
                case "slr.stopped":
                    self.turn_stop = self.track.video_time()
                case "slr.transcript.delta":
                    self.final_received.clear()
                    self._update_captions(event)
                case "slr.transcript.done":
                    self._update_captions(event)
                    self.folder.write_captions()
                    self.untimed_turn = event
                    self.final_received.set()
                case "usage.update":
                    self._time_turn(event["usage"]["input_seconds"])
                case "error":
                    print(f"\nWarning: {event['error']['code']}: {event['error']['message']}", file=sys.stderr)

    def _update_captions(self, event: dict) -> None:
        self.captions.update(event)
        self.folder.set_captions(event["item_id"], event["segments"], self.turn_start)

    def _time_turn(self, total_seconds: float) -> None:
        """Correct the saved times of a finished turn, now that its length is known.

        The API includes video from before the start signal, up to 2 s with --hands-free,
        so the turn really began one turn length before it stopped.
        """
        length = total_seconds - self.billed_seconds
        self.billed_seconds = total_seconds
        if self.untimed_turn and self.turn_stop is not None:
            turn = self.untimed_turn
            self.folder.set_captions(turn["item_id"], turn["segments"], self.turn_stop - length)
            self.folder.write_captions()
        self.untimed_turn = None

    async def _control(self) -> None:
        """Keyboard, preview window and end of file. Returns when it is time to hang up."""
        while True:
            key = self._show_preview()
            if self.is_file and self.track.finished.is_set():
                await asyncio.sleep(0.5)  # let the last frames reach the server
                break
            if key in (ord("q"), 27):
                break
            if key == ord(" ") and self.ready and not self.is_file and not self.hands_free:
                self._stop() if self.signing else self._start()
            await asyncio.sleep(1 / 30)

        if self.signing:
            self._stop()
        await self._wait_for_final()

    async def _wait_for_final(self) -> None:
        try:
            async with asyncio.timeout(FINAL_TIMEOUT):
                while not self.final_received.is_set():
                    self._show_preview()
                    await asyncio.sleep(1 / 30)
        except TimeoutError:
            print("\nNo final text arrived.", file=sys.stderr)
        for _ in range(20):  # the turn's length follows within milliseconds
            if self.untimed_turn is None:
                break
            await asyncio.sleep(0.05)

    def _start(self) -> None:
        self.final_received.clear()
        self.turn_start = self.track.video_time() or 0.0
        self.session.start()
        self.signing = True
        self.status = "Recognizing - Q quits" if self.is_file else "Recognizing - SPACE stops, Q quits"

    def _stop(self) -> None:
        self.session.stop()
        self.signing = False
        self._set_idle_status()

    def _set_idle_status(self) -> None:
        if self.is_file:
            self.status = "Finishing..."
        elif self.hands_free:
            self._set_status("Watching for signing - Q quits")
        else:
            self._set_status("Ready - SPACE starts, Q quits")

    def _set_status(self, status: str) -> None:
        if status != self.status:
            self.status = status
            print(status)

    def _show_preview(self) -> int:
        """Draw the window and return the key pressed, or -1."""
        if not self.preview or self.track.latest is None:
            return -1
        cv2.imshow(WINDOW, draw(self.track.latest, self.status, self.captions.text, mirror=not self.is_file))
        return cv2.pollKey()


async def translate_file(api: SignSpeakAPI, path: str, model: str, folder: RunFolder) -> None:
    print("Uploading...")
    file_id = await api.upload(path)
    try:
        print("Translating...")
        result = await api.translate(file_id, model)
    finally:
        await api.delete_file(file_id)
    folder.write_result(result)
    folder.set_captions(result["id"], result["segments"])
    for segment in result["segments"]:
        print(f"[{segment['start']:6.1f}s] {segment['text']}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="source", required=True)
    camera = commands.add_parser("camera", help="recognize signing from the camera")
    camera.add_argument("--index", type=int, default=0, help="which camera to use (default: 0)")
    camera.add_argument("--hands-free", action="store_true", help="start and stop automatically (costs extra)")
    camera.add_argument("--record", action="store_true", help="save the camera video too, until you quit")
    file = commands.add_parser("file", help="recognize signing in a video file")
    file.add_argument("path")
    file.add_argument("--batch", action="store_true", help="upload the file instead of streaming it live")
    file.add_argument("--no-preview", action="store_true", help="don't open a window")
    for command in (camera, file):
        command.add_argument(
            "--model",
            default="iris.5.glance",
            choices=["iris.5.glance", "iris.5.view", "iris.5.gaze"],
            help="larger models are slower and more accurate (default: iris.5.glance)",
        )
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    folder = RunFolder(OUTPUTS)
    try:
        async with SignSpeakAPI() as api:
            if args.source == "file" and args.batch:
                await translate_file(api, args.path, args.model, folder)
            elif args.source == "file":
                app = LiveApp(FileTrack(args.path), folder, preview=not args.no_preview)
                await app.run(api, *live_config(args.model))
            else:
                track = CameraTrack(args.index)
                if args.record:
                    track.on_frame = folder.record_frame
                app = LiveApp(track, folder, hands_free=args.hands_free)
                await app.run(api, *live_config(args.model, hands_free=args.hands_free))
    finally:
        folder.close()
        if folder.path:
            print(f"Saved to {folder.path}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except (SignSpeakError, RuntimeError, OSError, httpx.HTTPError) as error:
        sys.exit(f"Error: {error}")
