import json
from pathlib import Path

from core.roadmap_schema import Skill, Stage

SAMPLE_STAGES_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "sample_stage.json"
)


class StageNotFoundError(Exception):
    pass


def get_stage(stage_id: str) -> Stage:
    return _convert_to_stage(_find_raw_stage(stage_id))


def get_subtopics_by_skill_id(stage_id: str) -> dict[str, list[str]]:
    return {
        str(raw_skill["id"]): raw_skill.get("subtopics", [])
        for raw_skill in _find_raw_stage(stage_id)["skills"]
    }


def _find_raw_stage(stage_id: str) -> dict:
    raw_stages = json.loads(SAMPLE_STAGES_PATH.read_text(encoding="utf-8"))
    if stage_id not in raw_stages:
        raise StageNotFoundError(f"No stage exists with id '{stage_id}'")
    return raw_stages[stage_id]


def _convert_to_stage(raw_stage: dict) -> Stage:
    skills = [
        Skill(skill_id=str(raw_skill["id"]), name=raw_skill["name"])
        for raw_skill in raw_stage["skills"]
    ]
    return Stage(name=raw_stage["name"], skills=skills)
