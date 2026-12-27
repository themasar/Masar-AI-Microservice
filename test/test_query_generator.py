"""Tests for the query generator, using a fake model instead of Gemini.

Example input:
    pytest test/test_query_generator.py

Example output:
    4 passed
"""

import asyncio

import pytest
from core.learner_schema import LearningStyleResult
from core.roadmap_schema import (
    QueryPlan,
    SkillQueries,
    Stage,
    Skill,
    SearchQuery,
    SkillQueries,
)
from services.query_generator import IncompleteQueryPlanError, generate_queries

STAGE = Stage(
    name="HTTP basics",
    skills=[
        Skill(skill_id="1", name="methods"),
        Skill(skill_id="2", name="status codes"),
    ],
)


def build_fake_model(*skill_ids: str):
    """Create a fake model that returns one query for each given skill ID.

    Parameters:
        skill_ids: The IDs the fake plan contains.

    Output:
        A function with the same signature as a structured generator.

    Example input:
        build_fake_model("1")

    Example output:
        A function returning a QueryPlan with one item whose skill_id is "1".
    """
    items = [
        SkillQueries(
            skill_id=skill_id,
            skill_name="name from model",
            queries=[SearchQuery(text="query", language="en", intent="general")],
        )
        for skill_id in skill_ids
    ]

    async def fake_model(system_prompt, user_prompt, response_model):
        """Return the prepared plan.

        Parameters: the two prompts and the response model, all ignored.
        Output: QueryPlan. Example input: ("", "", QueryPlan).
        Example output: QueryPlan(items=[...]).
        """
        return QueryPlan(items=items)

    return fake_model


def test_complete_plan_is_returned():
    """A plan covering both skills is returned unchanged.

    Parameters: none. Output: None.
    Example input: fake IDs "2", "1". Example output: the test passes.
    """
    query_plan = asyncio.run(
        generate_queries(
            STAGE, LearningStyleResult.model_construct(), build_fake_model("2", "1")
        )
    )
    assert len(query_plan.items) == 2


@pytest.mark.parametrize("skill_ids", [("1",), ("1", "1"), ("1", "9")])
def test_wrong_skill_ids_are_rejected(skill_ids):
    """Missing, repeated and invented IDs raise an error.

    Parameters: skill_ids, the IDs in the fake plan. Output: None.
    Example input: ("1", "9"). Example output: IncompleteQueryPlanError is raised.
    """
    with pytest.raises(IncompleteQueryPlanError):
        asyncio.run(
            generate_queries(
                STAGE,
                LearningStyleResult.model_construct(),
                build_fake_model(*skill_ids),
            )
        )
