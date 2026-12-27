from typing import Literal

from pydantic import BaseModel, Field

from core.material_schema import MaterialKind, SkillMaterials
from core.roadmap_schema import NonEmptyText
from core.learner_schema import LearningStyleResult

SelectionRelation = Literal["complement", "backup"]

MAXIMUM_MATERIALS_PER_SKILL = 2

FIELDS_HIDDEN_FROM_SELECTION = {
    "learner": {"preferences": {"checkpoint_style", "project_scale", "stuck_behavior"}}
}


class SkillToSelect(SkillMaterials):
    subtopics: list[NonEmptyText]


class SelectionPrompt(BaseModel):
    learner: LearningStyleResult
    skills: list[SkillToSelect]


class MaterialChoice(BaseModel):
    youtube_id: str
    description: str
    covered_topics: list[str]


class SkillChoice(BaseModel):
    skill_id: str
    materials: list[MaterialChoice] = Field(max_length=MAXIMUM_MATERIALS_PER_SKILL)
    relation: SelectionRelation | None
    missing_topics: list[str]


class SelectionChoices(BaseModel):
    skills: list[SkillChoice]


class SelectedMaterial(MaterialChoice):
    kind: MaterialKind
    title: str
    url: str


class PersonalSkillMaterials(BaseModel):
    skill_id: NonEmptyText
    skill_name: NonEmptyText
    materials: list[SelectedMaterial]
    relation: SelectionRelation | None
    missing_topics: list[str]


class PersonalMaterialPlan(BaseModel):
    items: list[PersonalSkillMaterials]
