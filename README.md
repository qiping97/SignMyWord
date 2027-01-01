# SignMyWorld

Sign something in ASL, on camera or in an uploaded video. [Sign-Speak IRIS 5](https://docs.sign-speak.com/) translates it to English, and it becomes a picture.

| Mode | What happens |
| - | - |
| Visualize My World | Your signing becomes a picture. |
| Learn Through My World | The picture is interactive: tap a thing in it to see its sign. Below it, practice signing and see what was understood. |
| Co-create and Explore | The same interactive picture, then the next sentence: sign it, or get an AI idea. Edit it, add it, and repeat. You can practice here too, and use what you practiced as the next sentence. Every step stays in the history. |

In every mode, an optional helper (a LangChain agent on Gemini) can redraw the picture in any style, describe it, show signs, talk about practice and offer story ideas. It acts only when asked. The sign panel also searches: type a word or sentence to see it signed.

In every mode you can correct the sentence before it is drawn. In Learn and Co-create you can also add a photo of what you mean: Gemini uses it to plan the picture, and it isn't saved.

Each mode keeps its own work. Save something to Memories to start another mode from its pictures. Pictures are watercolor unless the helper is asked for another style. The styles are in `STYLES` in `backend/app/storyteller.py`.

## Run it

Needs Python 3.12, [pipenv](https://pipenv.pypa.io/) and Node 20.19 or newer.

```bash
./start.sh                                 # http://localhost:8000
```

It installs packages, creates `.env` and builds the frontend when needed, then starts the server. Fill in your keys in `.env`. Use `PORT=9000 ./start.sh` for another port.

A service without a key runs as a mock, and the page says which ones. Restart the server after changing `.env`.

| Key | Used for |
| - | - |
| `SIGN_SPEAK_API_KEY` | Recognition, and an avatar for sentences and for words the dictionary lacks |
| `GEMINI_API_KEY`, or the `GOOGLE_*` settings for a Google Cloud service account | Planning pictures, story ideas, and finding the things in a picture |
| `RUNWARE_API_KEY` | Pictures, with FLUX.1 [schnell] |

The dictionary reads GIFs from `ASL_SIGNBANK_GIF/`, which isn't in git. They come from [ASL Signbank](https://aslsignbank.haskins.yale.edu/), CC BY-NC-SA 4.0: credit it, and don't use them commercially.

To work on the frontend, run `npm --prefix frontend run dev` next to the server. Tests: `pipenv run pytest backend/tests`.

## Put it online

The host needs Python 3.12, a build of the frontend, and a copy of `ASL_SIGNBANK_GIF/`, which isn't in git. Run `uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000` with one worker, and set `SECURE_COOKIES=true`. The host has to provide:

- **HTTPS.** Browsers don't allow the camera without it.
- **A persistent disk, with `DATA_DIR` pointing to it.** Without one, stories are lost at each restart.
- **One instance only.** Background jobs and usage limits are kept in memory.
- **The keys as secrets (including the service account file, if you use one), and `ACCESS_CODE`.** Without a code, anyone with the link can spend your API credits.

Sign-Speak allows two live sessions per account by default. More signers wait in line; [the limit can be raised](https://docs.sign-speak.com/guides/realtime#limits-and-the-waiting-room).

## Privacy

- Stories belong to one browser, through a cookie. There are no accounts.
- Camera video goes to Sign-Speak while someone is signing. Uploaded videos go there too, and we ask Sign-Speak to delete them once they are read. The server keeps a signing video only when the user presses "Save my signing video", and they can delete it.
- Story sentences, pictures and questions to the helper go to Gemini, and scene descriptions go to Runware. Deleting a story deletes its files on this server.

## Code

| Path | What it does |
| - | - |
| `backend/app/main.py` | The API and the background work |
| `backend/app/assistant.py` | The helper: its tools and what each mode allows |
| `backend/app/storyteller.py` | Picture plans and next-sentence ideas |
| `backend/app/services/` | One adapter per service, each with a mock |
| `backend/app/store.py` | SQLite and media files |
| `frontend/src/signer.ts` | Live recognition over WebRTC |
| `frontend/src/components/` | The screens |
| `backend/signspeak/`, `backend/recognize.py` | The Sign-Speak client and command-line tool |

## Command-line recognition

```bash
pipenv run python backend/recognize.py camera                  # SPACE starts and stops, Q quits
pipenv run python backend/recognize.py camera --hands-free     # detects signing by itself (costs extra)
pipenv run python backend/recognize.py camera --record         # also saves the camera video
pipenv run python backend/recognize.py file talk.mp4           # plays the file and captions it live
pipenv run python backend/recognize.py file talk.mp4 --batch   # uploads the file, prints the full result
```

Add `--model iris.5.view` or `--model iris.5.gaze` for a larger, slower model. The default is `iris.5.glance`. Each run saves `captions.srt` and its other results in a folder under `outputs/`.

On macOS, allow your terminal app to use the camera in System Settings > Privacy & Security > Camera.
