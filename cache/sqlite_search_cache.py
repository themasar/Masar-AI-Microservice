import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

import aiosqlite
from pydantic import TypeAdapter

from core.material_schema import CacheKey, SearchResult

CACHE_LIFETIME = timedelta(days=30)

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS search_cache (
    skill_id TEXT NOT NULL,
    language TEXT NOT NULL,
    includes_playlist_search INTEGER NOT NULL,
    results TEXT NOT NULL,
    saved_at REAL NOT NULL,
    PRIMARY KEY (skill_id, language, includes_playlist_search)
)
"""

SELECT_FRESH_RESULTS = """
SELECT results FROM search_cache
WHERE skill_id = ?
    AND language = ?
    AND includes_playlist_search = ?
    AND saved_at > ?
"""

UPSERT_RESULTS = """
INSERT OR REPLACE INTO search_cache (
    skill_id, language, includes_playlist_search, results, saved_at
)
VALUES (?, ?, ?, ?, ?)
"""

DELETE_EXPIRED_RESULTS = """
DELETE FROM search_cache
WHERE saved_at <= ?
"""

search_results_adapter = TypeAdapter(list[SearchResult])


class SqliteSearchCache:
    def __init__(
        self, database_path: Path, lifetime: timedelta = CACHE_LIFETIME
    ) -> None:
        self._database_path = database_path
        self._lifetime = lifetime

    async def find(self, key: CacheKey) -> list[SearchResult] | None:
        parameters = (*self._key_columns(key), self._expiry_time())
        async with self._connect() as database:
            async with database.execute(SELECT_FRESH_RESULTS, parameters) as cursor:
                row = await cursor.fetchone()
        if row is None:
            return None
        return search_results_adapter.validate_json(row[0])

    async def save(self, key: CacheKey, results: list[SearchResult]) -> None:
        results_json = search_results_adapter.dump_json(results).decode()
        parameters = (*self._key_columns(key), results_json, time.time())
        async with self._connect() as database:
            await database.execute(DELETE_EXPIRED_RESULTS, (self._expiry_time(),))
            await database.execute(UPSERT_RESULTS, parameters)
            await database.commit()

    def _key_columns(self, key: CacheKey) -> tuple[str, str, bool]:
        return key.skill_id, key.language, key.includes_playlist_search

    def _expiry_time(self) -> float:
        return time.time() - self._lifetime.total_seconds()

    @asynccontextmanager
    async def _connect(self) -> AsyncIterator[aiosqlite.Connection]:
        async with aiosqlite.connect(self._database_path) as database:
            await database.execute(CREATE_TABLE)
            yield database
