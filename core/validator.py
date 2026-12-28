"""Validation of assessment output against the schema and business rules.

Every assessment output passes through validate_output(), which makes the
contract-validity metric directly comparable across prompt versions and
models.

Two kinds of failure are reported separately:
- schema errors: the structure is wrong (missing keys, wrong types, unknown
  style or preference values), meaning the output could not be parsed at all;
- rule errors: the structure is valid but the content is logically unusable.
"""

from dataclasses import dataclass, field

from pydantic import ValidationError
from pydantic_core import ErrorDetails

from core.learner_schema import LearningStyleResult
from core.learner_schema import LearningStyleAssessment


@dataclass
class ValidationReport:
    """Outcome of validating one raw output dictionary."""

    result: LearningStyleAssessment | None = None
    schema_errors: list[str] = field(default_factory=list)
    rule_errors: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """True when the output passed both the schema and all rules."""
        return not self.schema_errors and not self.rule_errors


def format_schema_error(error: ErrorDetails) -> str:
    """Render one Pydantic error as 'location: message'.

    An empty location means the whole value had the wrong type, so it is
    labelled "<root>" to keep the message readable.
    """
    location = ".".join(str(part) for part in error["loc"]) or "<root>"
    return f"{location}: {error['msg']}"


def validate_output(raw: dict) -> ValidationReport:
    """Validate a raw dictionary produced by the assessor.

    The function never raises for bad input. Every problem is collected in
    the returned report so the evaluation can count failures by type.
    """
    report = ValidationReport()

    try:
        parsed = LearningStyleAssessment.model_validate(raw)
    except ValidationError as validation_error:
        report.schema_errors = [
            format_schema_error(error) for error in validation_error.errors()
        ]
        return report

    report.result = parsed

    if parsed.primary_style == parsed.secondary_style:
        report.rule_errors.append("secondary_style must differ from primary_style")

    if not parsed.description.strip():
        report.rule_errors.append("description must not be blank")

    if not parsed.arabic_description.strip():
        report.rule_errors.append("arabic_description must not be blank")

    return report
