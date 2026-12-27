import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from core.question_bank import Answers, check_answers
from core.learner_schema import LearningStyleResult
from llm.gateway import GatewayError
from services.learning_style_assessor import assess_learning_style, get_question_bank

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/assessment",
    tags=["Assessment"],
)


class AssessmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: Answers


@router.post(
    "/",
    response_model=LearningStyleResult,
    responses={
        422: {"description": "The answers do not match the question bank"},
        502: {"description": "The language model failed or returned unusable output"},
    },
)
async def assess_learning_style_endpoint(
    request: AssessmentRequest,
) -> LearningStyleResult:
    question_bank = get_question_bank()

    try:
        check_answers(question_bank, request.answers)
    except ValueError as invalid_answers_error:
        raise HTTPException(
            status_code=422, detail=str(invalid_answers_error)
        ) from invalid_answers_error

    try:
        return await assess_learning_style(request.answers, question_bank)
    except GatewayError as gateway_error:
        logger.error("Learning style assessment failed: %s", gateway_error)
        raise HTTPException(
            status_code=502,
            detail="The learning style assessment could not be completed. Please try again.",
        ) from gateway_error
