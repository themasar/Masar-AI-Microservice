import logging
from time import perf_counter

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from core.roadmap_schema import QueryPlan
from core.learner_schema import LearningStyleResult
from llm.gateway import GatewayError, generate_structured_response
from services.query_generator import IncompleteQueryPlanError, generate_queries
from sources.stage_source import (
    StageNotFoundError,
    get_stage,
    get_subtopics_by_skill_id,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/queries",
    tags=["Queries"],
)


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage_id: str
    preferences: LearningStyleResult


@router.post(
    "/",
    response_model=QueryPlan,
    responses={
        404: {"description": "No stage exists with the given ID"},
        502: {"description": "The language model failed or returned unusable output"},
    },
)
async def generate_queries_endpoint(
    request: QueryRequest,
    response: Response,
) -> QueryPlan:
    try:
        stage = get_stage(request.stage_id)
    except StageNotFoundError as missing_stage_error:
        raise HTTPException(
            status_code=404, detail=str(missing_stage_error)
        ) from missing_stage_error

    started_at = perf_counter()

    try:
        query_plan = await generate_queries(
            stage,
            request.preferences,
            generate_structured_response,
            get_subtopics_by_skill_id(request.stage_id),
        )
    except (GatewayError, IncompleteQueryPlanError) as generation_error:
        logger.error("Query generation failed: %s", generation_error)
        raise HTTPException(
            status_code=502,
            detail="The search queries could not be generated. Please try again.",
        ) from generation_error

    response.headers["X-Generation-Seconds"] = f"{perf_counter() - started_at:.2f}"
    return query_plan
