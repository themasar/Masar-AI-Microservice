"""Question bank shared by the assessor prompt and the validation tooling.

One JSON file is the single source of truth. Questions and options carry no
ids in the file. Ids are derived from position (q1, q2, ... and a, b, c, d),
so the file stays minimal while callers still submit answers as
{"q1": "a", "q2": "c", ...}.
"""

from pathlib import Path
from string import ascii_lowercase

from pydantic import BaseModel, ConfigDict, Field, model_validator

OPTIONS_PER_QUESTION = 4
OPTION_IDS: tuple[str, ...] = tuple(ascii_lowercase[:OPTIONS_PER_QUESTION])

Answers = dict[str, str]


def question_id_at(position: int) -> str:
    """Return the id of the question at a zero-based position in the bank."""
    return f"q{position + 1}"


class Question(BaseModel):
    """A scenario question with exactly four answer options."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)
    answers: list[str] = Field(
        min_length=OPTIONS_PER_QUESTION, max_length=OPTIONS_PER_QUESTION
    )

    @model_validator(mode="after")
    def answers_must_be_filled_and_distinct(self):
        if any(not answer.strip() for answer in self.answers):
            raise ValueError(f"blank answer option in question: {self.question!r}")

        if len(set(self.answers)) != len(self.answers):
            raise ValueError(f"duplicate answer options in question: {self.question!r}")

        return self


class QuestionBank(BaseModel):
    """The complete assessment question bank."""

    model_config = ConfigDict(extra="forbid")

    questions: list[Question] = Field(min_length=8, max_length=20)

    @model_validator(mode="after")
    def question_texts_must_be_unique(self):
        question_texts = [question.question for question in self.questions]

        if len(set(question_texts)) != len(question_texts):
            raise ValueError("the bank contains a repeated question")

        return self

    @property
    def question_ids(self) -> list[str]:
        """Derived ids of all questions, in file order."""
        return [question_id_at(position) for position in range(len(self.questions))]


def load_question_bank(path: Path) -> QuestionBank:
    """Load and validate the question bank from a UTF-8 JSON file."""
    return QuestionBank.model_validate_json(path.read_text(encoding="utf-8"))


def check_answers(bank: QuestionBank, answers: Answers) -> None:
    """Raise ValueError unless every question has exactly one valid answer."""
    expected_ids = set(bank.question_ids)

    if set(answers) != expected_ids:
        raise ValueError(
            f"answers must cover exactly {bank.question_ids}, got {sorted(answers)}"
        )

    for question_id in bank.question_ids:
        if answers[question_id] not in OPTION_IDS:
            raise ValueError(
                f"{question_id}: {answers[question_id]!r} is not one of {list(OPTION_IDS)}"
            )


def render_answers_for_llm(bank: QuestionBank, answers: Answers) -> str:
    """Describe every question, all four options and the chosen one as plain text."""
    check_answers(bank, answers)

    blocks = []

    for question_id, question in zip(bank.question_ids, bank.questions):
        option_texts = dict(zip(OPTION_IDS, question.answers))
        chosen_id = answers[question_id]

        lines = [f"{question_id} - {question.question}"]
        lines += [f"  {option_id}) {text}" for option_id, text in option_texts.items()]
        lines.append(f"Chosen: {chosen_id}) {option_texts[chosen_id]}")

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks)
