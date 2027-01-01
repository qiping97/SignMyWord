"""The state of one story. The same shapes go to the browser and the database."""

import time
import uuid
from typing import Literal

from pydantic import BaseModel, Field

Mode = Literal["visualize", "learn", "cocreate"]
Style = Literal["watercolor", "pixel", "storybook", "cartoon", "comic", "clay", "photo"]


def new_id() -> str:
    return uuid.uuid4().hex


class SceneObject(BaseModel):
    id: str = Field(default_factory=new_id)
    label: str
    word: str  # the plain word to look up in the dictionary
    # Fractions of the picture, from its top left corner.
    x: float
    y: float
    w: float
    h: float


class Version(BaseModel):
    """What a redraw replaced, so it can be undone."""

    text: str
    description: str
    media_id: str
    objects: list[SceneObject] | None
    wish: str
    style: Style
    look: str


class Step(BaseModel):
    """One sentence of the story and its picture."""

    id: str = Field(default_factory=new_id)
    text: str
    source: Literal["sign", "ai"]
    description: str = ""  # what the picture shows
    status: Literal["drawing", "ready", "failed"] = "drawing"
    media_id: str | None = None
    finding: bool = False  # looking for the objects right now
    objects: list[SceneObject] | None = None  # None until they have been looked for
    note: str | None = None  # a problem to show the user
    photo_details: str = ""  # what was seen in the photo the user shared; the photo itself isn't kept
    wish: str = ""  # changes to the picture that the user asked the helper for
    variant: int = 0  # goes up when the helper redraws, for a new composition
    previous: Version | None = None
    clip_id: str | None = None  # the signing video, if the user saved it


class PracticeClip(BaseModel):
    """A practice video the user saved, and what it was understood as."""

    clip_id: str
    text: str


class Thing(BaseModel):
    name: str
    look: str


class Story(BaseModel):
    id: str = Field(default_factory=new_id)
    title: str = "New story"
    mode: Mode
    style: Style = "watercolor"
    look: str = ""  # a style in the user's own words, used instead of `style`
    saved: bool = False  # the user put it in Memories
    steps: list[Step] = []
    practice: list[PracticeClip] = []
    # What has to look the same in every picture.
    things: list[Thing] = []
    seed: int = Field(default_factory=lambda: uuid.uuid4().int % 2_000_000_000 + 1)
    updated_at: float = Field(default_factory=time.time)

    def step(self, step_id: str) -> Step | None:
        return next((s for s in self.steps if s.id == step_id), None)
