import json
import sys
from pathlib import Path
from typing import get_args

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pytest
from pydantic import ValidationError

from core.question_bank import (
    OPTION_IDS,
    OPTIONS_PER_QUESTION,
    Question,
    QuestionBank,
    check_answers,
    load_question_bank,
    render_answers_for_llm,
)
from core.learner_schema import (
    LearningPreferences,
    LearningStyleAssessment,
    LearningStyleResult,
    build_user_response,
)
from core.learner_vocabulary import (
    STYLE_DESCRIPTIONS,
    CheckpointStyle,
    ContentFormat,
    ContentLength,
    EnglishComfort,
    GuidanceLevel,
    LearningStyle,
    ProjectScale,
    StuckBehavior,
    TheoryPracticeOrder,
    STYLE_ARABIC_NAMES,
)
from core.validator import validate_output

QUESTION_BANK_PATH = ROOT / "data" / "learning_preferences_questions_ar_eg.json"
EXPECTED_QUESTION_COUNT = 15

VALID_ARABIC_DESCRIPTION = (
    "إنت بتفهم أحسن لما تقرا الفكرة على مهلك وتعرف السبب اللي وراها الأول. "
    "باين من اختياراتك إنك بترتاح لما الشرح يكون مكتوب قدامك بالتفصيل، "
    "فتربط أجزاءه ببعض وتكون صورة كاملة. "
    "عشان كده التطبيق عندك بييجي بعد الفهم، مش قبله."
)
EXPECTED_PREFERENCE_KEYS = {
    "english_comfort",
    "preferred_formats",
    "content_length",
    "theory_practice_order",
    "guidance_level",
    "checkpoint_style",
    "project_scale",
    "stuck_behavior",
}

SINGLE_VALUE_VOCABULARIES = {
    "english_comfort": EnglishComfort,
    "content_length": ContentLength,
    "theory_practice_order": TheoryPracticeOrder,
    "guidance_level": GuidanceLevel,
    "checkpoint_style": CheckpointStyle,
    "project_scale": ProjectScale,
    "stuck_behavior": StuckBehavior,
}

ALL_VOCABULARIES = {**SINGLE_VALUE_VOCABULARIES, "preferred_formats": ContentFormat}


def make_question(number: int) -> Question:
    return Question(
        question=f"Question text number {number}",
        answers=[f"option {letter} of question {number}" for letter in OPTION_IDS],
    )


def make_bank_data(question_count: int) -> dict:
    questions = [make_question(number).model_dump() for number in range(question_count)]
    return {"questions": questions}


@pytest.fixture(scope="module")
def bank():
    return load_question_bank(QUESTION_BANK_PATH)


@pytest.fixture(scope="module")
def valid_answers(bank):
    return {question_id: "a" for question_id in bank.question_ids}


@pytest.fixture
def valid_result():
    return {
        "primary_style": LearningStyle.HANDS_ON.value,
        "secondary_style": LearningStyle.CONCEPTUAL.value,
        "preferences": {
            "english_comfort": "advanced",
            "preferred_formats": ["video", "interactive_course"],
            "content_length": "medium",
            "theory_practice_order": "example_first",
            "guidance_level": "light_hints",
            "checkpoint_style": "build_a_project",
            "project_scale": "progressive_projects",
            "stuck_behavior": "keep_experimenting",
        },
        "description": (
            "Learns by experimenting with working examples, prefers medium-length "
            "videos followed by interactive practice, and works mostly alone."
        ),
        "arabic_description": VALID_ARABIC_DESCRIPTION,
    }


class TestStyleDefinitions:
    def test_every_style_has_a_description(self):
        assert set(LearningStyle) == set(STYLE_DESCRIPTIONS)

    def test_style_values_are_unique(self):
        style_values = [style.value for style in LearningStyle]

        assert len(style_values) == len(set(style_values))

    @pytest.mark.parametrize("vocabulary_name", ALL_VOCABULARIES)
    def test_vocabulary_is_not_empty_and_has_no_duplicates(self, vocabulary_name):
        values = get_args(ALL_VOCABULARIES[vocabulary_name])

        assert values
        assert len(values) == len(set(values))

    def test_new_vocabulary_values_exist(self):
        assert "example_first" in get_args(TheoryPracticeOrder)
        assert "progressive_projects" in get_args(ProjectScale)


class TestOutputSchema:
    def test_preferences_have_exactly_the_expected_keys(self):
        assert set(LearningPreferences.model_fields) == EXPECTED_PREFERENCE_KEYS

    def test_valid_result_is_parsed(self, valid_result):
        result = LearningStyleResult.model_validate(valid_result)

        assert result.primary_style == LearningStyle.HANDS_ON
        assert result.secondary_style == LearningStyle.CONCEPTUAL
        assert result.preferences.preferred_formats == ["video", "interactive_course"]

    @pytest.mark.parametrize("field_name", SINGLE_VALUE_VOCABULARIES)
    def test_every_vocabulary_value_is_accepted(self, valid_result, field_name):
        for value in get_args(SINGLE_VALUE_VOCABULARIES[field_name]):
            valid_result["preferences"][field_name] = value

            LearningStyleResult.model_validate(valid_result)

    def test_every_content_format_is_accepted(self, valid_result):
        for content_format in get_args(ContentFormat):
            valid_result["preferences"]["preferred_formats"] = [content_format]

            LearningStyleResult.model_validate(valid_result)

    @pytest.mark.parametrize("field_name", ALL_VOCABULARIES)
    def test_value_outside_vocabulary_is_rejected(self, valid_result, field_name):
        is_list_field = field_name == "preferred_formats"
        valid_result["preferences"][field_name] = (
            ["not_a_real_value"] if is_list_field else "not_a_real_value"
        )

        with pytest.raises(ValidationError):
            LearningStyleResult.model_validate(valid_result)

    def test_unknown_top_level_field_is_ignored(self, valid_result):
        valid_result["unexpected_field"] = "something"

        result = LearningStyleResult.model_validate(valid_result)

        assert "unexpected_field" not in result.model_dump()

    def test_unknown_preference_field_is_ignored(self, valid_result):
        valid_result["preferences"]["unexpected_field"] = "something"

        result = LearningStyleResult.model_validate(valid_result)

        assert "unexpected_field" not in result.preferences.model_dump()

    def test_missing_description_is_rejected(self, valid_result):
        valid_result.pop("description")

        with pytest.raises(ValidationError):
            LearningStyleResult.model_validate(valid_result)

    def test_empty_preferred_formats_are_rejected(self, valid_result):
        valid_result["preferences"]["preferred_formats"] = []

        with pytest.raises(ValidationError):
            LearningStyleResult.model_validate(valid_result)

    def test_more_than_three_preferred_formats_are_rejected(self, valid_result):
        valid_result["preferences"]["preferred_formats"] = [
            "video",
            "article",
            "book",
            "podcast",
        ]

        with pytest.raises(ValidationError):
            LearningStyleResult.model_validate(valid_result)

    def test_repeated_preferred_formats_are_rejected(self, valid_result):
        valid_result["preferences"]["preferred_formats"] = ["video", "video"]

        with pytest.raises(ValidationError):
            LearningStyleResult.model_validate(valid_result)

    def test_too_short_description_is_rejected(self, valid_result):
        valid_result["description"] = "Too short."

        with pytest.raises(ValidationError):
            LearningStyleResult.model_validate(valid_result)

    def test_too_long_description_is_rejected(self, valid_result):
        valid_result["description"] = "x" * 601

        with pytest.raises(ValidationError):
            LearningStyleResult.model_validate(valid_result)

    def test_every_preference_field_documents_its_decision_rule(self):
        json_schema = LearningPreferences.model_json_schema()

        for field_name, field_schema in json_schema["properties"].items():
            assert field_schema.get("description"), (
                f"{field_name} has no description for the assessor"
            )


class TestQuestionBankFile:
    def test_bank_loads_successfully(self, bank):
        assert isinstance(bank, QuestionBank)

    def test_file_contains_only_the_minimal_keys(self):
        raw_bank = json.loads(QUESTION_BANK_PATH.read_text(encoding="utf-8"))

        assert set(raw_bank) == {"questions"}

        for raw_question in raw_bank["questions"]:
            assert set(raw_question) == {"question", "answers"}

    def test_question_count_matches_the_expected_count(self, bank):
        assert len(bank.questions) == EXPECTED_QUESTION_COUNT

    def test_derived_ids_are_sequential(self, bank):
        expected_ids = [f"q{number}" for number in range(1, len(bank.questions) + 1)]

        assert bank.question_ids == expected_ids

    def test_every_question_has_four_filled_distinct_answers(self, bank):
        for question in bank.questions:
            assert len(question.answers) == OPTIONS_PER_QUESTION
            assert all(answer.strip() for answer in question.answers)
            assert len(set(question.answers)) == OPTIONS_PER_QUESTION

    def test_question_texts_are_unique(self, bank):
        question_texts = [question.question for question in bank.questions]

        assert len(question_texts) == len(set(question_texts))


class TestQuestionBankValidation:
    def test_well_formed_bank_is_accepted(self):
        QuestionBank.model_validate(make_bank_data(EXPECTED_QUESTION_COUNT))

    def test_question_with_three_answers_is_rejected(self):
        with pytest.raises(ValidationError):
            Question(question="Only three options", answers=["a", "b", "c"])

    def test_question_with_five_answers_is_rejected(self):
        with pytest.raises(ValidationError):
            Question(question="Five options", answers=["a", "b", "c", "d", "e"])

    def test_duplicate_answers_are_rejected(self):
        with pytest.raises(ValidationError):
            Question(question="Repeated option", answers=["a", "b", "c", "c"])

    def test_blank_answer_is_rejected(self):
        with pytest.raises(ValidationError):
            Question(question="Blank option", answers=["a", "b", "c", "   "])

    def test_blank_question_text_is_rejected(self):
        with pytest.raises(ValidationError):
            Question(question="", answers=["a", "b", "c", "d"])

    def test_unknown_question_field_is_rejected(self):
        with pytest.raises(ValidationError):
            Question.model_validate(
                {"question": "text", "answers": ["a", "b", "c", "d"], "id": "q1"}
            )

    def test_bank_with_too_few_questions_is_rejected(self):
        with pytest.raises(ValidationError):
            QuestionBank.model_validate(make_bank_data(7))

    def test_bank_with_repeated_question_is_rejected(self):
        bank_data = make_bank_data(EXPECTED_QUESTION_COUNT)
        bank_data["questions"][1] = bank_data["questions"][0]

        with pytest.raises(ValidationError):
            QuestionBank.model_validate(bank_data)

    def test_unknown_bank_field_is_rejected(self):
        bank_data = make_bank_data(EXPECTED_QUESTION_COUNT)
        bank_data["version"] = 1

        with pytest.raises(ValidationError):
            QuestionBank.model_validate(bank_data)


class TestAnswerChecking:
    def test_valid_answers_are_accepted(self, bank, valid_answers):
        check_answers(bank, valid_answers)

    def test_every_option_letter_is_accepted(self, bank):
        for option_id in OPTION_IDS:
            check_answers(
                bank, {question_id: option_id for question_id in bank.question_ids}
            )

    def test_missing_answer_is_rejected(self, bank, valid_answers):
        answers = valid_answers.copy()
        answers.pop(bank.question_ids[0])

        with pytest.raises(ValueError):
            check_answers(bank, answers)

    def test_extra_answer_is_rejected(self, bank, valid_answers):
        answers = valid_answers.copy()
        answers["q999"] = "a"

        with pytest.raises(ValueError):
            check_answers(bank, answers)

    def test_unknown_option_letter_is_rejected(self, bank, valid_answers):
        answers = valid_answers.copy()
        answers[bank.question_ids[0]] = "z"

        with pytest.raises(ValueError):
            check_answers(bank, answers)


class TestLlmRendering:
    def test_rendering_includes_every_question_and_option_text(
        self, bank, valid_answers
    ):
        rendered = render_answers_for_llm(bank, valid_answers)

        for question_id, question in zip(bank.question_ids, bank.questions):
            assert f"{question_id} - {question.question}" in rendered

            for answer_text in question.answers:
                assert answer_text in rendered

    def test_chosen_line_contains_the_selected_option_text(self, bank):
        answers = {question_id: "c" for question_id in bank.question_ids}

        rendered = render_answers_for_llm(bank, answers)

        for question in bank.questions:
            assert f"Chosen: c) {question.answers[2]}" in rendered

    def test_rendering_rejects_invalid_answers(self, bank):
        with pytest.raises(ValueError):
            render_answers_for_llm(bank, {})


class TestOutputValidator:
    def test_valid_output_passes(self, valid_result):
        report = validate_output(valid_result)

        assert report.is_valid
        assert report.result is not None
        assert not report.schema_errors
        assert not report.rule_errors

    def test_same_primary_and_secondary_style_is_a_rule_error(self, valid_result):
        valid_result["secondary_style"] = valid_result["primary_style"]

        report = validate_output(valid_result)

        assert not report.is_valid
        assert not report.schema_errors
        assert "secondary_style must differ from primary_style" in report.rule_errors

    def test_whitespace_only_description_is_a_rule_error(self, valid_result):
        valid_result["description"] = " " * 50

        report = validate_output(valid_result)

        assert not report.is_valid
        assert not report.schema_errors
        assert "description must not be blank" in report.rule_errors

    def test_unknown_style_is_a_schema_error_naming_the_field(self, valid_result):
        valid_result["primary_style"] = "Unknown Style"

        report = validate_output(valid_result)

        assert not report.is_valid
        assert report.result is None
        assert any("primary_style" in error for error in report.schema_errors)

    def test_missing_preference_is_a_schema_error_naming_the_field(self, valid_result):
        valid_result["preferences"].pop("english_comfort")

        report = validate_output(valid_result)

        assert not report.is_valid
        assert any(
            "preferences.english_comfort" in error for error in report.schema_errors
        )

    def test_value_outside_vocabulary_is_a_schema_error(self, valid_result):
        valid_result["preferences"]["content_length"] = "forever"

        report = validate_output(valid_result)

        assert not report.is_valid
        assert any(
            "preferences.content_length" in error for error in report.schema_errors
        )

    def test_empty_dictionary_reports_errors_without_raising(self):
        report = validate_output({})

        assert not report.is_valid
        assert report.result is None
        assert report.schema_errors

    def test_old_flag_style_output_is_rejected(self):
        old_style_output = {
            "primary_style": LearningStyle.HANDS_ON.value,
            "secondary_style": LearningStyle.CONCEPTUAL.value,
            "preferences": {"video_based": True, "audio_based": False},
        }

        report = validate_output(old_style_output)

        assert not report.is_valid
        assert report.schema_errors


class TestArabicDescription:
    def test_missing_arabic_description_is_a_schema_error(self, valid_result):
        valid_result.pop("arabic_description")

        report = validate_output(valid_result)

        assert any("arabic_description" in error for error in report.schema_errors)

    @pytest.mark.parametrize("arabic_description", ["قصير", "ا" * 901])
    def test_wrong_length_is_a_schema_error(self, valid_result, arabic_description):
        valid_result["arabic_description"] = arabic_description

        report = validate_output(valid_result)

        assert any("arabic_description" in error for error in report.schema_errors)

    def test_blank_arabic_description_is_a_rule_error(self, valid_result):
        valid_result["arabic_description"] = " " * 200

        report = validate_output(valid_result)

        assert "arabic_description must not be blank" in report.rule_errors


class TestUserResponse:
    def test_user_response_is_fully_arabic(self, valid_result):
        assessment = LearningStyleAssessment.model_validate(valid_result)

        user_response = build_user_response(assessment)

        assert user_response.model_dump() == {
            "primary_style": STYLE_ARABIC_NAMES[LearningStyle.HANDS_ON],
            "secondary_style": STYLE_ARABIC_NAMES[LearningStyle.CONCEPTUAL],
            "description": VALID_ARABIC_DESCRIPTION,
        }
