from fastapi import FastAPI
from fastapi.concurrency import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware

from app.routers import communication, governance, support_requests, users

from .database import create_db_and_tables
from .routers import authors, domains, network_analysis, publications, sources, institutions, data_requests, projects
from .config import tags_metadata

@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield

app = FastAPI(lifespan=lifespan, openapi_tags=tags_metadata)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(authors.router)
app.include_router(domains.router)
app.include_router(network_analysis.router)
app.include_router(publications.router)
app.include_router(sources.router)
app.include_router(institutions.router)
app.include_router(projects.router)
data_requests.router.include_router(data_requests.requests_router)
data_requests.router.include_router(data_requests.deposits_router)
app.include_router(data_requests.router)
app.include_router(users.router)
app.include_router(communication.router)
app.include_router(governance.router)
app.include_router(support_requests.router)
    
@app.get("/")
async def ping():
    return { "message": "Hello world" }
