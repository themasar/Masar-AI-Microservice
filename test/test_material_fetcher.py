import asyncio
from datetime import timedelta

import pytest

from core.material_schema import PlaylistDetails, SearchResult, VideoDetails
from core.roadmap_schema import QueryPlan, SearchQuery, SkillQueries
from services.material_fetcher import fetch_materials
from services.material_fetcher import MAXIMUM_DESCRIPTION_LENGTH, fetch_materials

lesson = SearchResult(kind="video", youtube_id="lesson")
short_clip = SearchResult(kind="video", youtube_id="clip")
course = SearchResult(kind="playlist", youtube_id="course")


def make_video(youtube_id, minutes, language=None, view_count=None):
    return VideoDetails(
        youtube_id=youtube_id,
        title=youtube_id,
        channel="channel",
        description="a" * (MAXIMUM_DESCRIPTION_LENGTH + 200),
        duration=timedelta(minutes=minutes),
        language=language,
        view_count=view_count,
    )


VIDEOS = {
    "lesson": make_video("lesson", 10),
    "clip": make_video("clip", 1),
    "part-1": make_video("part-1", 1, "ar", 100),
    "part-2": make_video("part-2", 20, "ar", 300),
}


class FakeSource:
    def __init__(self, fails=False):
        self.searches = []
        self.fails = fails

    async def search(self, text, language):
        if self.fails:
            raise ConnectionError("quota exceeded")
        self.searches.append(("mixed", text))
        return [lesson, short_clip]

    async def search_playlists(self, text, language):
        self.searches.append(("playlists", text))
        return [course]

    async def fetch_videos(self, video_ids):
        return [VIDEOS[video_id] for video_id in video_ids if video_id in VIDEOS]

    async def fetch_playlists(self, playlist_ids):
        return [
            PlaylistDetails(
                youtube_id=playlist_id,
                title="course",
                channel="channel",
                video_ids=["part-1", "part-2", "deleted"],
            )
            for playlist_id in playlist_ids
        ]

    async def fetch_subscriber_counts(self, channel_ids):
        return {}


class MemoryCache:
    def __init__(self):
        self.entries = {}

    async def find(self, key):
        return self.entries.get(key)

    async def save(self, key, results):
        self.entries[key] = results


def make_plan(*intents):
    queries = [
        SearchQuery(text=intent, language="en", intent=intent) for intent in intents
    ]
    skill = SkillQueries(skill_id="105", skill_name="JWT", queries=queries)
    return QueryPlan(items=[skill])


def fetch_candidates(plan, cache, source):
    material_plan = asyncio.run(fetch_materials(plan, cache, source))
    return material_plan.items[0].candidates


def test_searches_playlists_only_for_full_course_queries():
    source = FakeSource()

    fetch_candidates(make_plan("general", "full_course"), MemoryCache(), source)

    assert sorted(source.searches) == [
        ("mixed", "full_course"),
        ("mixed", "general"),
        ("playlists", "full_course"),
    ]


def test_drops_short_videos_and_duplicates_but_keeps_playlists():
    candidates = fetch_candidates(
        make_plan("general", "full_course"), MemoryCache(), FakeSource()
    )

    assert [item.youtube_id for item in candidates] == ["lesson", "course"]
    assert len(candidates[0].description) == MAXIMUM_DESCRIPTION_LENGTH


def test_summarizes_a_playlist_from_its_available_videos():
    playlist = fetch_candidates(make_plan("full_course"), MemoryCache(), FakeSource())[
        -1
    ]

    assert playlist.video_count == 2
    assert playlist.duration_seconds == 21 * 60
    assert playlist.language == "ar"
    assert playlist.view_count == 200


def test_cached_results_skip_the_search():
    cache = MemoryCache()
    fetch_candidates(make_plan("general"), cache, FakeSource())
    second_source = FakeSource()

    fetch_candidates(make_plan("general"), cache, second_source)

    assert second_source.searches == []


def test_a_full_course_request_does_not_reuse_results_without_playlists():
    cache = MemoryCache()
    fetch_candidates(make_plan("general"), cache, FakeSource())
    second_source = FakeSource()

    fetch_candidates(make_plan("full_course"), cache, second_source)

    assert ("playlists", "full_course") in second_source.searches


def test_a_failed_search_fails_the_whole_request():
    with pytest.raises(ConnectionError):
        fetch_candidates(make_plan("general"), MemoryCache(), FakeSource(fails=True))


@pytest.mark.parametrize(
    "language, is_kept",
    [("ar", True), ("en", True), (None, True), ("hi", False), ("zxx", False)],
)
def test_keeps_only_videos_in_usable_languages(monkeypatch, language, is_kept):
    monkeypatch.setitem(VIDEOS, "lesson", make_video("lesson", 10, language))

    candidates = fetch_candidates(make_plan("general"), MemoryCache(), FakeSource())

    assert [item.youtube_id for item in candidates] == (["lesson"] if is_kept else [])


@pytest.mark.parametrize("unusable_count, is_kept", [(1, True), (2, False), (5, False)])
def test_drops_a_playlist_when_a_fifth_is_unusable(
    monkeypatch, unusable_count, is_kept
):
    video_ids = [f"part-{number}" for number in range(10)]
    for number, video_id in enumerate(video_ids):
        language = "hi" if number < unusable_count else None
        monkeypatch.setitem(VIDEOS, video_id, make_video(video_id, 10, language))

    class TenPartSource(FakeSource):
        async def fetch_playlists(self, playlist_ids):
            return [
                PlaylistDetails(
                    youtube_id=playlist_id,
                    title="course",
                    channel="channel",
                    video_ids=video_ids,
                )
                for playlist_id in playlist_ids
            ]

    candidates = fetch_candidates(
        make_plan("full_course"), MemoryCache(), TenPartSource()
    )

    playlists = [item for item in candidates if item.kind == "playlist"]
    assert bool(playlists) is is_kept
    assert all(playlist.language is None for playlist in playlists)


@pytest.mark.parametrize("minutes, is_kept", [(2, False), (3, False), (4, True)])
def test_drops_standalone_videos_of_three_minutes_or_less(
    monkeypatch, minutes, is_kept
):
    monkeypatch.setitem(VIDEOS, "lesson", make_video("lesson", minutes))

    candidates = fetch_candidates(make_plan("general"), MemoryCache(), FakeSource())

    assert [item.youtube_id for item in candidates] == (["lesson"] if is_kept else [])
