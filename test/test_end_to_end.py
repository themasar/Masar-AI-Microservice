import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.genai import errors

from api.main import app
from core.learner_vocabulary import LearningStyle, STYLE_ARABIC_NAMES
from llm.prompts.learning_style_assessment import LEARNING_STYLE_SYSTEM_INSTRUCTION
from services.learning_style_assessor import get_question_bank

TEST_MODEL_NAME = "fake-model-for-tests"
ASSESSMENT_URL = "/assessment/"
QUESTIONS_URL = "/questions/"
ARABIC_DESCRIPTION = (
    "إنت بتفهم أحسن لما تقرا الفكرة على مهلك وتعرف السبب اللي وراها الأول. "
    "باين من اختياراتك إنك بترتاح لما الشرح يكون مكتوب قدامك بالتفصيل، "
    "فتربط أجزاءه ببعض وتكون صورة كاملة. "
    "عشان كده التطبيق عندك بييجي بعد الفهم، مش قبله."
)


class FakeGeminiClient:
    def __init__(self, scripted_outcomes):
        self.scripted_outcomes = list(scripted_outcomes)
        self.received_calls = []
        self.aio = SimpleNamespace(
            models=SimpleNamespace(generate_content=self.generate_content)
        )

    async def generate_content(self, model, contents, config):
        self.received_calls.append(
            {"model": model, "contents": contents, "config": config}
        )
        outcome = self.scripted_outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def build_result_data(
    primary_style: LearningStyle = LearningStyle.HANDS_ON,
    secondary_style: LearningStyle = LearningStyle.VISUAL,
) -> dict:
    return {
        "primary_style": primary_style.value,
        "secondary_style": secondary_style.value,
        "preferences": {
            "english_comfort": "intermediate",
            "preferred_formats": ["video", "interactive_course"],
            "content_length": "medium",
            "theory_practice_order": "practice_first",
            "guidance_level": "light_hints",
            "checkpoint_style": "build_a_project",
            "project_scale": "progressive_projects",
            "stuck_behavior": "keep_experimenting",
        },
        "description": "Builds first and reads later, and uses video mainly to get unstuck instead of as a main source.",
        "arabic_description": ARABIC_DESCRIPTION,
    }


def build_gemini_response(result_data: dict) -> SimpleNamespace:
    return SimpleNamespace(
        parsed=None,
        text=json.dumps(result_data),
        candidates=[SimpleNamespace(finish_reason="STOP")],
    )


def build_unusable_gemini_response(finish_reason: str) -> SimpleNamespace:
    return SimpleNamespace(
        parsed=None,
        text=None,
        candidates=[SimpleNamespace(finish_reason=finish_reason)],
    )


def build_api_error(status_code: int) -> errors.APIError:
    return errors.APIError(
        status_code, {"error": {"message": "simulated failure", "status": "SIMULATED"}}
    )


def build_valid_answers() -> dict[str, str]:
    return {question_id: "a" for question_id in get_question_bank().question_ids}


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def install_fake_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL_NAME", TEST_MODEL_NAME)
    monkeypatch.setattr("llm.gateway.BASE_RETRY_DELAY_IN_SECONDS", 0)

    def install(*scripted_outcomes) -> FakeGeminiClient:
        fake_client = FakeGeminiClient(scripted_outcomes)
        monkeypatch.setattr("llm.gateway.get_gemini_client", lambda: fake_client)
        return fake_client

    return install


def test_valid_answers_return_the_assessment(client, install_fake_gemini):
    fake_gemini = install_fake_gemini(build_gemini_response(build_result_data()))

    response = client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    assert response.status_code == 200
    body = response.json()
    assert body["agent"]["primary_style"] == LearningStyle.HANDS_ON.value
    assert body["agent"]["preferences"]["checkpoint_style"] == "build_a_project"
    assert "arabic_description" not in body["agent"]
    assert body["user"] == {
        "primary_style": STYLE_ARABIC_NAMES[LearningStyle.HANDS_ON],
        "secondary_style": STYLE_ARABIC_NAMES[LearningStyle.VISUAL],
        "description": ARABIC_DESCRIPTION,
    }
    assert len(fake_gemini.received_calls) == 1


def test_gemini_receives_the_real_prompt_and_settings(client, install_fake_gemini):
    fake_gemini = install_fake_gemini(build_gemini_response(build_result_data()))
    question_ids = get_question_bank().question_ids

    client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    received_call = fake_gemini.received_calls[0]
    assert received_call["model"] == TEST_MODEL_NAME
    assert (
        received_call["config"].system_instruction == LEARNING_STYLE_SYSTEM_INSTRUCTION
    )
    assert received_call["config"].response_mime_type == "application/json"
    assert all(
        f"{question_id} - " in received_call["contents"] for question_id in question_ids
    )
    assert received_call["contents"].count("Chosen: a)") == len(question_ids)


def test_ids_served_by_questions_endpoint_are_accepted_by_assessment(
    client, install_fake_gemini
):
    install_fake_gemini(build_gemini_response(build_result_data()))

    served_questions = client.get(QUESTIONS_URL).json()["questions"]
    answers_from_served_ids = {
        question["id"]: question["options"][-1]["id"] for question in served_questions
    }
    response = client.post(ASSESSMENT_URL, json={"answers": answers_from_served_ids})

    assert response.status_code == 200


def test_missing_answer_returns_422_without_calling_gemini(client, install_fake_gemini):
    fake_gemini = install_fake_gemini()
    incomplete_answers = build_valid_answers()
    incomplete_answers.pop("q1")

    response = client.post(ASSESSMENT_URL, json={"answers": incomplete_answers})

    assert response.status_code == 422
    assert "q1" in response.json()["detail"]
    assert fake_gemini.received_calls == []


def test_invalid_option_returns_422_without_calling_gemini(client, install_fake_gemini):
    fake_gemini = install_fake_gemini()
    answers_with_bad_option = {**build_valid_answers(), "q1": "e"}

    response = client.post(ASSESSMENT_URL, json={"answers": answers_with_bad_option})

    assert response.status_code == 422
    assert "'e'" in response.json()["detail"]
    assert fake_gemini.received_calls == []


def test_temporary_gemini_failure_is_retried_and_succeeds(client, install_fake_gemini):
    fake_gemini = install_fake_gemini(
        build_api_error(503),
        build_gemini_response(build_result_data()),
    )

    response = client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    assert response.status_code == 200
    assert len(fake_gemini.received_calls) == 2


def test_permanent_gemini_failure_returns_502_without_retrying(
    client, install_fake_gemini
):
    fake_gemini = install_fake_gemini(build_api_error(400))

    response = client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    assert response.status_code == 502
    assert "400" not in response.json()["detail"]
    assert len(fake_gemini.received_calls) == 1


def test_gemini_failing_on_every_attempt_returns_502(client, install_fake_gemini):
    fake_gemini = install_fake_gemini(
        build_api_error(503), build_api_error(503), build_api_error(503)
    )

    response = client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    assert response.status_code == 502
    assert len(fake_gemini.received_calls) == 3


def test_identical_styles_trigger_a_second_assessment_attempt(
    client, install_fake_gemini
):
    identical_styles_data = build_result_data(
        LearningStyle.VISUAL, LearningStyle.VISUAL
    )
    fake_gemini = install_fake_gemini(
        build_gemini_response(identical_styles_data),
        build_gemini_response(build_result_data()),
    )

    response = client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    assert response.status_code == 200

    agent_response = response.json()["agent"]
    assert agent_response["primary_style"] != agent_response["secondary_style"]

    assert len(fake_gemini.received_calls) == 2


def test_identical_styles_on_every_attempt_return_502(client, install_fake_gemini):
    identical_styles_data = build_result_data(
        LearningStyle.VISUAL, LearningStyle.VISUAL
    )
    fake_gemini = install_fake_gemini(
        build_gemini_response(identical_styles_data),
        build_gemini_response(identical_styles_data),
    )

    response = client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    assert response.status_code == 502
    assert len(fake_gemini.received_calls) == 2


def test_output_missing_required_fields_returns_502(client, install_fake_gemini):
    incomplete_result_data = {"primary_style": LearningStyle.VISUAL.value}
    fake_gemini = install_fake_gemini(build_gemini_response(incomplete_result_data))

    response = client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    assert response.status_code == 502
    assert len(fake_gemini.received_calls) == 1


def test_empty_gemini_output_returns_502(client, install_fake_gemini):
    fake_gemini = install_fake_gemini(build_unusable_gemini_response("MAX_TOKENS"))

    response = client.post(ASSESSMENT_URL, json={"answers": build_valid_answers()})

    assert response.status_code == 502
    assert len(fake_gemini.received_calls) == 1
