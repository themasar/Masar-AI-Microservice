from typing import Protocol

from core.material_schema import CacheKey, SearchResult


class SearchCache(Protocol):
    async def find(self, key: CacheKey) -> list[SearchResult] | None: ...

    async def save(self, key: CacheKey, results: list[SearchResult]) -> None: ...
