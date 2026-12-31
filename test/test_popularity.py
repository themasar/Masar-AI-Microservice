from datetime import UTC, datetime, timedelta

from core.material_schema import VideoDetails
from services.popularity import score_popularity

NOW = datetime(2026, 12, 31, tzinfo=UTC)


def make_video(channel_id: str, views: int, likes: int | None) -> VideoDetails:
    return VideoDetails(
        youtube_id=channel_id,
        title="Title",
        channel="Channel",
        duration=timedelta(minutes=10),
        channel_id=channel_id,
        published_at=NOW - timedelta(days=100),
        view_count=views,
        like_count=likes,
    )


def test_small_channel_breakout_beats_big_channel_miss():
    groups = [
        [make_video("small", 100_000, 5_000)],
        [make_video("huge", 20_000, 400)],
    ]

    scores = score_popularity(groups, {"small": 2_000, "huge": 2_000_000}, NOW)

    assert scores == [1.0, 0.0]


def test_missing_terms_are_left_out_of_the_average():
    groups = [[make_video("first", 500, None)], [make_video("second", 100, None)]]

    scores = score_popularity(groups, {}, NOW)

    assert scores == [1.0, 0.0]
