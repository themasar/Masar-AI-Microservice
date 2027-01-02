from cache.search_cache import SearchCache
from core.learner_schema import LearningStyleResult
from core.selection_schema import PersonalMaterialPlan
from llm.gateway import generate_structured_response
from services.material_fetcher import MaterialSource, fetch_materials
from services.material_selector import (
    attach_subtopics,
    require_subtopics,
    select_materials,
)
from services.query_generator import generate_queries
from sources.stage_source import get_stage, get_subtopics_by_skill_id


async def build_stage_materials(
    stage_id: str,
    learner: LearningStyleResult,
    cache: SearchCache,
    source: MaterialSource,
    generate=generate_structured_response,
) -> PersonalMaterialPlan:
    stage = get_stage(stage_id)
    subtopics_by_skill_id = get_subtopics_by_skill_id(stage_id)
    require_subtopics([skill.skill_id for skill in stage.skills], subtopics_by_skill_id)

    query_plan = await generate_queries(stage, learner, generate, subtopics_by_skill_id)
    material_plan = await fetch_materials(query_plan, cache, source)
    skills = attach_subtopics(material_plan, subtopics_by_skill_id)
    return await select_materials(learner, skills, generate)
