import asyncio
import logging
from collections.abc import Awaitable, Callable
from itertools import batched

from core.learner_schema import LearningStyleResult
from core.roadmap_schema import QueryPlan
from core.material_schema import URL_PREFIXES, Material, MaterialPlan, PlaylistVideo
from core.selection_schema import (
    FIELDS_HIDDEN_FROM_SELECTION,
    MaterialChoice,
    PersonalMaterialPlan,
    PersonalSkillMaterials,
    SelectedMaterial,
    SelectedVideo,
    SelectionChoices,
    SelectionPrompt,
    SkillChoice,
    SkillToSelect,
    VideoChoice,
)
from llm.gateway import GatewayError, generate_structured_response
from llm.prompts.material_selection import (
    MATERIAL_SELECTION_SYSTEM_PROMPT,
    MATERIAL_SELECTION_USER_PROMPT_TEMPLATE,
)

SKILLS_PER_CALL = 1
MAXIMUM_SELECTION_ATTEMPTS = 2
PREFERRED_LENGTHS = {
    "short_bites": (0, 10, "up to 10 minutes"),
    "medium": (15, 30, "15 to 30 minutes"),
    "long_deep_dives": (40, None, "40 minutes or more"),
}

GenerateChoices = Callable[..., Awaitable[SelectionChoices]]

logger = logging.getLogger(__name__)


class SelectionError(GatewayError):
    pass


class MissingSubtopicsError(Exception):
    pass


def require_subtopics(
    skill_ids: list[str], subtopics_by_skill_id: dict[str, list[str]]
) -> None:
    missing_ids = [
        skill_id for skill_id in skill_ids if not subtopics_by_skill_id.get(skill_id)
    ]
    if missing_ids:
        raise MissingSubtopicsError(f"No subtopics for skills: {missing_ids}")


def attach_subtopics(
    material_plan: MaterialPlan, subtopics_by_skill_id: dict[str, list[str]]
) -> list[SkillToSelect]:
    return [
        SkillToSelect(
            **dict(materials), subtopics=subtopics_by_skill_id[materials.skill_id]
        )
        for materials in material_plan.items
    ]


async def select_materials(
    learner: LearningStyleResult,
    skills: list[SkillToSelect],
    generate: GenerateChoices = generate_structured_response,
) -> PersonalMaterialPlan:
    group_results = await asyncio.gather(
        *(
            _select_group(learner, list(group), generate)
            for group in batched(skills, SKILLS_PER_CALL)
        )
    )
    return PersonalMaterialPlan(
        items=[item for group_items in group_results for item in group_items]
    )


async def _select_group(
    learner: LearningStyleResult,
    skills: list[SkillToSelect],
    generate: GenerateChoices,
) -> list[PersonalSkillMaterials]:
    user_prompt = _to_user_prompt(learner, skills)
    choices, is_valid = await _request_choices(skills, user_prompt, generate)

    if not is_valid:
        logger.warning("Invalid selection, retrying once")
        choices, _ = await _request_choices(skills, user_prompt, generate)

    _require_every_skill(skills, choices)
    return [
        _to_personal_skill(
            skill,
            _remove_repeated_videos(choices[skill.skill_id]),
            learner.preferences.content_length,
        )
        for skill in skills
    ]


async def _request_choices(
    skills: list[SkillToSelect],
    user_prompt: str,
    generate: GenerateChoices,
) -> tuple[dict[str, SkillChoice], bool]:
    response = await generate(
        MATERIAL_SELECTION_SYSTEM_PROMPT, user_prompt, SelectionChoices
    )
    original_choices = {choice.skill_id: choice for choice in response.skills}
    cleaned_choices = {
        skill.skill_id: _clean_choice(original_choices[skill.skill_id], skill)
        for skill in skills
        if skill.skill_id in original_choices
    }
    is_valid = _is_fully_valid(skills, original_choices, cleaned_choices)
    return cleaned_choices, is_valid


def _to_user_prompt(learner: LearningStyleResult, skills: list[SkillToSelect]) -> str:
    prompt = SelectionPrompt(learner=learner, skills=skills)
    return MATERIAL_SELECTION_USER_PROMPT_TEMPLATE.format(
        learner_json=prompt.learner.model_dump_json(
            exclude=FIELDS_HIDDEN_FROM_SELECTION["learner"]
        ),
        skills_json=prompt.model_dump_json(include={"skills"}),
    )


def _clean_choice(choice: SkillChoice, skill: SkillToSelect) -> SkillChoice:
    candidates = {candidate.youtube_id: candidate for candidate in skill.candidates}
    unique_materials = {material.youtube_id: material for material in choice.materials}
    cleaned_materials = [
        _clean_material(material, candidates[youtube_id], skill.subtopics)
        for youtube_id, material in unique_materials.items()
        if youtube_id in candidates
    ]
    materials = [material for material in cleaned_materials if material is not None]
    lost_topics = _covered_topics(choice.materials) - _covered_topics(materials)
    missing_topics = [*choice.missing_topics, *sorted(lost_topics)]

    _warn_about_contradictions(skill.skill_id, materials, missing_topics)

    return SkillChoice(
        skill_id=choice.skill_id,
        materials=materials,
        relation=choice.relation if len(materials) == 2 else None,
        missing_topics=_keep_known(missing_topics, skill.subtopics),
    )


def _clean_material(
    material: MaterialChoice, candidate: Material, subtopics: list[str]
) -> MaterialChoice | None:
    covered_topics = _keep_known(material.covered_topics, subtopics)

    if candidate.kind == "video":
        return material.model_copy(
            update={"covered_topics": covered_topics, "videos_to_watch": []}
        )

    videos = _clean_videos(material.videos_to_watch, candidate, subtopics)
    if not videos:
        return None

    video_topics = [topic for video in videos for topic in video.covered_topics]
    return material.model_copy(
        update={
            "covered_topics": _keep_known(covered_topics, video_topics),
            "videos_to_watch": videos,
        }
    )


def _clean_videos(
    videos: list[VideoChoice], candidate: Material, subtopics: list[str]
) -> list[VideoChoice]:
    known_ids = {video.youtube_id for video in candidate.videos}
    return [
        video.model_copy(
            update={"covered_topics": _keep_known(video.covered_topics, subtopics)}
        )
        for video in videos
        if video.youtube_id in known_ids
    ]


def _keep_known(topics: list[str], known_topics: list[str]) -> list[str]:
    return list(dict.fromkeys(topic for topic in topics if topic in known_topics))


def _remove_repeated_videos(choice: SkillChoice) -> SkillChoice:
    if len(choice.materials) != 2:
        return choice

    first, second = choice.materials
    first_ids = {video.youtube_id for video in first.videos_to_watch} or {
        first.youtube_id
    }
    new_videos = [
        video for video in second.videos_to_watch if video.youtube_id not in first_ids
    ]
    is_repeated = (
        not new_videos if second.videos_to_watch else second.youtube_id in first_ids
    )

    if is_repeated:
        materials, relation = [first], None
    elif len(new_videos) < len(second.videos_to_watch):
        materials, relation = [first, _keep_videos(second, new_videos)], choice.relation
    else:
        return choice

    lost_topics = _covered_topics(choice.materials) - _covered_topics(materials)
    return choice.model_copy(
        update={
            "materials": materials,
            "relation": relation,
            "missing_topics": [*choice.missing_topics, *sorted(lost_topics)],
        }
    )


def _keep_videos(material: MaterialChoice, videos: list[VideoChoice]) -> MaterialChoice:
    video_topics = [topic for video in videos for topic in video.covered_topics]
    return material.model_copy(
        update={
            "videos_to_watch": videos,
            "covered_topics": _keep_known(material.covered_topics, video_topics),
        }
    )


def _covered_topics(materials: list[MaterialChoice]) -> set[str]:
    return {topic for material in materials for topic in material.covered_topics}


def _warn_about_contradictions(
    skill_id: str, materials: list[MaterialChoice], missing_topics: list[str]
) -> None:
    contradictions = _covered_topics(materials) & set(missing_topics)
    if contradictions:
        logger.warning(
            "Skill %s has topics both covered and missing: %s",
            skill_id,
            sorted(contradictions),
        )


def _is_fully_valid(
    skills: list[SkillToSelect],
    original_choices: dict[str, SkillChoice],
    cleaned_choices: dict[str, SkillChoice],
) -> bool:
    return all(
        skill.skill_id in cleaned_choices
        and cleaned_choices[skill.skill_id] == original_choices[skill.skill_id]
        and not _is_missing_relation(cleaned_choices[skill.skill_id])
        for skill in skills
    )


def _is_missing_relation(choice: SkillChoice) -> bool:
    return len(choice.materials) == 2 and choice.relation is None


def _require_every_skill(
    skills: list[SkillToSelect], choices: dict[str, SkillChoice]
) -> None:
    unanswered_ids = [
        skill.skill_id for skill in skills if skill.skill_id not in choices
    ]
    if unanswered_ids:
        raise SelectionError(f"No selection returned for skills: {unanswered_ids}")


def _to_personal_skill(
    skill: SkillToSelect, choice: SkillChoice, content_length: str
) -> PersonalSkillMaterials:
    candidates = {candidate.youtube_id: candidate for candidate in skill.candidates}
    return PersonalSkillMaterials(
        skill_id=skill.skill_id,
        skill_name=skill.skill_name,
        materials=[
            _to_selected_material(
                material, candidates[material.youtube_id], content_length
            )
            for material in choice.materials
        ],
        relation=choice.relation,
        missing_topics=choice.missing_topics,
    )


def _to_selected_material(
    material: MaterialChoice, candidate: Material, content_length: str
) -> SelectedMaterial:
    playlist_videos = {video.youtube_id: video for video in candidate.videos}
    videos_to_watch = [
        _to_selected_video(video, playlist_videos[video.youtube_id])
        for video in material.videos_to_watch
    ]
    durations = [video.duration_seconds for video in videos_to_watch] or [
        candidate.duration_seconds
    ]
    length_remark = _describe_length(durations, content_length)
    return SelectedMaterial(
        **material.model_dump(exclude={"videos_to_watch", "note"}),
        note=" ".join(filter(None, [material.note, length_remark])),
        kind=candidate.kind,
        title=candidate.title,
        url=candidate.url,
        videos_to_watch=videos_to_watch,
    )


def _describe_length(durations: list[int], content_length: str) -> str:
    minimum, maximum, preferred = PREFERRED_LENGTHS[content_length]
    is_within_range = all(
        duration >= minimum * 60 and (maximum is None or duration <= maximum * 60)
        for duration in durations
    )
    if is_within_range:
        return ""

    shortest, longest = round(min(durations) / 60), round(max(durations) / 60)
    span = str(shortest) if shortest == longest else f"{shortest} to {longest}"
    return f"Length: {span} minutes, outside the preferred {preferred}."


def _to_selected_video(choice: VideoChoice, video: PlaylistVideo) -> SelectedVideo:
    return SelectedVideo(
        **choice.model_dump(),
        title=video.title,
        url=URL_PREFIXES["video"] + video.youtube_id,
        duration_seconds=video.duration_seconds,
    )
