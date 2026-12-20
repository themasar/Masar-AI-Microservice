from fastapi import APIRouter
from pydantic import BaseModel

from core.question_bank import OPTION_IDS
from services.learning_style_assessor import get_question_bank

router = APIRouter(
    prefix="/questions",
    tags=["Questions"],
)


class OptionResponse(BaseModel):
    id: str
    text: str


class QuestionResponse(BaseModel):
    id: str
    text: str
    options: list[OptionResponse]


class QuestionsResponse(BaseModel):
    questions: list[QuestionResponse]


@router.get("/", response_model=QuestionsResponse)
def get_questions() -> QuestionsResponse:
    question_bank = get_question_bank()

    return QuestionsResponse(
        questions=[
            QuestionResponse(
                id=question_id,
                text=question.question,
                options=[
                    OptionResponse(id=option_id, text=option_text)
                    for option_id, option_text in zip(OPTION_IDS, question.answers)
                ],
            )
            for question_id, question in zip(
                question_bank.question_ids, question_bank.questions
            )
        ]
    )
