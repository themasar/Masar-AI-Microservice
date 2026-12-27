from collections.abc import Awaitable, Callable

from core.roadmap_schema import QueryPlan, Stage
from core.learner_schema import LearningStyleResult
from llm.prompts.query_generation import (
    QUERY_GENERATION_SYSTEM_PROMPT,
    QUERY_GENERATION_USER_PROMPT_TEMPLATE,
)

StructuredGenerator = Callable[[str, str, type[QueryPlan]], Awaitable[QueryPlan]]


class IncompleteQueryPlanError(Exception):
    pass


async def generate_queries(
    stage: Stage,
    preferences: LearningStyleResult,
    generate_structured: StructuredGenerator,
) -> QueryPlan:
    user_prompt = _build_user_prompt(stage, preferences)
    query_plan = await generate_structured(
        QUERY_GENERATION_SYSTEM_PROMPT, user_prompt, QueryPlan
    )
    _verify_skill_coverage(stage, query_plan)
    return _align_with_stage(stage, query_plan)


def _build_user_prompt(stage: Stage, preferences: LearningStyleResult) -> str:
    return QUERY_GENERATION_USER_PROMPT_TEMPLATE.format(
        stage_json=stage.model_dump_json(),
        preferences_json=preferences.model_dump_json(),
    )


def _verify_skill_coverage(stage: Stage, query_plan: QueryPlan) -> None:
    expected_skill_ids = sorted(skill.skill_id for skill in stage.skills)
    returned_skill_ids = sorted(item.skill_id for item in query_plan.items)
    if expected_skill_ids != returned_skill_ids:
        raise IncompleteQueryPlanError(
            f"Expected skill IDs {expected_skill_ids}, received {returned_skill_ids}"
        )


def _align_with_stage(stage: Stage, query_plan: QueryPlan) -> QueryPlan:
    planned_skills = {item.skill_id: item for item in query_plan.items}
    return QueryPlan(
        items=[
            planned_skills[skill.skill_id].model_copy(update={"skill_name": skill.name})
            for skill in stage.skills
        ]
    )
