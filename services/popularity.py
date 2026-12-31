from collections.abc import Iterable
from datetime import datetime
from functools import partial
from math import log1p
from statistics import fmean

from core.material_schema import VideoDetails

PRIOR_LIKES = 30
PRIOR_VIEWS = 1000
PRIOR_SUBSCRIBERS = 1000
MINIMUM_AGE_IN_DAYS = 1


def score_popularity(
    video_groups: list[list[VideoDetails]],
    subscriber_counts: dict[str, int],
    now: datetime,
) -> list[float | None]:
    measures = (
        partial(_measure_reach, now=now),
        _measure_approval,
        partial(_measure_breakout, subscriber_counts=subscriber_counts),
    )
    term_ranks = [
        _rank([_average(map(measure, videos)) for videos in video_groups])
        for measure in measures
    ]
    return [_average(ranks) for ranks in zip(*term_ranks)]


def _measure_reach(video: VideoDetails, now: datetime) -> float | None:
    if video.view_count is None or video.published_at is None:
        return None
    age_in_days = max((now - video.published_at).days, MINIMUM_AGE_IN_DAYS)
    return log1p(video.view_count / age_in_days)


def _measure_approval(video: VideoDetails) -> float | None:
    if video.view_count is None or video.like_count is None:
        return None
    return (video.like_count + PRIOR_LIKES) / (video.view_count + PRIOR_VIEWS)


def _measure_breakout(
    video: VideoDetails, subscriber_counts: dict[str, int]
) -> float | None:
    subscriber_count = subscriber_counts.get(video.channel_id)
    if video.view_count is None or subscriber_count is None:
        return None
    return log1p(video.view_count / (subscriber_count + PRIOR_SUBSCRIBERS))


def _average(values: Iterable[float | None]) -> float | None:
    known_values = [value for value in values if value is not None]
    return fmean(known_values) if known_values else None


def _rank(values: list[float | None]) -> list[float | None]:
    known_values = [value for value in values if value is not None]
    return [
        None if value is None else _percentile(value, known_values) for value in values
    ]


def _percentile(value: float, known_values: list[float]) -> float:
    if len(known_values) == 1:
        return 0.5
    below_count = sum(other < value for other in known_values)
    tied_count = sum(other == value for other in known_values) - 1
    return (below_count + tied_count / 2) / (len(known_values) - 1)
