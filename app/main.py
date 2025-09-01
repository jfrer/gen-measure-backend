from fastapi import Depends, FastAPI, Query
from fastapi.concurrency import asynccontextmanager
from sqlmodel import Session, select

from app.models import AuthorPublicWithPublications, Publication, PublicationCreateFull, PublicationPublic, PublicationPublicFull
from .database import create_db_and_tables, get_db_session


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield

app = FastAPI(lifespan=lifespan)
    
@app.get("/")
async def ping():
    return { "message": "Hello world" }

@app.get("/author/orcid/{orc_id}", response_model=AuthorPublicWithPublications)
async def get_author_by_ORCID(ocr_id: str, session: Session = Depends(get_db_session)):
    return

@app.get("/author/openalexid/{openalex_id}", response_model=AuthorPublicWithPublications)
async def get_author_by_openalex_id(openalex_id: str, session: Session = Depends(get_db_session)):
    return

@app.get("/publications/", response_model=list[PublicationPublic])
async def read_publications(*, session: Session = Depends(get_db_session), offset: int = 0, limit: int = Query(default=100, le=100)):
    publications = session.exec(select(Publication).offset(offset).limit(limit)).all()
    return publications

@app.post("/publication/", response_model=PublicationPublicFull)
async def create_publication(*, session: Session = Depends(get_db_session), publication: PublicationCreateFull):
    
    for author in publication.authors:
        pass
        #check if author exists, if not add them to db and flush session, in any case append db_author to extra data authors, validate model with extra data authors
    
    for topic in publication.topics:
        pass
    db_publication = Publication.model_validate(publication)
    session.add(db_publication)
    session.commit()
    session.refresh(db_publication)
    return db_publication