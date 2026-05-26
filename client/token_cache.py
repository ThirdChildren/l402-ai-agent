"""In-memory and optional file-based cache for L402 tokens."""

import json
import os
from typing import Optional


class TokenCache:
    """
    Cache L402 tokens keyed by URL.

    Tokens survive process restarts when a cache_file path is provided.
    A token remains valid until the server rotates its root key.
    """

    def __init__(self, cache_file: Optional[str] = None) -> None:
        self._cache: dict[str, str] = {}
        self._cache_file = cache_file
        if cache_file and os.path.exists(cache_file):
            self._load()

    def get(self, url: str) -> Optional[str]:
        """Return cached Authorization header for url, or None."""
        return self._cache.get(url)

    def set(self, url: str, auth_header: str) -> None:
        """Store Authorization header for url."""
        self._cache[url] = auth_header
        if self._cache_file:
            self._save()

    def invalidate(self, url: str) -> None:
        """Remove cached token for url (e.g. after 401 on retry)."""
        self._cache.pop(url, None)
        if self._cache_file:
            self._save()

    def _load(self) -> None:
        try:
            with open(self._cache_file, "r") as f:  # type: ignore[arg-type]
                self._cache = json.load(f)
        except (json.JSONDecodeError, OSError):
            self._cache = {}

    def _save(self) -> None:
        with open(self._cache_file, "w") as f:  # type: ignore[arg-type]
            json.dump(self._cache, f)
