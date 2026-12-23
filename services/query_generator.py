from collections.abc import Awaitable, Callable


from core.roadmap_schema import NamedQueryPlan, NamedSkillQueries, QueryPlan, Stage
from core.schema import LearningStyleResult
from llm.prompts.query_generation import (
    QUERY_GENERATION_SYSTEM_PROMPT,
    QUERY_GENERATION_USER_PROMPT_TEMPLATE,
)

StructuredGenerator = Callable[[str, str, type[QueryPlan]], Awaitable[QueryPlan]]


class IncompleteQueryPlanError(Exception):
    """The model's plan does not cover each skill of the stage exactly once."""


async def generate_queries(
    stage: Stage,
    preferences: LearningStyleResult,
    generate_structured: StructuredGenerator,
) -> NamedQueryPlan:
    user_prompt = _build_user_prompt(stage, preferences)
    query_plan = await generate_structured(
        QUERY_GENERATION_SYSTEM_PROMPT, user_prompt, QueryPlan
    )
    _verify_skill_coverage(stage, query_plan)
    return _attach_skill_names(stage, query_plan)


def _attach_skill_names(stage: Stage, query_plan: QueryPlan) -> NamedQueryPlan:
    queries_by_skill_id = {item.skill_id: item.queries for item in query_plan.items}
    return NamedQueryPlan(
        items=[
            NamedSkillQueries(
                skill_id=skill.skill_id,
                skill_name=skill.name,
                queries=queries_by_skill_id[skill.skill_id],
            )
            for skill in stage.skills
        ]
    )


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
