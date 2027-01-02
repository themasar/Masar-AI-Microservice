import logging
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from api.dependencies import get_search_cache, get_youtube_gateway
from cache.search_cache import SearchCache
from core.material_schema import MaterialPlan
from core.roadmap_schema import QueryPlan
from core.selection_schema import PersonalMaterialPlan, PersonalMaterialsRequest
from llm.gateway import GatewayError
from services.material_fetcher import MaterialSource, fetch_materials
from services.material_selector import (
    MissingSubtopicsError,
    attach_subtopics,
    require_subtopics,
    select_materials,
)
from sources.stage_source import StageNotFoundError, get_subtopics_by_skill_id
from youtube.gateway import YouTubeGatewayError

logger = logging.getLogger(__name__)

FIELDS_HIDDEN_FROM_MATERIALS_RESPONSE = {
    "items": {"__all__": {"candidates": {"__all__": {"videos"}}}}
}

router = APIRouter(
    prefix="/materials",
    tags=["Materials"],
)


@router.post(
    "/",
    response_model=MaterialPlan,
    response_model_exclude=FIELDS_HIDDEN_FROM_MATERIALS_RESPONSE,
    responses={502: {"description": "YouTube could not be reached or refused"}},
)
async def fetch_materials_endpoint(
    query_plan: QueryPlan,
    response: Response,
    cache: Annotated[SearchCache, Depends(get_search_cache)],
    source: Annotated[MaterialSource, Depends(get_youtube_gateway)],
) -> MaterialPlan:
    started_at = perf_counter()

    try:
        material_plan = await fetch_materials(query_plan, cache, source)
    except YouTubeGatewayError as youtube_error:
        logger.error("Material fetching failed: %s", youtube_error)
        raise HTTPException(
            status_code=502,
            detail="The learning material could not be fetched. Please try again.",
        ) from youtube_error

    response.headers["X-Fetch-Seconds"] = f"{perf_counter() - started_at:.2f}"
    return material_plan


@router.post(
    "/personal/",
    response_model=PersonalMaterialPlan,
    responses={
        404: {"description": "The stage does not exist"},
        422: {"description": "A skill has no subtopics"},
        502: {"description": "YouTube or Gemini failed"},
    },
)
async def select_personal_materials_endpoint(
    request: PersonalMaterialsRequest,
    cache: Annotated[SearchCache, Depends(get_search_cache)],
    source: Annotated[MaterialSource, Depends(get_youtube_gateway)],
) -> PersonalMaterialPlan:
    subtopics_by_skill_id = _load_subtopics(request)

    try:
        material_plan = await fetch_materials(request.query_plan, cache, source)
        skills = attach_subtopics(material_plan, subtopics_by_skill_id)
        return await select_materials(request.learner, skills)
    except (YouTubeGatewayError, GatewayError) as upstream_error:
        logger.error("Material selection failed: %s", upstream_error)
        raise HTTPException(
            status_code=502,
            detail="The materials could not be selected. Please try again.",
        ) from upstream_error


def _load_subtopics(request: PersonalMaterialsRequest) -> dict[str, list[str]]:
    try:
        subtopics_by_skill_id = get_subtopics_by_skill_id(request.stage_id)
        skill_ids = [item.skill_id for item in request.query_plan.items]
        require_subtopics(skill_ids, subtopics_by_skill_id)
    except StageNotFoundError as stage_error:
        raise HTTPException(status_code=404, detail=str(stage_error)) from stage_error
    except MissingSubtopicsError as subtopics_error:
        raise HTTPException(
            status_code=422, detail=str(subtopics_error)
        ) from subtopics_error

    return subtopics_by_skill_id
