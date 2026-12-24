from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

MAXIMUM_QUERIES_PER_SKILL = 2

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
QueryLanguage = Literal["ar", "en"]
QueryIntent = Literal["general", "explanation", "full_course", "practice"]


class Skill(BaseModel):
    skill_id: NonEmptyText
    name: NonEmptyText


class Stage(BaseModel):
    name: NonEmptyText
    skills: list[Skill] = Field(min_length=1)

    @field_validator("skills")
    @classmethod
    def reject_duplicate_skill_ids(cls, skills: list[Skill]) -> list[Skill]:
        unique_skill_ids = {skill.skill_id for skill in skills}
        if len(unique_skill_ids) != len(skills):
            raise ValueError("Every skill in a stage must have a unique skill_id")
        return skills


class SearchQuery(BaseModel):
    text: NonEmptyText
    language: QueryLanguage
    intent: QueryIntent


class SkillQueries(BaseModel):
    skill_id: NonEmptyText
    skill_name: NonEmptyText
    queries: list[SearchQuery] = Field(
        min_length=1, max_length=MAXIMUM_QUERIES_PER_SKILL
    )


class QueryPlan(BaseModel):
    items: list[SkillQueries] = Field(min_length=1)
