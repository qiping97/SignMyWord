# ASL to English with IRIS 5

Recognizes American Sign Language from a camera or a video file and shows it as English text, using the [Sign-Speak API](https://docs.sign-speak.com/).

## Setup

Needs Python 3.12 and [pipenv](https://pipenv.pypa.io/).

```bash
pipenv sync
cp .env.example .env    # then put your Sign-Speak secret key in .env
```

## Use

```bash
pipenv run python recognize.py camera                  # SPACE starts and stops, Q quits
pipenv run python recognize.py camera --hands-free     # detects signing by itself (costs extra)
pipenv run python recognize.py camera --record         # also saves the camera video
pipenv run python recognize.py file talk.mp4           # plays the file and captions it live
pipenv run python recognize.py file talk.mp4 --batch   # uploads the file, prints the full result
```

Add `--model iris.5.view` or `--model iris.5.gaze` for a larger, slower model. The default is `iris.5.glance`.

On macOS, allow your terminal app to use the camera in System Settings > Privacy & Security > Camera.

## Results

Each run saves a folder such as `outputs/2026-12-30_23-40-12/`, which git ignores:

| File | What it has |
| - | - |
| `captions.srt` | The final captions with their times. Players such as VLC can show them over the video. |
| `events.jsonl` | Live runs: every update from the API, when it arrived, and how far into the video that was |
| `result.json` | `--batch` runs: the full result |
| `video.mp4` | `--record` runs: everything the camera saw from connecting to quitting, not only the signing |

## Code

| File | What it does |
| - | - |
| `signspeak/api.py` | HTTP calls: upload, translate, and open a real-time session |
| `signspeak/live.py` | A live session: streams video over WebRTC and yields caption events |
| `signspeak/video.py` | The camera and video file as streams |
| `signspeak/saving.py` | Saves each run's captions, events and recording |
| `recognize.py` | The command-line app: captions, preview window and keys |
