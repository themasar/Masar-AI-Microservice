import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from core.learner_schema import (
    LearningStyleAssessment,
    LearningStyleResult,
    UserResponse,
    build_user_response,
)
from core.question_bank import Answers, check_answers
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


class AssessmentResponse(BaseModel):
    agent: LearningStyleResult
    user: UserResponse


def build_assessment_response(
    assessment: LearningStyleAssessment,
) -> AssessmentResponse:
    return AssessmentResponse(
        agent=LearningStyleResult.model_validate(assessment.model_dump()),
        user=build_user_response(assessment),
    )


@router.post(
    "/",
    response_model=AssessmentResponse,
    responses={
        422: {"description": "The answers do not match the question bank"},
        502: {"description": "The language model failed or returned unusable output"},
    },
)
async def assess_learning_style_endpoint(
    request: AssessmentRequest,
) -> AssessmentResponse:
    question_bank = get_question_bank()

    try:
        check_answers(question_bank, request.answers)
    except ValueError as invalid_answers_error:
        raise HTTPException(
            status_code=422, detail=str(invalid_answers_error)
        ) from invalid_answers_error

    try:
        assessment = await assess_learning_style(request.answers, question_bank)
    except GatewayError as gateway_error:
        logger.error("Learning style assessment failed: %s", gateway_error)
        raise HTTPException(
            status_code=502,
            detail="The learning style assessment could not be completed. Please try again.",
        ) from gateway_error

    return build_assessment_response(assessment)
