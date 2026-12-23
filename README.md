# AI Microservice

The AI service of the Masar career-development platform, built with FastAPI and Gemini. It assesses how a learner prefers to study and is growing into the service that builds personalized computer science roadmaps.

## Status

### Done

- **Questionnaire:** 15 multiple-choice questions in Egyptian Arabic, served by `GET /questions/`.
- **Learning style assessment:** `POST /assessment/` turns the answers into a structured learner profile.
- **Search query generation:** `POST /queries/` writes YouTube search queries for every skill of a stage, in Arabic or English depending on the learner's English comfort.
- **LLM gateway:** structured output, retries and a single error type.
- **Sample stage data** for developing without a database.

### Not done yet

- [ ] YouTube Data API search (`services/material_search.py`), with result caching.
- [ ] Selecting videos that match the learner profile, with the same Arabic fallback.
- [ ] Assembling the full roadmap and agreeing its endpoint contract with the ASP.NET Core backend.
- [ ] Real stage data. **Undecided:** the backend sends it, or this service reads the database. Only `sources/stage_source.py` should change either way, plus its caller if the input changes.
- [ ] A fallback model for when Gemini keeps returning `503`.
- [ ] Tests for the `/queries/` route and the stage source.
- [ ] Verifying that the Docker image includes the `sources/` and `data/` folders.

## How it works

```mermaid
flowchart LR
    Client -->|answers| Assessment["POST /assessment/"]
    Assessment -->|learner profile| Client
    Client -->|stage id and profile| Queries["POST /queries/"]
    Stages[("stage source")] --> Queries
    Assessment --> Gateway["llm/gateway.py"]
    Queries --> Gateway
    Gateway --> Gemini["Gemini API"]
    Queries -.->|planned| YouTube["YouTube Data API"]
```

| Layer       | Responsibility                                               |
| ----------- | ------------------------------------------------------------ |
| `api/`      | HTTP requests, responses and status codes                    |
| `services/` | Workflows: build prompts, call the model, check results      |
| `llm/`      | Model client, retries and prompt text                        |
| `core/`     | Data models and domain rules, with no network calls          |
| `sources/`  | Loading data from outside and converting it to `core` models |

## Project layout

```text
.
├── api
│   ├── main.py
│   └── routes
│       ├── assessment.py
│       ├── queries.py
│       └── questions.py
├── core
│   ├── question_bank.py
│   ├── roadmap_schema.py
│   ├── schema.py
│   ├── styles.py
│   └── validator.py
├── data
│   ├── learning_preferences_questions_ar_eg.json
│   └── sample_stage.json
├── llm
│   ├── gateway.py
│   └── prompts
│       ├── learning_style_assessment.py
│       └── query_generation.py
├── services
│   ├── learning_style_assessor.py
│   └── query_generator.py
├── sources
│   └── stage_source.py
├── test
│   ├── test_end_to_end.py
│   ├── test_query_generator.py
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

| Variable            | Meaning                                                               |
| ------------------- | --------------------------------------------------------------------- |
| `GEMINI_API_KEY`    | AI Studio API key                                                     |
| `GEMINI_MODEL_NAME` | Model code, for example `gemini-3.5-flash-lite`, not the display name |

Write the values unquoted, because Docker's `--env-file` keeps quote characters.

## Running

Start the development server. It restarts when a `.py` file changes, while a change to `.env` needs a manual restart.

```bash
python -m uvicorn api.main:app --reload --port 8000
```

Interactive API docs are served at `http://127.0.0.1:8000/docs`.

## API

### `GET /questions/`

Returns the questionnaire. Questions have ids `q1`, `q2` and so on, each with options `a` to `d`.

### `POST /assessment/`

Takes one chosen option for every question.

```json
{
  "answers": {
    "q1": "d",
    "q2": "a",
    "q3": "c",
    "q4": "b",
    "q5": "a",
    "q6": "b",
    "q7": "d",
    "q8": "c",
    "q9": "d",
    "q10": "c",
    "q11": "d",
    "q12": "b",
    "q13": "d",
    "q14": "a",
    "q15": "d"
  }
}
```

Returns the learner profile shown in the next request's `preferences`.

| Status | Meaning                                                       |
| ------ | ------------------------------------------------------------- |
| `200`  | Assessment completed                                          |
| `422`  | Answers do not match the question bank. No model call is made |
| `502`  | The model failed or returned unusable output                  |

### `POST /queries/`

Takes a stage id and a complete learner profile. The sample stages are `http-basics` and `rest-api-fundamentals`.

```json
{
  "stage_id": "http-basics",
  "preferences": {
    "primary_style": "Hands-On Learning",
    "secondary_style": "Practical Learning",
    "preferences": {
      "english_comfort": "intermediate",
      "preferred_formats": ["video"],
      "content_length": "short_bites",
      "theory_practice_order": "practice_first",
      "guidance_level": "light_hints",
      "checkpoint_style": "build_a_project",
      "project_scale": "progressive_projects",
      "stuck_behavior": "keep_experimenting"
    },
    "description": "The learner prefers to experiment with real problems first and finds spoken English hard without subtitles."
  }
}
```

Example response, where the exact queries vary between calls:

```json
{
  "items": [
    {
      "skill_id": "1",
      "skill_name": "request methods",
      "queries": ["شرح HTTP request methods", "REST API methods tutorial"]
    },
    {
      "skill_id": "2",
      "skill_name": "status codes",
      "queries": ["أكواد HTTP status codes شرح", "HTTP status codes explained"]
    }
  ]
}
```

The `X-Generation-Seconds` response header reports how long generation took.

| Status | Meaning                                                                       |
| ------ | ----------------------------------------------------------------------------- |
| `200`  | Queries generated for every skill                                             |
| `404`  | Unknown `stage_id`                                                            |
| `422`  | Invalid request body or learner profile                                       |
| `502`  | The model failed or did not cover every skill. The cause is in the server log |

## The learner profile

Defined in `core/schema.py`, with the vocabularies in `core/styles.py`.

**Styles** (`primary_style` and `secondary_style`, which must differ): Visual, Auditory, Reading/Writing, Hands-On, Practical, Conceptual and Social Learning.

| Preference              | Allowed values                                                                         |
| ----------------------- | -------------------------------------------------------------------------------------- |
| `english_comfort`       | `basic`, `intermediate`, `advanced`                                                    |
| `preferred_formats`     | 1 to 3 of `video`, `interactive_course`, `documentation`, `book`, `article`, `podcast` |
| `content_length`        | `short_bites`, `medium`, `long_deep_dives`                                             |
| `theory_practice_order` | `theory_first`, `practice_first`, `interleaved`, `example_first`                       |
| `guidance_level`        | `self_directed`, `light_hints`, `fully_guided`                                         |
| `checkpoint_style`      | `quizzes`, `coding_exercises`, `build_a_project`, `explain_to_others`                  |
| `project_scale`         | `small_exercises`, `mini_projects`, `capstone`, `progressive_projects`                 |
| `stuck_behavior`        | `read_documentation`, `ask_community`, `keep_experimenting`, `watch_tutorial`          |

`description` is a short paragraph of at most 600 characters.

## Testing

```bash
python -m pytest -v
```

| File                      | Covers                                                                           |
| ------------------------- | -------------------------------------------------------------------------------- |
| `test_end_to_end.py`      | The questionnaire and assessment through the real app, with a fake Gemini client |
| `test_setup.py`           | Styles, profile schema, question bank and validator                              |
| `test_query_generator.py` | That a query plan covers each skill exactly once, with a fake model              |

None of these judge the quality of real model output.

## Docker

Build the image, then run it with the variables injected at start-up.

```bash
docker build -t ai-microservice .
docker run --rm -p 8000:8000 --env-file .env ai-microservice
```

## Design notes

- **No `extra="forbid"` on models sent to Gemini.** It adds `additionalProperties` to the schema, which the Gemini API rejects. Unknown profile fields are therefore ignored.
- **The model is injected into the query generator**, so tests can replace Gemini with a fake.
- **YouTube search quota** defaults to 100 `search.list` calls per day, so queries are limited to two per skill and results should be cached.
- **Free-tier data use.** Google may use free-tier prompts to improve its products. Use fake data while developing.

## Adding a feature

Define the result model in `core/`, add a prompt in `llm/prompts/`, write a service that calls the gateway, and add a route.
