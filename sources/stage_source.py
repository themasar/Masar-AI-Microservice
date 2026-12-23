import json
from pathlib import Path

from core.roadmap_schema import Skill, Stage

SAMPLE_STAGES_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "sample_stage.json"
)


class StageNotFoundError(Exception):
    pass


def get_stage(stage_id: str) -> Stage:
    raw_stages = _read_raw_stages()
    if stage_id not in raw_stages:
        raise StageNotFoundError(f"No stage exists with id '{stage_id}'")
    return _convert_to_stage(raw_stages[stage_id])


def _read_raw_stages() -> dict:
    return json.loads(SAMPLE_STAGES_PATH.read_text(encoding="utf-8"))


def _convert_to_stage(raw_stage: dict) -> Stage:
    skills = [
        Skill(skill_id=str(raw_skill["id"]), name=raw_skill["name"])
        for raw_skill in raw_stage["skills"]
    ]
    return Stage(name=raw_stage["name"], skills=skills)
