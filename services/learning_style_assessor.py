from functools import lru_cache
from pathlib import Path

from core.question_bank import (
    Answers,
    QuestionBank,
    load_question_bank,
    render_answers_for_llm,
)
from core.learner_schema import LearningStyleAssessment
from core.validator import validate_output
from llm.gateway import GatewayError, generate_structured_response
from llm.prompts.learning_style_assessment import (
    LEARNING_STYLE_SYSTEM_INSTRUCTION,
    build_learning_style_user_prompt,
)

QUESTION_BANK_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "learning_preferences_questions_ar_eg.json"
)
MAXIMUM_ASSESSMENT_ATTEMPTS = 2


@lru_cache(maxsize=1)
def get_question_bank() -> QuestionBank:
    return load_question_bank(QUESTION_BANK_PATH)


async def assess_learning_style(
    answers: Answers,
    question_bank: QuestionBank | None = None,
) -> LearningStyleAssessment:
    active_question_bank = (
        question_bank if question_bank is not None else get_question_bank()
    )

    formatted_answers = render_answers_for_llm(active_question_bank, answers)
    user_prompt = build_learning_style_user_prompt(formatted_answers)

    rule_errors: list[str] = []

    for _ in range(MAXIMUM_ASSESSMENT_ATTEMPTS):
        learning_style_result = await generate_structured_response(
            system_instruction=LEARNING_STYLE_SYSTEM_INSTRUCTION,
            user_prompt=user_prompt,
            response_model=LearningStyleAssessment,
        )

        validation_report = validate_output(
            learning_style_result.model_dump(mode="json")
        )
        if validation_report.is_valid:
            return learning_style_result

        rule_errors = validation_report.schema_errors + validation_report.rule_errors

    raise GatewayError(
        f"Assessment broke business rules after {MAXIMUM_ASSESSMENT_ATTEMPTS} attempts: {rule_errors}"
    )
