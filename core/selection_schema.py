from typing import Literal

from pydantic import BaseModel, Field

from core.learner_schema import LearningStyleResult
from core.material_schema import MaterialKind, SkillMaterials
from core.roadmap_schema import NonEmptyText, QueryPlan

SelectionRelation = Literal["complement", "backup", "optional"]

MAXIMUM_MATERIALS_PER_SKILL = 2

FIELDS_HIDDEN_FROM_SELECTION = {
    "learner": {"preferences": {"checkpoint_style", "project_scale", "stuck_behavior"}}
}


class SkillToSelect(SkillMaterials):
    subtopics: list[NonEmptyText]


class SelectionPrompt(BaseModel):
    learner: LearningStyleResult
    skills: list[SkillToSelect]


class PersonalMaterialsRequest(BaseModel):
    stage_id: NonEmptyText
    query_plan: QueryPlan
    learner: LearningStyleResult


class VideoChoice(BaseModel):
    youtube_id: str
    covered_topics: list[str]


class MaterialSummary(BaseModel):
    youtube_id: str
    description: str
    covered_topics: list[str]
    note: str
    arabic_message: str


class MaterialChoice(MaterialSummary):
    videos_to_watch: list[VideoChoice]


class SkillChoice(BaseModel):
    skill_id: str
    materials: list[MaterialChoice] = Field(max_length=MAXIMUM_MATERIALS_PER_SKILL)
    relation: SelectionRelation | None
    missing_topics: list[str]


class SelectionChoices(BaseModel):
    skills: list[SkillChoice]


class SelectedVideo(VideoChoice):
    title: str
    url: str
    duration_seconds: int


class SelectedMaterial(MaterialSummary):
    kind: MaterialKind
    title: str
    url: str
    videos_to_watch: list[SelectedVideo]


class PersonalSkillMaterials(BaseModel):
    skill_id: NonEmptyText
    skill_name: NonEmptyText
    materials: list[SelectedMaterial]
    relation: SelectionRelation | None
    missing_topics: list[str]


class PersonalMaterialPlan(BaseModel):
    items: list[PersonalSkillMaterials]
