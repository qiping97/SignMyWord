"""Finds the objects in a picture, so people can click them."""

import base64
import json
import re

from pydantic import BaseModel, Field, ValidationError

from ..models import SceneObject
from . import ServiceError
from .gemini import Gemini
from .pictures import HEIGHT, WIDTH

PROMPT = """This picture illustrates one sentence of a story: {sentence}
Find the main things in it that someone would want to learn the sign for, at most 8: first everything the sentence
names, then other clear people, animals, objects and places. List each kind of thing once, with one box around its
clearest example. Skip parts of things, clothes, and anything tiny. Never identify a real person."""


class _Found(BaseModel):
    label: str = Field(description="A short description, such as 'red kite'.")
    word: str = Field(description="The simplest everyday noun for it, to look up in a dictionary, such as 'kite'.")
    box_2d: list[int] = Field(description="[ymin, xmin, ymax, xmax] normalized to 0-1000.")


class _Seen(BaseModel):
    objects: list[_Found]


class GeminiVision:
    mock = False

    def __init__(self, gemini: Gemini):
        self._gemini = gemini

    async def look(self, data: bytes, mime: str, sentence: str) -> list[SceneObject]:
        """The main objects with their boxes."""
        if mime == "image/svg+xml":
            return _read_mock(data)
        image = {"type": "image", "data": base64.b64encode(data).decode(), "mime_type": mime}
        answer = await self._gemini.json([{"type": "text", "text": PROMPT.format(sentence=json.dumps(sentence))}, image], _Seen.model_json_schema())
        try:
            seen = _Seen.model_validate_json(answer)
        except ValidationError as error:
            raise ServiceError("Gemini's answer about the picture wasn't usable.") from error
        return [obj for found in seen.objects if (obj := _to_object(found))]


class MockVision:
    """Reads the objects back from mock pictures. It can't see into real ones."""

    mock = True

    async def look(self, data: bytes, mime: str, sentence: str) -> list[SceneObject]:
        if mime == "image/svg+xml":
            return _read_mock(data)
        raise ServiceError("Mock: add GEMINI_API_KEY to find the things in this picture.")


def _to_object(found: _Found) -> SceneObject | None:
    if len(found.box_2d) != 4:
        return None
    top, left, bottom, right = (min(max(n, 0), 1000) / 1000 for n in found.box_2d)
    if right - left < 0.01 or bottom - top < 0.01:
        return None
    return SceneObject(label=found.label, word=found.word, x=left, y=top, w=right - left, h=bottom - top)


def _read_mock(data: bytes) -> list[SceneObject]:
    objects = []
    for label, box in re.findall(r'data-label="([^"]+)" data-box="([^"]+)"', data.decode()):
        x, y, w, h = map(float, box.split(","))
        objects.append(SceneObject(label=label, word=label, x=x / WIDTH, y=y / HEIGHT, w=w / WIDTH, h=h / HEIGHT))
    return objects
