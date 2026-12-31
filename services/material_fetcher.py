import asyncio
import logging
from collections import Counter
from datetime import timedelta
from typing import Protocol
from datetime import UTC, datetime, timedelta

from services.popularity import score_popularity
from cache.search_cache import SearchCache
from core.material_schema import (
    CacheKey,
    Material,
    MaterialPlan,
    PlaylistDetails,
    SearchResult,
    SkillMaterials,
    VideoDetails,
    PlaylistVideo,
)
from core.roadmap_schema import QueryLanguage, QueryPlan, SearchQuery, SkillQueries

MINIMUM_VIDEO_DURATION = timedelta(minutes=3)  # 3 minutes to avoid shorts
MAXIMUM_DESCRIPTION_LENGTH = 1000
MAXIMUM_PLAYLIST_TAGS = 10
USABLE_LANGUAGES = ("ar", "en", None)
UNUSABLE_PLAYLIST_SHARE = 0.2

logger = logging.getLogger(__name__)


class MaterialSource(Protocol):
    async def search(
        self, text: str, language: QueryLanguage
    ) -> list[SearchResult]: ...

    async def search_playlists(
        self, text: str, language: QueryLanguage
    ) -> list[SearchResult]: ...

    async def fetch_videos(self, video_ids: list[str]) -> list[VideoDetails]: ...

    async def fetch_playlists(
        self, playlist_ids: list[str]
    ) -> list[PlaylistDetails]: ...

    async def fetch_subscriber_counts(
        self, channel_ids: list[str]
    ) -> dict[str, int]: ...


async def fetch_materials(
    query_plan: QueryPlan, cache: SearchCache, source: MaterialSource
) -> MaterialPlan:
    items = await asyncio.gather(
        *(_fetch_skill_materials(skill, cache, source) for skill in query_plan.items)
    )
    return MaterialPlan(items=items)


async def _fetch_skill_materials(
    skill: SkillQueries, cache: SearchCache, source: MaterialSource
) -> SkillMaterials:
    results = await _find_results(skill, cache, source)
    return SkillMaterials(
        skill_id=skill.skill_id,
        skill_name=skill.skill_name,
        candidates=await _build_candidates(results, source),
    )


async def _find_results(
    skill: SkillQueries, cache: SearchCache, source: MaterialSource
) -> list[SearchResult]:
    queries_by_language: dict[QueryLanguage, list[SearchQuery]] = {}
    for query in skill.queries:
        queries_by_language.setdefault(query.language, []).append(query)

    result_groups = await asyncio.gather(
        *(
            _find_cached_or_search(
                _to_cache_key(skill.skill_id, language, queries),
                queries,
                cache,
                source,
            )
            for language, queries in queries_by_language.items()
        )
    )
    return _merge_without_duplicates(result_groups)


async def _find_cached_or_search(
    key: CacheKey,
    queries: list[SearchQuery],
    cache: SearchCache,
    source: MaterialSource,
) -> list[SearchResult]:
    cached_results = await cache.find(key)
    if cached_results is not None:
        logger.info("Used cache: %s", _describe(key))
        return cached_results

    searches = [source.search(query.text, query.language) for query in queries]
    searches += [
        source.search_playlists(query.text, query.language)
        for query in queries
        if _wants_playlist_search(query)
    ]
    results = _merge_without_duplicates(await asyncio.gather(*searches))
    logger.info("Searched YouTube: %s", _describe(key))
    await cache.save(key, results)
    return results


def _describe(key: CacheKey) -> str:
    return (
        f"skill={key.skill_id} language={key.language} "
        f"playlists={key.includes_playlist_search}"
    )


def _to_cache_key(
    skill_id: str, language: QueryLanguage, queries: list[SearchQuery]
) -> CacheKey:
    return CacheKey(
        skill_id=skill_id,
        language=language,
        includes_playlist_search=any(map(_wants_playlist_search, queries)),
    )


def _wants_playlist_search(query: SearchQuery) -> bool:
    return query.intent == "full_course"


def _merge_without_duplicates(
    result_groups: list[list[SearchResult]],
) -> list[SearchResult]:
    return list(dict.fromkeys(result for group in result_groups for result in group))


async def _build_candidates(
    results: list[SearchResult], source: MaterialSource
) -> list[Material]:
    playlist_ids = [item.youtube_id for item in results if item.kind == "playlist"]
    playlists = await source.fetch_playlists(playlist_ids)

    found_video_ids = [item.youtube_id for item in results if item.kind == "video"]
    playlist_video_ids = [
        video_id for playlist in playlists for video_id in playlist.video_ids
    ]
    all_video_ids = list(dict.fromkeys(found_video_ids + playlist_video_ids))
    videos = {
        video.youtube_id: video for video in await source.fetch_videos(all_video_ids)
    }

    candidates = {
        SearchResult(kind="video", youtube_id=video_id): _to_video_material(
            videos[video_id]
        )
        for video_id in found_video_ids
        if video_id in videos and _is_usable_video(videos[video_id])
    }
    for playlist in playlists:
        available_videos = [
            videos[video_id] for video_id in playlist.video_ids if video_id in videos
        ]
        if not available_videos or _has_too_many_unusable_languages(available_videos):
            continue
        key = SearchResult(kind="playlist", youtube_id=playlist.youtube_id)
        candidates[key] = _to_playlist_material(playlist, available_videos)

    found_results = [result for result in results if result in candidates]
    return await _add_popularity_scores(
        found_results,
        [candidates[result] for result in found_results],
        videos,
        playlists,
        source,
    )


async def _add_popularity_scores(
    results: list[SearchResult],
    materials: list[Material],
    videos: dict[str, VideoDetails],
    playlists: list[PlaylistDetails],
    source: MaterialSource,
) -> list[Material]:
    playlist_video_ids = {
        playlist.youtube_id: playlist.video_ids for playlist in playlists
    }
    video_groups = [
        [
            videos[video_id]
            for video_id in playlist_video_ids.get(
                result.youtube_id, [result.youtube_id]
            )
            if video_id in videos
        ]
        for result in results
    ]
    channel_ids = dict.fromkeys(
        video.channel_id
        for group in video_groups
        for video in group
        if video.channel_id
    )
    subscriber_counts = await source.fetch_subscriber_counts(list(channel_ids))
    scores = score_popularity(video_groups, subscriber_counts, datetime.now(UTC))

    return [
        material.model_copy(update={"popularity_score": score})
        for material, score in zip(materials, scores)
    ]


def _is_usable_video(video: VideoDetails) -> bool:
    return (
        video.duration > MINIMUM_VIDEO_DURATION and video.language in USABLE_LANGUAGES
    )


def _has_too_many_unusable_languages(videos: list[VideoDetails]) -> bool:
    unusable_count = sum(video.language not in USABLE_LANGUAGES for video in videos)
    return unusable_count / len(videos) >= UNUSABLE_PLAYLIST_SHARE


def _to_video_material(video: VideoDetails) -> Material:
    return Material(
        kind="video",
        youtube_id=video.youtube_id,
        title=video.title,
        channel=video.channel,
        description=video.description[:MAXIMUM_DESCRIPTION_LENGTH],
        duration_seconds=int(video.duration.total_seconds()),
        video_count=1,
        language=video.language,
        tags=video.tags,
        view_count=video.view_count,
    )


def _to_playlist_material(
    playlist: PlaylistDetails, videos: list[VideoDetails]
) -> Material:
    total_duration = sum((video.duration for video in videos), timedelta())
    return Material(
        kind="playlist",
        youtube_id=playlist.youtube_id,
        title=playlist.title,
        channel=playlist.channel,
        description=playlist.description[:MAXIMUM_DESCRIPTION_LENGTH],
        duration_seconds=int(total_duration.total_seconds()),
        video_count=len(videos),
        language=_most_common_language(videos),
        tags=_most_common_tags(videos),
        view_count=_average_view_count(videos),
        videos=_to_playlist_videos(videos),
    )


def _to_playlist_videos(videos: list[VideoDetails]) -> list[PlaylistVideo]:
    return [
        PlaylistVideo(
            youtube_id=video.youtube_id,
            title=video.title,
            duration_seconds=int(video.duration.total_seconds()),
        )
        for video in videos
        if video.language in USABLE_LANGUAGES
    ]


def _most_common_language(videos: list[VideoDetails]) -> str | None:
    languages = Counter(
        video.language
        for video in videos
        if video.language and video.language in USABLE_LANGUAGES
    )
    if not languages:
        return None
    return languages.most_common(1)[0][0]


def _most_common_tags(videos: list[VideoDetails]) -> list[str]:
    tags = Counter(tag for video in videos for tag in video.tags)
    return [tag for tag, _ in tags.most_common(MAXIMUM_PLAYLIST_TAGS)]


def _average_view_count(videos: list[VideoDetails]) -> int | None:
    view_counts = [video.view_count for video in videos if video.view_count is not None]
    if not view_counts:
        return None
    return round(sum(view_counts) / len(view_counts))
