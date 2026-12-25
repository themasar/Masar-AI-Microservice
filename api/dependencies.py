import os
from pathlib import Path

from functools import lru_cache

from dotenv import load_dotenv

from youtube.gateway import YouTubeGateway
from cache.search_cache import SearchCache
from cache.sqlite_search_cache import SqliteSearchCache

CACHE_DATABASE_PATH = Path("data/material_cache.sqlite3")


@lru_cache
def get_youtube_gateway() -> YouTubeGateway:
    load_dotenv()
    return YouTubeGateway.from_api_key(os.environ["YOUTUBE_API_KEY"])


@lru_cache
def get_search_cache() -> SearchCache:
    return SqliteSearchCache(CACHE_DATABASE_PATH)
