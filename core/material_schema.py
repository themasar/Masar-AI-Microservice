from typing import Literal
from datetime import datetime, timedelta
from datetime import timedelta
import re
from pydantic import (
    BaseModel,
    Field,
    NonNegativeInt,
    PositiveInt,
    computed_field,
    field_validator,
)

from core.roadmap_schema import NonEmptyText, QueryLanguage

MaterialKind = Literal["video", "playlist"]

ARABIC_LETTER = re.compile("[\u0621-\u064a]")

URL_PREFIXES: dict[MaterialKind, str] = {
    "video": "https://www.youtube.com/watch?v=",
    "playlist": "https://www.youtube.com/playlist?list=",
}

MAXIMUM_TAGS = 10


class CacheKey(BaseModel, frozen=True):
    skill_id: NonEmptyText
    language: QueryLanguage
    includes_playlist_search: bool = False


class SearchResult(BaseModel, frozen=True):
    kind: MaterialKind
    youtube_id: NonEmptyText


class PlaylistVideo(BaseModel, frozen=True):
    youtube_id: NonEmptyText
    title: NonEmptyText
    duration_seconds: NonNegativeInt


class Material(SearchResult, frozen=True):
    title: NonEmptyText
    channel: NonEmptyText
    description: str = ""
    duration_seconds: NonNegativeInt
    video_count: PositiveInt
    language: str | None = None
    tags: list[str] = Field(default_factory=list)
    view_count: NonNegativeInt | None = None
    popularity_score: float | None = None
    videos: list[PlaylistVideo] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def keep_first_tags(cls, tags: list[str]) -> list[str]:
        return tags[:MAXIMUM_TAGS]

    @computed_field
    @property
    def title_has_arabic(self) -> bool:
        return ARABIC_LETTER.search(self.title) is not None

    @computed_field
    @property
    def url(self) -> str:
        return URL_PREFIXES[self.kind] + self.youtube_id


class SkillMaterials(BaseModel):
    skill_id: NonEmptyText
    skill_name: NonEmptyText
    candidates: list[Material]


class MaterialPlan(BaseModel):
    items: list[SkillMaterials]


class VideoDetails(BaseModel, frozen=True):
    youtube_id: NonEmptyText
    title: NonEmptyText
    channel: NonEmptyText
    description: str = ""
    duration: timedelta
    language: str | None = None
    tags: list[str] = Field(default_factory=list)
    view_count: NonNegativeInt | None = None
    channel_id: str | None = None
    published_at: datetime | None = None
    like_count: NonNegativeInt | None = None


class PlaylistDetails(BaseModel, frozen=True):
    youtube_id: NonEmptyText
    title: NonEmptyText
    channel: NonEmptyText
    description: str = ""
    video_ids: list[NonEmptyText]
