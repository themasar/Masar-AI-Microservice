"""Entry point of the FastAPI application, registering every route module.

Example input:
    GET /

Example output:
    {"message": "Learning Style Assessment API"}
"""

from fastapi import FastAPI

from api.routes import assessment, queries, questions, materials

app = FastAPI(
    title="Learning Style Assessment API",
    description="An API for assessing learning preferences and styles.",
    version="2.0.0",
)

app.include_router(questions.router)
app.include_router(assessment.router)
app.include_router(queries.router)
app.include_router(materials.router)


@app.get("/")
def root():
    """Return the API name, as a quick check that the server is running.

    Parameters: none.

    Output:
        A dictionary with a message.

    Example input:
        GET /

    Example output:
        {"message": "Learning Style Assessment API"}
    """
    return {"message": "Learning Style Assessment API"}
