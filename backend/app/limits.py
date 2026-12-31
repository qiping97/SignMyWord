"""Hourly limits on calls that cost money, for a site that strangers may reach."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException

HOUR = 3600
PER_VISITOR = {"picture": 80, "live": 60, "video": 30, "clip": 60, "avatar": 40, "suggest": 120, "chat": 80}
PER_SITE = {"picture": 600, "live": 400, "video": 200, "clip": 400, "avatar": 250, "suggest": 800, "chat": 500}


class Limits:
    def __init__(self):
        self._used: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def spend(self, owner: str, what: str) -> None:
        now = time.monotonic()
        counters = [(self._used[owner, what], PER_VISITOR[what]), (self._used["", what], PER_SITE[what])]
        for used, limit in counters:
            while used and used[0] < now - HOUR:
                used.popleft()
            if len(used) >= limit:
                raise HTTPException(429, "That's a lot in one hour! Please take a break and try again later.")
        for used, _ in counters:
            used.append(now)
