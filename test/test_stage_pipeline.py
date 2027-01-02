import asyncio

import pytest

from core.roadmap_schema import QueryPlan, SearchQuery, SkillQueries
from core.selection_schema import SelectionChoices, SkillChoice
from services import stage_pipeline
from services.material_selector import MissingSubtopicsError
from test.test_material_selector import LEARNER


class EmptyCache:
    async def find(self, key):
        return None

    async def save(self, key, results):
        pass


class EmptySource:
    async def search(self, text, language):
        return []

    async def search_playlists(self, text, language):
        return []

    async def fetch_videos(self, video_ids):
        return []

    async def fetch_playlists(self, playlist_ids):
        return []

    async def fetch_subscriber_counts(self, channel_ids):
        return {}


def make_query_plan(skill_ids: list[str]) -> QueryPlan:
    query = SearchQuery(text="request methods", language="en", intent="general")
    return QueryPlan(
        items=[
            SkillQueries(skill_id=skill_id, skill_name="name", queries=[query])
            for skill_id in skill_ids
        ]
    )


class FakeGemini:
    def __init__(self) -> None:
        self.call_count = 0

    async def __call__(self, system_prompt, user_prompt, response_model):
        self.call_count += 1
        if response_model is QueryPlan:
            return make_query_plan(["1", "2"])
        return SelectionChoices(
            skills=[
                SkillChoice(
                    skill_id=skill_id,
                    materials=[],
                    relation=None,
                    missing_topics=["GET"],
                )
                for skill_id in ["1", "2"]
            ]
        )


def build(gemini: FakeGemini):
    return asyncio.run(
        stage_pipeline.build_stage_materials(
            "http-basics", LEARNER, EmptyCache(), EmptySource(), gemini
        )
    )


def test_returns_one_item_per_skill_in_stage_order(monkeypatch):
    monkeypatch.setattr(
        stage_pipeline,
        "get_subtopics_by_skill_id",
        lambda stage_id: {"1": ["GET"], "2": ["GET"]},
    )

    plan = build(FakeGemini())

    assert [item.skill_id for item in plan.items] == ["1", "2"]


def test_missing_subtopics_stops_before_calling_gemini(monkeypatch):
    monkeypatch.setattr(
        stage_pipeline, "get_subtopics_by_skill_id", lambda stage_id: {}
    )
    gemini = FakeGemini()

    with pytest.raises(MissingSubtopicsError):
        build(gemini)

    assert gemini.call_count == 0
