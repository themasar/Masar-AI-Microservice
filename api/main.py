from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from observability.logging_setup import configure_logging
from api.routes import assessment, queries, questions, materials, stages


FRONTEND_ORIGINS = [
    "http://localhost:3000",
    "https://masar-sage.vercel.app",
    "https://masaregy.vercel.app/",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    yield


app = FastAPI(
    title="Learning Style Assessment API",
    description="An API for assessing learning preferences and styles.",
    version="2.0.0",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

app.include_router(questions.router)
app.include_router(assessment.router)
app.include_router(queries.router)
app.include_router(materials.router)
app.include_router(stages.router)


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
