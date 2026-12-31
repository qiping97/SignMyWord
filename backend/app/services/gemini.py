"""Calls to Gemini's Interactions API. `store` is off, so Google doesn't keep the conversation."""

import asyncio

import google.auth.transport.requests
import httpx
from google.auth.exceptions import GoogleAuthError
from google.oauth2 import service_account

from . import ServiceError


class GoogleCloudAuth(httpx.Auth):
    """Signs requests with a service account, renewing the access token before it runs out."""

    def __init__(self, credentials_file: str):
        self._credentials = service_account.Credentials.from_service_account_file(
            credentials_file, scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        self._lock = asyncio.Lock()

    async def async_auth_flow(self, request):
        async with self._lock:
            if not self._credentials.valid:
                try:
                    await asyncio.to_thread(self._credentials.refresh, google.auth.transport.requests.Request())
                except GoogleAuthError as error:
                    raise ServiceError("Google Cloud didn't accept the service account.") from error
        request.headers["Authorization"] = f"Bearer {self._credentials.token}"
        yield request


class Gemini:
    def __init__(self, api_key: str, model: str):
        self._model = model
        self._path = "/v1beta/interactions"
        self._http = httpx.AsyncClient(
            base_url="https://generativelanguage.googleapis.com",
            headers={"x-goog-api-key": api_key, "Api-Revision": "2026-05-20"},
            timeout=60,
        )

    @classmethod
    def on_google_cloud(cls, credentials_file: str, project: str, location: str, model: str) -> "Gemini":
        """The same API on Google Cloud, which takes a service account instead of an API key."""
        gemini = cls.__new__(cls)
        gemini._model = model
        gemini._path = f"/v1/projects/{project}/locations/{location}/interactions"
        host = "aiplatform.googleapis.com" if location == "global" else f"aiplatform.{location}.rep.googleapis.com"
        gemini._http = httpx.AsyncClient(
            base_url=f"https://{host}", auth=GoogleCloudAuth(credentials_file), timeout=60
        )
        return gemini

    async def close(self) -> None:
        await self._http.aclose()

    async def _ask(self, **request) -> list[dict]:
        try:
            response = await self._http.post(
                self._path, json={"model": self._model, "store": False, **request}
            )
        except httpx.HTTPError as error:
            raise ServiceError(f"Gemini didn't answer ({type(error).__name__}).") from error
        if response.is_error:
            raise ServiceError(f"Gemini returned an error ({response.status_code}).")
        return response.json().get("steps", [])

    async def json(self, content: list[dict], schema: dict) -> str:
        """Answer with JSON text that follows the schema."""
        steps = await self._ask(
            input=content,
            response_format={"type": "text", "mime_type": "application/json", "schema": inline_refs(schema)},
            generation_config={"thinking_level": "low"},
        )
        return "".join(
            part.get("text", "") for step in steps if step["type"] == "model_output" for part in step["content"]
        )


def inline_refs(schema: dict) -> dict:
    """Pydantic puts nested models under $defs; copy them into place, which every API accepts."""
    defs = schema.get("$defs", {})

    def walk(node):
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return walk(defs[node["$ref"].split("/")[-1]])
        return {key: walk(value) for key, value in node.items() if key != "$defs"}

    return walk(schema)
