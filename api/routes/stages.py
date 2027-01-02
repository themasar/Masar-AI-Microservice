import logging
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from api.dependencies import get_search_cache, get_youtube_gateway
from cache.search_cache import SearchCache
from core.learner_schema import LearningStyleResult
from core.roadmap_schema import NonEmptyText
from core.selection_schema import PersonalMaterialPlan
from llm.gateway import GatewayError
from services.material_fetcher import MaterialSource
from services.material_selector import MissingSubtopicsError
from services.query_generator import IncompleteQueryPlanError
from services.stage_pipeline import build_stage_materials
from sources.stage_source import StageNotFoundError
from youtube.gateway import YouTubeGatewayError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/stage", tags=["Stage"])


class StageMaterialsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage_id: NonEmptyText
    preferences: LearningStyleResult


@router.post(
    "/generate_material/",
    response_model=PersonalMaterialPlan,
    responses={
        404: {"description": "The stage does not exist"},
        422: {"description": "A skill has no subtopics"},
        502: {"description": "YouTube or Gemini failed"},
    },
)
async def generate_material_endpoint(
    request: StageMaterialsRequest,
    response: Response,
    cache: Annotated[SearchCache, Depends(get_search_cache)],
    source: Annotated[MaterialSource, Depends(get_youtube_gateway)],
) -> PersonalMaterialPlan:
    started_at = perf_counter()

    try:
        plan = await build_stage_materials(
            request.stage_id, request.preferences, cache, source
        )
    except StageNotFoundError as stage_error:
        raise HTTPException(status_code=404, detail=str(stage_error)) from stage_error
    except MissingSubtopicsError as subtopics_error:
        raise HTTPException(
            status_code=422, detail=str(subtopics_error)
        ) from subtopics_error
    except (
        GatewayError,
        IncompleteQueryPlanError,
        YouTubeGatewayError,
    ) as upstream_error:
        logger.error("Stage pipeline failed: %s", upstream_error)
        raise HTTPException(
            status_code=502,
            detail="The stage materials could not be built. Please try again.",
        ) from upstream_error

    response.headers["X-Pipeline-Seconds"] = f"{perf_counter() - started_at:.2f}"
    return plan
