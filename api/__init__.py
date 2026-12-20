from fastapi import FastAPI

from api.routes import questions, assessment

app = FastAPI(
    title="Learning Style Assessment API",
    description="An API for assessing learning preferences and styles.",
    version="1.0.0",
)

app.include_router(questions.router)
app.include_router(assessment.router)


@app.get("/")
def root():
    return {"message": "Learning Style Assessment API"}
