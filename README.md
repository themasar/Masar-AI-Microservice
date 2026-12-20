# Learning Style Assessment API

A FastAPI service that turns a learner's answers to a 15-question multiple-choice questionnaire (written in Egyptian Arabic) into a structured `learning_style_result`. A Gemini model does the assessment, and the result is used downstream by the roadmap generator to choose learning materials for each stage of a computer science roadmap.

## How it works

```mermaid
sequenceDiagram
    participant Client
    participant Route as api/routes/assessment.py
    participant Service as services/learning_style_assessor.py
    participant Bank as core/question_bank.py
    participant Gateway as llm/gateway.py
    participant Gemini as Gemini API
    participant Validator as core/validator.py

    Client->>Route: POST /assessment/ {"answers": {"q1": "c", ...}}
    Route->>Bank: check_answers (422 on bad input)
    Route->>Service: assess_learning_style(answers)
    Service->>Bank: render_answers_for_llm
    Service->>Gateway: generate_structured_response(prompt, schema)
    Gateway->>Gemini: generate_content (retries on 429/500/503)
    Gemini-->>Gateway: JSON matching the response schema
    Gateway-->>Service: LearningStyleResult
    Service->>Validator: validate_output (business rules)
    Service-->>Route: LearningStyleResult (one retry if a rule fails)
    Route-->>Client: 200 result, or 502 on LLM failure
```

The layers only call downward, and `core/` imports nothing from the other layers:

| Layer | Responsibility |
|---|---|
| `api/` | HTTP: request and response models, status codes |
| `services/` | Assessment workflow: build the prompt, call the gateway, enforce business rules |
| `llm/` | Everything about the model: the client, retries, prompt text |
| `core/` | Pure domain code: styles, schema, question bank, validator. No network calls |

## Project layout

```text
.
├── api
│   ├── main.py
│   └── routes
│       ├── assessment.py
│       └── questions.py
├── core
│   ├── question_bank.py
│   ├── schema.py
│   ├── styles.py
│   └── validator.py
├── llm
│   ├── gateway.py
│   └── prompts
│       └── learning_style_assessment.py
├── services
│   └── learning_style_assessor.py
├── data
│   └── learning_preferences_questions_ar_eg.json
├── test
│   ├── test_end_to_end.py
│   └── test_setup.py
├── Dockerfile
└── requirements.txt
```

## Setup

Requires Python 3.10 or newer (developed on 3.14) and a Gemini API key from [Google AI Studio](https://aistudio.google.com/).

Create and activate a virtual environment, then install the dependencies.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in the two values.

```bash
cp .env.example .env
```

| Variable | Meaning |
|---|---|
| `GEMINI_API_KEY` | Your AI Studio API key |
| `GEMINI_MODEL_NAME` | The model **code** from AI Studio's model page, for example `gemini-3.8-flash`. Not the display name ("Gemini 3.8 Flash"), which contains spaces and makes the SDK fail before any request is sent |

Write the values unquoted (`KEY=value`). Docker's `--env-file` keeps quote characters as part of the value.

## Running

Start the development server. `--reload` restarts it when a `.py` file changes. A change to `.env` needs a full restart.

```bash
uvicorn api.main:app --reload --port 8000
```

Interactive API docs are served at `http://127.0.0.1:8000/docs`.

## API

### `GET /questions/`

Returns the questionnaire. Ids are derived from position: questions are `q1`, `q2`, ... and options are `a`, `b`, `c`, `d`.

```json
{
  "questions": [
    {
      "id": "q1",
      "text": "...",
      "options": [
        {"id": "a", "text": "..."},
        {"id": "b", "text": "..."},
        {"id": "c", "text": "..."},
        {"id": "d", "text": "..."}
      ]
    }
  ]
}
```

### `POST /assessment/`

Request body: one chosen option for every question.

```json
{
  "answers": {
    "q1": "d", "q2": "a", "q3": "c", "q4": "b", "q5": "a",
    "q6": "b", "q7": "d", "q8": "c", "q9": "d", "q10": "c",
    "q11": "d", "q12": "b", "q13": "d", "q14": "a", "q15": "d"
  }
}
```

Response `200`:

```json
{
  "primary_style": "Hands-On Learning",
  "secondary_style": "Practical Learning",
  "preferences": {
    "english_comfort": "intermediate",
    "preferred_formats": ["video", "interactive_course"],
    "content_length": "short_bites",
    "theory_practice_order": "practice_first",
    "guidance_level": "light_hints",
    "checkpoint_style": "build_a_project",
    "project_scale": "progressive_projects",
    "stuck_behavior": "keep_experimenting"
  },
  "description": "The learner excels through trial-and-error experimentation, preferring to tackle realistic problems first before reviewing underlying concepts. While they choose bite-sized video and interactive mediums, spoken English presents hurdles without subtitles or transcripts."
}
```

| Status | Meaning |
|---|---|
| `200` | Assessment completed |
| `422` | The answers do not match the question bank: a missing question, an unknown id, or an option outside `a` to `d`. The message names the problem. No model call is made |
| `502` | The language model failed or kept returning unusable output. The client gets a generic message and the real cause is written to the server log |

## The result contract

The contract is defined in `core/schema.py`. The vocabularies live in `core/styles.py`, so every component imports them from one place.

**Styles** (`primary_style`, `secondary_style`, which must differ): Visual Learning, Auditory Learning, Reading/Writing Learning, Hands-On Learning, Practical Learning, Conceptual Learning, Social Learning.

**Preferences:**

| Key | Allowed values |
|---|---|
| `english_comfort` | `basic`, `intermediate`, `advanced` |
| `preferred_formats` | 1 to 3 of `video`, `interactive_course`, `documentation`, `book`, `article`, `podcast`, most preferred first, no repeats |
| `content_length` | `short_bites`, `medium`, `long_deep_dives` |
| `theory_practice_order` | `theory_first`, `practice_first`, `interleaved`, `example_first` |
| `guidance_level` | `self_directed`, `light_hints`, `fully_guided` |
| `checkpoint_style` | `quizzes`, `coding_exercises`, `build_a_project`, `explain_to_others` |
| `project_scale` | `small_exercises`, `mini_projects`, `capstone`, `progressive_projects` |
| `stuck_behavior` | `read_documentation`, `ask_community`, `keep_experimenting`, `watch_tutorial` |

`description` is two to four sentences, at most 600 characters, written for the roadmap generator. It covers what the keys cannot express, such as how the traits combine.

## The LLM chain in detail

**Prompt** (`llm/prompts/learning_style_assessment.py`). Two plain string constants: a fixed system instruction (role and task-wide rules) and a user template with one `{formatted_answers}` placeholder. Edit the wording there without touching any logic.

**Schema carries the definitions.** The Pydantic models are sent to Gemini as `response_schema`. The model sees the allowed values (from `Literal` and `Enum` types) and each field's `description`, which defines what every value means. The `primary_style` and `secondary_style` descriptions include the definition of all seven styles, built from `STYLE_DESCRIPTIONS`. Because of this, the prompt does not repeat the schema, which Google's documentation says lowers quality. To change what a value means, edit the field description, not the prompt.

**Gateway** (`llm/gateway.py`). The only file that imports `google.genai`.
- The client is created lazily and cached, so importing the module needs no API key.
- Temperature is `0.2` and thinking level is `LOW`, which suits classification.
- Status codes `429`, `500` and `503` are retried up to 3 attempts with 1 s and 2 s waits. Other API errors fail immediately.
- Every failure becomes a `GatewayError`, so callers handle one exception type.

**Service** (`services/learning_style_assessor.py`). Renders the answers, calls the gateway, then runs `core/validator.validate_output`. If a business rule fails (for example both styles are equal), it asks the model once more, then raises `GatewayError`.

**Question bank** (`core/question_bank.py`). One JSON file is the single source of truth: 15 questions with 4 options each, no ids in the file. `render_answers_for_llm` writes every question, all four options, and a `Chosen:` line, so the model also sees what the learner did not pick.

## Testing

Run the whole suite.

```bash
pytest -v
```

`test/test_end_to_end.py` drives the real FastAPI app with `TestClient`. Only Google's client is replaced by a scripted fake, so routes, question bank, prompt building, gateway retries, schema parsing and the validator all run for real. It covers:

- a valid assessment and the exact prompt and settings sent to Gemini
- ids served by `/questions/` being accepted by `/assessment/`
- `422` responses that make no model call
- retry behavior for temporary and permanent API errors
- the business-rule retry and the `502` after repeated failure
- malformed and empty model output
- a guard that the response schema contains no `additionalProperties` keyword

These tests cannot judge classification quality or Arabic understanding. Check those with real calls.

## Docker

Build the image. The `.env` file is excluded through `.dockerignore`, so no secret enters the image.

```bash
docker build -t learning-style-assessment .
```

Run it with the variables injected at start-up.

```bash
docker run --rm -p 8000:8000 --env-file .env learning-style-assessment
```

The server inside the container must listen on `0.0.0.0` and the image must include the `data/` folder.

## Design notes and gotchas

- **No `extra="forbid"` on the result models.** Pydantic turns it into `additionalProperties: false`, which the Gemini API rejects with a `400` error. The test suite guards against reintroducing it.
- **Gemini ignores some constraints.** String `max_length` is not enforced by the model. The 600-character limit is written into the `description` field text, and Pydantic still validates it afterwards.
- **Free tier data use.** Google may use free-tier prompts to improve its products. Use fake answers while developing, and move to the paid tier or get user consent before real learners use the service.
- **Patch targets in tests.** Modules import `generate_structured_response` and `assess_learning_style` by name, so tests replace them in the module that uses them, not where they are defined.

## Extending

To add another LLM feature, such as roadmap generation: define a Pydantic result model in `core/`, add a prompt module in `llm/prompts/`, write a service that builds the prompt and calls `generate_structured_response` with the new model, and add a route. The gateway is generic and needs no change.
