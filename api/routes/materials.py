import logging
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from api.dependencies import get_search_cache, get_youtube_gateway
from cache.search_cache import SearchCache
from core.material_schema import MaterialPlan
from core.roadmap_schema import QueryPlan
from services.material_fetcher import MaterialSource, fetch_materials
from youtube.gateway import YouTubeGatewayError

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/materials",
    tags=["Materials"],
)


@router.post(
    "/",
    response_model=MaterialPlan,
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
