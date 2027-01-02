import asyncio

import pytest

from core.learner_schema import LearningStyleResult
from core.material_schema import Material, PlaylistVideo
from core.selection_schema import (
    MaterialChoice,
    SelectionChoices,
    SkillChoice,
    SkillToSelect,
    VideoChoice,
)
from services import material_selector

LEARNER = LearningStyleResult.model_validate(
    {
        "primary_style": "Reading/Writing Learning",
        "secondary_style": "Conceptual Learning",
        "preferences": {
            "english_comfort": "intermediate",
            "preferred_formats": ["book"],
            "content_length": "short_bites",
            "theory_practice_order": "theory_first",
            "guidance_level": "light_hints",
            "checkpoint_style": "build_a_project",
            "project_scale": "capstone",
            "stuck_behavior": "ask_community",
        },
        "description": "The learner prefers reading and conceptual depth before practice.",
    }
)

PLAYLIST = Material(
    kind="playlist",
    youtube_id="playlist1",
    title="Authentication course",
    channel="Channel",
    duration_seconds=300,
    video_count=1,
    videos=[PlaylistVideo(youtube_id="video1", title="Sessions", duration_seconds=300)],
)


class FakeGemini:
    def __init__(self, *choices: SkillChoice) -> None:
        self.response = SelectionChoices(skills=list(choices))
        self.prompts: list[str] = []

    async def __call__(self, system_prompt, user_prompt, response_model):
        self.prompts.append(user_prompt)
        return self.response


def make_skill(skill_id: str = "101") -> SkillToSelect:
    return SkillToSelect(
        skill_id=skill_id,
        skill_name="Authentication",
        candidates=[PLAYLIST],
        subtopics=["sessions", "OAuth"],
    )


def make_empty_choice(skill_id: str) -> SkillChoice:
    return SkillChoice(
        skill_id=skill_id,
        materials=[],
        relation=None,
        missing_topics=["sessions", "OAuth"],
    )


def make_playlist_choice(
    video_ids: list[str], covered_topics: list[str], missing_topics: list[str]
) -> SkillChoice:
    videos = [
        VideoChoice(youtube_id=video_id, covered_topics=[topic])
        for video_id, topic in zip(video_ids, covered_topics)
    ]
    material = MaterialChoice(
        youtube_id="playlist1",
        description="Covers authentication.",
        covered_topics=covered_topics,
        videos_to_watch=videos,
        note="fits the learner",
        arabic_message="هتتعلم أساسيات الـ authentication.",
    )
    return SkillChoice(
        skill_id="101",
        materials=[material],
        relation=None,
        missing_topics=missing_topics,
    )


def select(skills: list[SkillToSelect], gemini: FakeGemini):
    return asyncio.run(material_selector.select_materials(LEARNER, skills, gemini))


def test_valid_pick_gets_titles_and_urls_in_one_call():
    gemini = FakeGemini(make_playlist_choice(["video1"], ["sessions"], ["OAuth"]))

    material = select([make_skill()], gemini).items[0].materials[0]

    assert material.title == "Authentication course"
    assert material.videos_to_watch[0].url.endswith("watch?v=video1")
    assert len(gemini.prompts) == 1


def test_invented_video_is_retried_then_dropped():
    gemini = FakeGemini(
        make_playlist_choice(["video1", "invented"], ["sessions", "OAuth"], [])
    )

    skill = select([make_skill()], gemini).items[0]

    assert [video.youtube_id for video in skill.materials[0].videos_to_watch] == [
        "video1"
    ]
    assert skill.missing_topics == ["OAuth"]
    assert len(gemini.prompts) == 2


def test_unanswered_skill_fails_the_request():
    with pytest.raises(material_selector.SelectionError):
        select([make_skill()], FakeGemini())


def test_skills_are_grouped_by_the_constant(monkeypatch):
    monkeypatch.setattr(material_selector, "SKILLS_PER_CALL", 2)
    skill_ids = ["1", "2", "3"]
    gemini = FakeGemini(*map(make_empty_choice, skill_ids))

    plan = select([make_skill(skill_id) for skill_id in skill_ids], gemini)

    assert [item.skill_id for item in plan.items] == skill_ids
    assert len(gemini.prompts) == 2


def test_task_preferences_are_hidden_from_gemini():
    gemini = FakeGemini(make_empty_choice("101"))

    select([make_skill()], gemini)

    assert "content_length" in gemini.prompts[0]
    assert "project_scale" not in gemini.prompts[0]


def test_repeated_video_is_dropped_and_length_is_reported():
    single_video = Material(
        kind="video",
        youtube_id="video1",
        title="Sessions",
        channel="Channel",
        duration_seconds=1200,
        video_count=1,
    )
    choice = make_playlist_choice(["video1"], ["sessions"], ["OAuth"])
    playlist_pick = choice.materials[0]
    video_pick = playlist_pick.model_copy(
        update={"youtube_id": "video1", "videos_to_watch": []}
    )
    gemini = FakeGemini(
        choice.model_copy(
            update={"materials": [video_pick, playlist_pick], "relation": "optional"}
        )
    )
    skill = make_skill().model_copy(update={"candidates": [single_video, PLAYLIST]})

    skill_materials = select([skill], gemini).items[0]

    assert len(skill_materials.materials) == 1
    assert skill_materials.relation is None
    assert "Length: 20 minutes" in skill_materials.materials[0].note
