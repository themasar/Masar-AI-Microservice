# AI Microservice

The AI service of the Masar career-development platform, built with FastAPI, Gemini and the YouTube Data API. It assesses how a learner prefers to study, writes search queries for the skills of a roadmap stage, and fetches candidate learning material from YouTube.

## Status

### Done

- **Questionnaire:** 15 multiple-choice questions in Egyptian Arabic, served by `GET /questions/`.
- **Learning style assessment:** `POST /assessment/` turns the answers into a structured learner profile.
- **Search query generation:** `POST /queries/` writes two YouTube queries for every skill of a stage, each labelled with its language and intent.
- **Material fetching:** `POST /materials/` returns candidate videos and playlists for every skill, with their details.
- **Search caching:** search results are kept in SQLite for 30 days.
- **Logging:** searches, cache hits, warnings and errors are written to a rotating log file.
- **LLM gateway:** structured output, retries and a single error type.
- **Sample stage data** for developing without a database.

### Not done yet

- [ ] Selecting material that matches the learner profile, possibly asking for more queries when the candidates are weak.
- [ ] Assembling the full roadmap and agreeing its endpoint contract with the ASP.NET Core backend.
- [ ] Real stage data from the team's Supabase database. Only `sources/stage_source.py` and a connection file should be needed.
- [ ] Moving the cache to Supabase Postgres.
- [ ] Authentication on the endpoints.
- [ ] Retries for YouTube requests.
- [ ] A fallback model for when Gemini keeps returning `503`.
- [ ] Tests for the `/queries/` and `/materials/` routes and the stage source.
- [ ] Verifying that the Docker image includes every package and the `data/` folder.

## How it works

```mermaid
flowchart LR
    Client -->|answers| Assessment["POST /assessment/"]
    Assessment -->|learner profile| Client
    Client -->|stage id and profile| Queries["POST /queries/"]
    Queries -->|query plan| Client
    Client -->|query plan| Materials["POST /materials/"]
    Materials -->|candidates| Client
    Stages[("stage source")] --> Queries
    Assessment --> Gateway["llm/gateway.py"]
    Queries --> Gateway
    Gateway --> Gemini["Gemini API"]
    Materials --> Cache[("search cache")]
    Materials --> YouTubeGateway["youtube/gateway.py"]
    YouTubeGateway --> YouTube["YouTube Data API"]
```

| Layer            | Responsibility                                               |
| ---------------- | ------------------------------------------------------------ |
| `api/`           | HTTP requests, responses, status codes and dependencies      |
| `services/`      | Workflows: query generation and material fetching            |
| `llm/`           | Model client, retries and prompt text                        |
| `youtube/`       | The only code that calls YouTube                             |
| `cache/`         | The cache contract and its SQLite implementation             |
| `core/`          | Data models and domain rules, with no network calls          |
| `sources/`       | Loading data from outside and converting it to `core` models |
| `observability/` | Logging setup                                                |

## Project layout

```text
.
├── api
│   ├── dependencies.py
│   ├── main.py
│   └── routes
│       ├── assessment.py
│       ├── materials.py
│       ├── queries.py
│       └── questions.py
├── cache
│   ├── search_cache.py
│   └── sqlite_search_cache.py
├── core
│   ├── material_schema.py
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
├── observability
│   └── logging_setup.py
├── services
│   ├── learning_style_assessor.py
│   ├── material_fetcher.py
│   └── query_generator.py
├── sources
│   └── stage_source.py
├── test
│   ├── test_end_to_end.py
│   ├── test_material_fetcher.py
│   ├── test_query_generator.py
│   ├── test_setup.py
│   ├── test_sqlite_search_cache.py
│   └── test_youtube_api.py
├── youtube
│   └── gateway.py
├── Dockerfile
└── requirements.txt
```

## Setup

Requires Python 3.12 or newer (developed on 3.14), a Gemini API key from [Google AI Studio](https://aistudio.google.com/) and a YouTube Data API key.

Create and activate a virtual environment, then install the dependencies.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in the values.

```bash
cp .env.example .env
```

| Variable            | Meaning                                                               |
| ------------------- | --------------------------------------------------------------------- |
| `GEMINI_API_KEY`    | AI Studio API key                                                     |
| `GEMINI_MODEL_NAME` | Model code, for example `gemini-3.5-flash-lite`, not the display name |
| `YOUTUBE_API_KEY`   | Google Cloud API key for YouTube Data API v3                          |

Write the values unquoted, because Docker's `--env-file` keeps quote characters.

To get the YouTube key, create a project in the [Google Cloud Console](https://console.cloud.google.com/), enable **YouTube Data API v3**, create an API key and restrict it to that API.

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
      "queries": [
        { "text": "شرح HTTP request methods", "language": "ar", "intent": "general" },
        { "text": "REST API methods project", "language": "en", "intent": "practice" }
      ]
    }
  ]
}
```

| Field      | Allowed values                                          |
| ---------- | ------------------------------------------------------- |
| `language` | `ar`, `en`                                              |
| `intent`   | `general`, `explanation`, `full_course`, `practice`     |

Unless the learner prefers `short_bites`, the prompt asks for one `full_course` query per skill. The `X-Generation-Seconds` response header reports how long generation took.

| Status | Meaning                                                                       |
| ------ | ----------------------------------------------------------------------------- |
| `200`  | Queries generated for every skill                                             |
| `404`  | Unknown `stage_id`                                                            |
| `422`  | Invalid request body or learner profile                                       |
| `502`  | The model failed or did not cover every skill. The cause is in the server log |

### `POST /materials/`

Takes the response of `POST /queries/` as it is.

Example response, shortened to one candidate with made-up values:

```json
{
  "items": [
    {
      "skill_id": "1",
      "skill_name": "request methods",
      "candidates": [
        {
          "kind": "playlist",
          "youtube_id": "PLexample",
          "title": "HTTP Course",
          "channel": "Example Channel",
          "description": "From the basics",
          "duration_seconds": 5400,
          "video_count": 9,
          "language": "en",
          "tags": ["http", "rest"],
          "view_count": 21000,
          "title_has_arabic": false,
          "url": "https://www.youtube.com/playlist?list=PLexample"
        }
      ]
    }
  ]
}
```

A video has a `video_count` of 1. A playlist's duration is the sum of its available videos, and its language, tags and view count are summarised from them. `language` is `null` when YouTube does not declare it.

The `X-Fetch-Seconds` response header reports how long fetching took.

| Status | Meaning                                          |
| ------ | ------------------------------------------------ |
| `200`  | Fetched. A skill may have no candidates          |
| `422`  | Invalid query plan                               |
| `502`  | A YouTube request failed, such as for the quota  |

## Material rules

| Rule                                        | Effect                                             |
| ------------------------------------------- | -------------------------------------------------- |
| Each query                                  | Up to 5 results, videos and playlists mixed        |
| `full_course` query                         | An extra search for playlists only                 |
| Standalone video of 3 minutes or less       | Dropped                                            |
| Video in a language other than `ar` or `en` | Dropped, including `zxx` (no spoken language)      |
| Video with an unknown language or `und`     | Kept, with `language` as `null`                    |
| Playlist with 20% or more unusable videos   | Dropped                                            |
| Playlist with no available videos           | Dropped                                            |
| Playlist that YouTube refuses to list       | Skipped, with a warning in the log                 |
| Description                                 | Cut to 300 characters                              |

## Cache

Search results are stored in `data/material_cache.sqlite3`, which is not committed. Only the kind and ID of each result are cached, so details are fetched on every request.

- An entry is identified by skill ID, query language and whether a playlist search ran. The query text is not part of the key.
- Entries expire after 30 days, and expired rows are deleted on the next save.
- The fetcher depends on the `SearchCache` contract in `cache/search_cache.py`. To change the storage, write another implementation and return it from `api/dependencies.py`.

Delete the database file to clear the cache.

## Logging

Application logs go to `logs/ai-microservice.log` only. The file rotates at 1 MB and 3 old files are kept. API keys are removed from YouTube error messages.

```bash
tail -F logs/ai-microservice.log
```

## YouTube quota

By default a project gets 100 `search.list` calls per day. Detail requests use a separate pool of 10,000 units. A stage of 7 skills costs about 21 searches without cached results, or 14 for a `short_bites` learner.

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

| File                          | Covers                                                                           |
| ----------------------------- | -------------------------------------------------------------------------------- |
| `test_end_to_end.py`          | The questionnaire and assessment through the real app, with a fake Gemini client |
| `test_setup.py`               | Styles, profile schema, question bank and validator                              |
| `test_query_generator.py`     | That a query plan covers each skill exactly once, with a fake model              |
| `test_material_fetcher.py`    | Searching, filtering and playlist summaries, with a fake source and cache        |
| `test_sqlite_search_cache.py` | Saving, finding and expiring cache entries                                       |
| `test_youtube_api.py`         | Response conversion and error handling, with a fake client                       |

No test calls Gemini or YouTube, and none judge the quality of real results.

## Docker

Build the image, then run it with the variables injected at start-up.

```bash
docker build -t ai-microservice .
docker run --rm -p 8000:8000 --env-file .env ai-microservice
```

The cache and log files live inside the container, so they are lost when it is removed unless their folders are mounted as volumes.

## Design notes

- **No `extra="forbid"` on models sent to Gemini.** It adds `additionalProperties` to the schema, which the Gemini API rejects. Unknown profile fields are therefore ignored.
- **External services are injected.** The query generator receives the model, and the material fetcher receives the YouTube source and the cache, so tests can use fakes.
- **YouTube text is untrusted.** Titles, descriptions and tags are written by strangers, so any prompt that reads them must treat them as data, never as instructions.
- **Free-tier data use.** Google may use free-tier prompts to improve its products. Use fake data while developing.

## Adding a feature

Define the result model in `core/`, write a service and add a route. A feature that uses the model also needs a prompt in `llm/prompts/`.
