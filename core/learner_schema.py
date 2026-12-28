"""Pydantic models describing the learning_style_result contract.

Field descriptions double as the decision rules given to the assessor LLM
through the response schema, so each one defines every allowed value.
"""

from pydantic import BaseModel, Field, field_validator

from core.learner_vocabulary import (
    STYLE_ARABIC_NAMES,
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
)


STYLE_DEFINITIONS_TEXT = " ".join(
    f"{style.value}: {style_description}"
    for style, style_description in STYLE_DESCRIPTIONS.items()
)


class LearningPreferences(BaseModel):
    """Concrete signals the roadmap generator uses to choose learning material."""

    english_comfort: EnglishComfort = Field(
        description=(
            "Comfort with technical English. basic: needs Arabic or heavily simplified "
            "material. intermediate: manages English with subtitles, translation or "
            "effort. advanced: reads documentation and follows lectures in English "
            "without help."
        )
    )
    preferred_formats: list[ContentFormat] = Field(
        min_length=1,
        max_length=3,
        description=(
            "Resource formats ordered from most to least preferred, without repeats. "
            "Take the first from the main source choices and the next from the "
            "follow-up source choice."
        ),
    )
    content_length: ContentLength = Field(
        description=(
            "short_bites: units of 5-10 minutes. medium: 15-30 minutes. "
            "long_deep_dives: 40 minutes or more. If duration does not matter as long "
            "as content is split into clear parts, choose medium."
        )
    )
    theory_practice_order: TheoryPracticeOrder = Field(
        description=(
            "theory_first: theory and reasoning before any exercise. practice_first: "
            "start from a problem, explain afterwards. interleaved: alternate short "
            "explanations with small trials. example_first: study a solved example, "
            "then solve a similar one."
        )
    )
    guidance_level: GuidanceLevel = Field(
        description=(
            "self_directed: given the goal and sources, plans and works alone. "
            "light_hints: works alone but wants hints when stuck, or a starting example "
            "and then tries alone. fully_guided: wants to be walked through each stage."
        )
    )
    checkpoint_style: CheckpointStyle = Field(
        description=(
            "How the user confirms a skill is learned. quizzes: short tests of "
            "knowledge. coding_exercises: solving practical problems unaided. "
            "build_a_project: a working project applying the skill. explain_to_others: "
            "explaining the idea and answering questions."
        )
    )
    project_scale: ProjectScale = Field(
        description=(
            "small_exercises: isolated single-skill drills. mini_projects: small "
            "projects combining a few skills. capstone: one large project built across "
            "the stage. progressive_projects: a chain of projects growing from simple "
            "to complex."
        )
    )
    stuck_behavior: StuckBehavior = Field(
        description=(
            "First reaction when blocked. read_documentation: consults official "
            "references. ask_community: asks people or forums. keep_experimenting: "
            "tries variations until it works. watch_tutorial: looks for a video or "
            "guided walkthrough."
        )
    )

    @field_validator("preferred_formats")
    @classmethod
    def formats_must_be_unique(cls, formats):
        if len(set(formats)) != len(formats):
            raise ValueError("preferred_formats must not repeat a format")
        return formats


class LearningStyleResult(BaseModel):
    """Complete learning style assessment result sent to the roadmap service."""

    primary_style: LearningStyle = Field(
        description=f"The learning style that best describes the user. {STYLE_DEFINITIONS_TEXT}"
    )
    secondary_style: LearningStyle = Field(
        description=(
            "The second strongest style; must differ from primary_style. "
            f"{STYLE_DEFINITIONS_TEXT}"
        )
    )
    preferences: LearningPreferences = Field(
        description="Concrete material-selection signals inferred from the answers."
    )
    description: str = Field(
        min_length=40,
        max_length=600,
        description=(
            "Two to four sentences, at most 600 characters in total, written for the "
            "roadmap generator, grounded only in the answers, covering how the traits "
            "combine and anything the keys cannot express."
        ),
    )


class LearningStyleAssessment(LearningStyleResult):
    arabic_description: str = Field(
        min_length=150,
        max_length=800,
        description=(
            "three to five sentences in Egyptian Arabic dialect, never Modern "
            "Standard Arabic, addressed directly to the learner, explaining how "
            "they learn best. Grounded only in the answers."
        ),
    )


class UserResponse(BaseModel):
    primary_style: str
    secondary_style: str
    description: str


def build_user_response(assessment: LearningStyleAssessment) -> UserResponse:
    return UserResponse(
        primary_style=STYLE_ARABIC_NAMES[assessment.primary_style],
        secondary_style=STYLE_ARABIC_NAMES[assessment.secondary_style],
        description=assessment.arabic_description,
    )
