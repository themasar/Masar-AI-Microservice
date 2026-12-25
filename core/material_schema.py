from typing import Literal
from datetime import timedelta
import re
from pydantic import BaseModel, Field, NonNegativeInt, PositiveInt, computed_field

from core.roadmap_schema import NonEmptyText, QueryLanguage

MaterialKind = Literal["video", "playlist"]

ARABIC_LETTER = re.compile("[\u0621-\u064a]")

URL_PREFIXES: dict[MaterialKind, str] = {
    "video": "https://www.youtube.com/watch?v=",
    "playlist": "https://www.youtube.com/playlist?list=",
}


class CacheKey(BaseModel, frozen=True):
    skill_id: NonEmptyText
    language: QueryLanguage
    includes_playlist_search: bool = False


class SearchResult(BaseModel, frozen=True):
    kind: MaterialKind
    youtube_id: NonEmptyText


class Material(SearchResult, frozen=True):
    title: NonEmptyText
    channel: NonEmptyText
    description: str = ""
    duration_seconds: NonNegativeInt
    video_count: PositiveInt
    language: str | None = None
    tags: list[str] = Field(default_factory=list)
    view_count: NonNegativeInt | None = None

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


class PlaylistDetails(BaseModel, frozen=True):
    youtube_id: NonEmptyText
    title: NonEmptyText
    channel: NonEmptyText
    description: str = ""
    video_ids: list[NonEmptyText]
