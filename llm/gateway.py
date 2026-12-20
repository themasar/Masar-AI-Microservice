import asyncio
import os
from functools import lru_cache
from typing import TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

load_dotenv()

StructuredResponseModel = TypeVar("StructuredResponseModel", bound=BaseModel)

RETRYABLE_STATUS_CODES = frozenset({429, 500, 503})
MAXIMUM_ATTEMPTS = 3
BASE_RETRY_DELAY_IN_SECONDS = 1.0


class GatewayError(Exception):
    pass


def read_required_environment_variable(variable_name: str) -> str:
    variable_value = os.environ.get(variable_name)
    if not variable_value:
        raise GatewayError(f"Environment variable {variable_name} is not set")
    return variable_value


@lru_cache(maxsize=1)
def get_gemini_client() -> genai.Client:
    return genai.Client(api_key=read_required_environment_variable("GEMINI_API_KEY"))


def extract_parsed_response(
    response: types.GenerateContentResponse,
    response_model: type[StructuredResponseModel],
) -> StructuredResponseModel:
    if isinstance(response.parsed, response_model):
        return response.parsed

    if response.text:
        try:
            return response_model.model_validate_json(response.text)
        except ValidationError as validation_error:
            raise GatewayError(
                f"Gemini output did not match {response_model.__name__}: {validation_error}"
            ) from validation_error

    finish_reason = (
        response.candidates[0].finish_reason if response.candidates else "no candidates"
    )
    raise GatewayError(
        f"Gemini returned no usable output (finish reason: {finish_reason})"
    )


async def generate_structured_response(
    system_instruction: str,
    user_prompt: str,
    response_model: type[StructuredResponseModel],
    temperature: float = 0.2,
    thinking_level: types.ThinkingLevel = types.ThinkingLevel.LOW,
) -> StructuredResponseModel:
    generation_config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=response_model,
        temperature=temperature,
        thinking_config=types.ThinkingConfig(thinking_level=thinking_level),
    )
    model_name = read_required_environment_variable("GEMINI_MODEL_NAME")

    for attempt_number in range(1, MAXIMUM_ATTEMPTS + 1):
        try:
            response = await get_gemini_client().aio.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=generation_config,
            )
        except errors.APIError as api_error:
            is_last_attempt = attempt_number == MAXIMUM_ATTEMPTS
            if api_error.code not in RETRYABLE_STATUS_CODES or is_last_attempt:
                raise GatewayError(
                    f"Gemini request failed with status {api_error.code}: {api_error.message}"
                ) from api_error
            await asyncio.sleep(BASE_RETRY_DELAY_IN_SECONDS * 2 ** (attempt_number - 1))
            continue

        return extract_parsed_response(response, response_model)

    raise GatewayError("Gemini request failed after all retry attempts")
