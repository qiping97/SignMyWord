"""Small client for the Sign-Speak API: ASL video in, English text out.

Only the HTTP client is imported here. `live`, `video` and `saving` belong to the
command-line tool and need aiortc and OpenCV, which the web server doesn't install.
"""

from .api import SignSpeakAPI, SignSpeakError, live_config

__all__ = ["SignSpeakAPI", "SignSpeakError", "live_config"]
