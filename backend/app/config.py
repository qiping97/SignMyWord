"""Settings from the environment or the .env file in the project root."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def _env(name: str, default: str = ""):
    # An empty value in .env means "use the default", the same as leaving it out.
    return field(default_factory=lambda: os.getenv(name, "").strip() or default)


@dataclass
class Settings:
    sign_speak_key: str = _env("SIGN_SPEAK_API_KEY")
    gemini_key: str = _env("GEMINI_API_KEY")
    gemini_model: str = _env("GEMINI_MODEL", "gemini-helium")
    # Gemini through Google Cloud, with a service account file instead of an API key.
    use_google_cloud: bool = field(
        default_factory=lambda: os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip().lower() == "true"
    )
    google_credentials: str = _env("GOOGLE_APPLICATION_CREDENTIALS")
    google_project: str = _env("GOOGLE_CLOUD_PROJECT")
    google_location: str = _env("GOOGLE_CLOUD_LOCATION", "global")  # global, us or eu
    runware_key: str = _env("RUNWARE_API_KEY")
    runware_model: str = _env("RUNWARE_MODEL", "runware:100@1")
    access_code: str = _env("ACCESS_CODE")
    secure_cookies: bool = field(default_factory=lambda: os.getenv("SECURE_COOKIES", "").lower() == "true")
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR") or ROOT / "data"))
    signbank_dir: Path = field(default_factory=lambda: Path(os.getenv("SIGNBANK_DIR") or ROOT / "ASL_SIGNBANK_GIF"))
    frontend_dir: Path = field(default_factory=lambda: ROOT / "frontend" / "dist")


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    return Settings()
