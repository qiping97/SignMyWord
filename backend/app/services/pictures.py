"""Draws scenes with FLUX.1 [schnell] on Runware."""

import base64
import re
import uuid
from html import escape

import httpx

from . import ServiceError

WIDTH, HEIGHT = 1216, 832  # Runware needs multiples of 64


class RunwarePictures:
    mock = False

    def __init__(self, api_key: str, model: str):
        self._model = model
        self._http = httpx.AsyncClient(
            base_url="https://api.runware.ai", headers={"Authorization": f"Bearer {api_key}"}, timeout=130
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def draw(self, prompt: str, seed: int) -> tuple[bytes, str]:
        """Returns the picture and its MIME type."""
        task = {
            "taskType": "imageInference",
            "taskUUID": str(uuid.uuid4()),
            "model": self._model,
            "positivePrompt": prompt[:3000],
            "width": WIDTH,
            "height": HEIGHT,
            "steps": 4,
            "seed": seed,
            "outputType": "base64Data",
            "outputFormat": "JPG",
            "safety": {"checkContent": True},
        }
        try:
            response = await self._http.post("/v1", json=[task])
            body = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ServiceError(f"The picture service didn't answer ({type(error).__name__}).") from error
        if errors := body.get("errors"):
            raise ServiceError(f"The picture couldn't be drawn ({errors[0].get('code', 'error')}).")
        picture = next(iter(body.get("data", [])), {})
        if picture.get("NSFWContent"):
            raise ServiceError("That picture wasn't suitable to show. Try describing the scene another way.")
        if "imageBase64Data" not in picture:
            raise ServiceError("The picture service sent no picture.")
        return base64.b64decode(picture["imageBase64Data"]), "image/jpeg"


# Things the mock can draw. The mock vision service reads them back from the SVG.
MOCK_THINGS = {
    "dog": "🐕", "puppy": "🐕", "cat": "🐈", "bird": "🐦", "fish": "🐟", "horse": "🐎", "rabbit": "🐇",
    "dragon": "🐉", "dinosaur": "🦕", "tree": "🌳", "flower": "🌻", "house": "🏠", "car": "🚗", "boat": "⛵",
    "bicycle": "🚲", "bike": "🚲", "ball": "⚽", "kite": "🪁", "book": "📖", "cake": "🎂", "pizza": "🍕",
    "apple": "🍎", "ice cream": "🍦", "mother": "👩", "mom": "👩", "father": "👨", "dad": "👨",
    "grandmother": "👵", "grandma": "👵", "grandfather": "👴", "grandpa": "👴", "baby": "👶", "girl": "👧",
    "boy": "👦", "umbrella": "☂️", "beach": "🏖️", "mountain": "⛰️", "castle": "🏰", "moon": "🌙", "star": "⭐",
    "balloon": "🎈", "butterfly": "🦋", "school": "🏫", "train": "🚂", "airplane": "✈️",
}  # fmt: skip


def mentioned(text: str) -> list[str]:
    """Known things named in the text, each picture once."""
    found: dict[str, str] = {}
    for word, emoji in MOCK_THINGS.items():
        if re.search(rf"\b{word}s?\b", text.lower()):
            found.setdefault(emoji, word)
    return list(found.values())


class MockPictures:
    """Draws an SVG of emoji for the things it recognizes in the prompt."""

    mock = True

    async def close(self) -> None:
        pass

    async def draw(self, prompt: str, seed: int) -> tuple[bytes, str]:
        scene = prompt.split("Scene: ")[-1]
        things = (mentioned(scene) or ["tree", "house"])[:4] + ["sun"]
        parts = []
        for i, word in enumerate(things):
            size = 170 if word == "sun" else 230
            x = 960 if word == "sun" else 70 + i * 280
            y = 60 if word == "sun" else 440 + (i % 2) * 60
            emoji = "☀️" if word == "sun" else MOCK_THINGS[word]
            parts.append(
                f'<g data-label="{word}" data-box="{x},{y},{size},{size}">'
                f'<text x="{x + size / 2}" y="{y + size * 0.82}" font-size="{size * 0.8}" '
                f'text-anchor="middle">{emoji}</text></g>'
            )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">'
            f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#BFE3EE"/>'
            f'<ellipse cx="300" cy="820" rx="900" ry="280" fill="#8CC9A1"/>'
            f'<ellipse cx="1000" cy="860" rx="700" ry="260" fill="#6FB58A"/>'
            f"{''.join(parts)}"
            f'<text x="24" y="40" font-size="24" font-family="sans-serif" fill="#12313B">'
            f"Mock picture: {escape(scene[:80])}</text></svg>"
        )
        return svg.encode(), "image/svg+xml"
