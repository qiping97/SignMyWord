"""SQLite storage. Stories are JSON documents; pictures and videos are files on disk.

Everything belongs to an owner (one browser), and nobody else can read it.
"""

import asyncio
import sqlite3
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from .models import Story, new_id

EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "video/webm": ".webm",
    "video/mp4": ".mp4",
}


@dataclass
class Media:
    path: Path
    mime: str


class StoryGone(Exception):
    """The story was deleted, or never belonged to this owner."""


class Store:
    def __init__(self, folder: Path):
        self.media_dir = folder / "media"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(folder / "signmyworld.db", isolation_level=None)
        self._db.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS stories (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, updated_at REAL NOT NULL, data TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS stories_by_owner ON stories (owner, updated_at);
            CREATE TABLE IF NOT EXISTS media (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, session_id TEXT NOT NULL, mime TEXT NOT NULL);
            """
        )
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def close(self) -> None:
        self._db.close()

    # --- Stories ---

    def save(self, owner: str, story: Story) -> None:
        story.updated_at = time.time()
        self._db.execute(
            "INSERT INTO stories VALUES (?, ?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET updated_at = excluded.updated_at, data = excluded.data",
            (story.id, owner, story.updated_at, story.model_dump_json()),
        )

    def load(self, owner: str, story_id: str) -> Story | None:
        row = self._db.execute("SELECT data FROM stories WHERE id = ? AND owner = ?", (story_id, owner)).fetchone()
        return Story.model_validate_json(row[0]) if row else None

    def list(self, owner: str) -> list[Story]:
        rows = self._db.execute("SELECT data FROM stories WHERE owner = ? ORDER BY updated_at DESC", (owner,))
        return [Story.model_validate_json(row[0]) for row in rows]

    @asynccontextmanager
    async def edit(self, owner: str, story_id: str):
        """Load a story, let the caller change it, and save it. Raises StoryGone if there is none.

        Keep slow work such as API calls outside: other changes to the story wait meanwhile.
        """
        async with self._locks[story_id]:
            story = self.load(owner, story_id)
            if story is None:
                raise StoryGone
            yield story
            self.save(owner, story)

    async def delete(self, owner: str, story_id: str) -> None:
        async with self._locks[story_id]:
            rows = self._db.execute(
                "SELECT id, mime FROM media WHERE session_id = ? AND owner = ?", (story_id, owner)
            ).fetchall()
            for media_id, mime in rows:
                self._path(media_id, mime).unlink(missing_ok=True)
            self._db.execute("DELETE FROM media WHERE session_id = ? AND owner = ?", (story_id, owner))
            self._db.execute("DELETE FROM stories WHERE id = ? AND owner = ?", (story_id, owner))

    def fail_unfinished(self) -> None:
        """Work in progress when the server stopped will never finish, so say so."""
        for owner, data in self._db.execute("SELECT owner, data FROM stories").fetchall():
            story = Story.model_validate_json(data)
            unfinished = [s for s in story.steps if s.status == "drawing" or s.finding]
            for step in unfinished:
                step.status, step.finding = "ready" if step.media_id else "failed", False
                step.note = "The server restarted while working on this picture."
            if unfinished:
                self.save(owner, story)

    # --- Media ---

    def _path(self, media_id: str, mime: str) -> Path:
        return self.media_dir / f"{media_id}{EXTENSIONS[mime]}"

    def add_media(self, owner: str, story_id: str, data: bytes, mime: str) -> str:
        media_id = new_id()
        self._path(media_id, mime).write_bytes(data)
        self._db.execute("INSERT INTO media VALUES (?, ?, ?, ?)", (media_id, owner, story_id, mime))
        return media_id

    def remove_media(self, owner: str, media_id: str) -> None:
        if found := self.media(owner, media_id):
            found.path.unlink(missing_ok=True)
            self._db.execute("DELETE FROM media WHERE id = ? AND owner = ?", (media_id, owner))

    def media(self, owner: str, media_id: str) -> Media | None:
        row = self._db.execute("SELECT mime FROM media WHERE id = ? AND owner = ?", (media_id, owner)).fetchone()
        return Media(self._path(media_id, row[0]), row[0]) if row else None
