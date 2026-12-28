"""Shared vocabulary for the learning style assessment.

Every component (scorer, LLM prompts, schema, validator, metrics) imports
the style names, preference vocabularies and descriptions from this module
so that the vocabulary is defined in exactly one place.

The styles combine two families of established models: modality models
(VARK) describing the preferred input format, and approach models
(Honey & Mumford, Kolb, Dunn & Dunn) describing how a person prefers to
engage with new material.

Styles describe the learner. The preference vocabularies are the closed
sets of values the assessor may use to describe which material the roadmap
generator should select.
"""

from enum import Enum
from typing import Literal


class LearningStyle(str, Enum):
    """Allowed values for primary_style and secondary_style.

    Subclassing str makes members serialise as plain strings in JSON,
    which matches the response contract expected by the backend. The first
    three members are modality styles (VARK) and the remaining four are
    approach styles (Kolb, Honey & Mumford, Dunn & Dunn).
    """

    VISUAL = "Visual Learning"
    AUDITORY = "Auditory Learning"
    READING = "Reading/Writing Learning"

    HANDS_ON = "Hands-On Learning"
    PRACTICAL = "Practical Learning"
    CONCEPTUAL = "Conceptual Learning"
    SOCIAL = "Social Learning"


STYLE_ARABIC_NAMES: dict[LearningStyle, str] = {
    LearningStyle.VISUAL: "التعلم بالصور والفيديو",
    LearningStyle.AUDITORY: "التعلم بالسمع والشرح",
    LearningStyle.READING: "التعلم بالقراية والكتابة",
    LearningStyle.HANDS_ON: "التعلم بالتجربة",
    LearningStyle.PRACTICAL: "التعلم بالتطبيق على الواقع",
    LearningStyle.CONCEPTUAL: "التعلم بالفهم قبل التطبيق",
    LearningStyle.SOCIAL: "التعلم بالمناقشة مع الناس",
}
EnglishComfort = Literal["basic", "intermediate", "advanced"]

ContentFormat = Literal[
    "video",
    "interactive_course",
    "documentation",
    "book",
    "article",
    "podcast",
]

ContentLength = Literal["short_bites", "medium", "long_deep_dives"]

TheoryPracticeOrder = Literal[
    "theory_first",
    "practice_first",
    "interleaved",
    "example_first",
]

GuidanceLevel = Literal["self_directed", "light_hints", "fully_guided"]

CheckpointStyle = Literal[
    "quizzes",
    "coding_exercises",
    "build_a_project",
    "explain_to_others",
]

ProjectScale = Literal[
    "small_exercises",
    "mini_projects",
    "capstone",
    "progressive_projects",
]

StuckBehavior = Literal[
    "read_documentation",
    "ask_community",
    "keep_experimenting",
    "watch_tutorial",
]

STYLE_DESCRIPTIONS: dict[LearningStyle, str] = {
    LearningStyle.VISUAL: (
        "Learns best from diagrams, charts, demonstrations and video."
    ),
    LearningStyle.AUDITORY: (
        "Learns best by listening to lectures, podcasts and spoken explanations."
    ),
    LearningStyle.READING: (
        "Learns best from written text, documentation and taking notes."
    ),
    LearningStyle.HANDS_ON: (
        "Learns best by trying things out and experimenting through trial and error."
    ),
    LearningStyle.PRACTICAL: (
        "Learns best when the material has a clear real-world use or a concrete goal."
    ),
    LearningStyle.CONCEPTUAL: (
        "Learns best when the theory and reasoning are explained before applying them."
    ),
    LearningStyle.SOCIAL: (
        "Learns best through discussion, explaining to others and teamwork."
    ),
}


def _check_consistency() -> None:
    """Fail fast when the style enum and the descriptions disagree.

    Every style must have a description, and no description may refer to a
    style that no longer exists.
    """
    all_styles = set(LearningStyle)
    described_styles = set(STYLE_DESCRIPTIONS)

    missing_styles = all_styles - described_styles
    extra_styles = described_styles - all_styles

    if missing_styles or extra_styles:
        raise ValueError(
            "STYLE_DESCRIPTIONS is out of sync with LearningStyle: "
            f"missing={sorted(style.name for style in missing_styles)}, "
            f"extra={sorted(style.name for style in extra_styles)}"
        )


_check_consistency()
