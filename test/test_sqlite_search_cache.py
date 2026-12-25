import asyncio
from datetime import timedelta

from cache.sqlite_search_cache import SqliteSearchCache
from core.material_schema import CacheKey, SearchResult

english_key = CacheKey(skill_id="105", language="en")
arabic_key = CacheKey(skill_id="105", language="ar")
video = SearchResult(kind="video", youtube_id="abc123")
playlist = SearchResult(kind="playlist", youtube_id="PLxyz789")


def test_returns_nothing_for_an_unknown_key(tmp_path):
    cache = SqliteSearchCache(tmp_path / "cache.sqlite3")

    assert asyncio.run(cache.find(english_key)) is None


def test_returns_saved_results_for_the_same_key_only(tmp_path):
    cache = SqliteSearchCache(tmp_path / "cache.sqlite3")

    asyncio.run(cache.save(english_key, [video, playlist]))

    assert asyncio.run(cache.find(english_key)) == [video, playlist]
    assert asyncio.run(cache.find(arabic_key)) is None


def test_saving_again_replaces_the_results(tmp_path):
    cache = SqliteSearchCache(tmp_path / "cache.sqlite3")

    asyncio.run(cache.save(english_key, [video]))
    asyncio.run(cache.save(english_key, [playlist]))

    assert asyncio.run(cache.find(english_key)) == [playlist]


def test_ignores_expired_results(tmp_path):
    cache = SqliteSearchCache(tmp_path / "cache.sqlite3", lifetime=timedelta(0))

    asyncio.run(cache.save(english_key, [video]))

    assert asyncio.run(cache.find(english_key)) is None


def test_saving_deletes_expired_results(tmp_path):
    database_path = tmp_path / "cache.sqlite3"
    cache = SqliteSearchCache(database_path)
    instantly_expiring_cache = SqliteSearchCache(database_path, lifetime=timedelta(0))

    asyncio.run(cache.save(english_key, [video]))
    asyncio.run(instantly_expiring_cache.save(arabic_key, [playlist]))

    assert asyncio.run(cache.find(english_key)) is None
    assert asyncio.run(cache.find(arabic_key)) == [playlist]
