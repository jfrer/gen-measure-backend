from typing import Literal
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.concurrency import asynccontextmanager
from sqlmodel import Session, select, func

from app.models import Author, AuthorPublic, AuthorPublicWithPublicationLinks, AuthorPublicWithPublications, Funder, Grant, Institution, Publication, PublicationAuthorLink, PublicationCreateFull, PublicationPublic, PublicationPublicFull, Source, Topic
from .database import create_db_and_tables, get_db_session


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield

app = FastAPI(lifespan=lifespan)
    
@app.get("/")
async def ping():
    return { "message": "Hello world" }

@app.get("/author/orcid", response_model=AuthorPublicWithPublicationLinks)
async def get_author_by_ORCID(orc_id: str, session: Session = Depends(get_db_session)):
    db_author = session.exec(select(Author).where(Author.orcid == orc_id)).first()
    if not db_author:
        raise HTTPException(status_code=404, detail="Author not found")
    return db_author

@app.get("/author/openalexid", response_model=AuthorPublicWithPublicationLinks)
async def get_author_by_openalex_id(openalex_id: str, session: Session = Depends(get_db_session)):
    db_author = session.exec(select(Author).where(Author.openalex_id == openalex_id)).first()
    if not db_author:
        raise HTTPException(status_code=404, detail="Author not found")
    return db_author

@app.get("/authors", response_model=list[AuthorPublic])
async def get_authors(
    *, 
    session: Session = Depends(get_db_session), 
    offset: int = 0, 
    limit: int = Query(default=100, le=100),
    sort_by: Literal["id", "display_name", "ocrid", "openalex_id", "last_name"] = Query(default="id"),
    sort_order: Literal["asc", "desc"] = Query(default="asc")
):
    #virtual last_name sorting
    if sort_by == "last_name":
        sort_column = func.replace(
            func.trim(Author.display_name), 
            func.rtrim(
                func.trim(Author.display_name), 
                func.replace(func.trim(Author.display_name), ' ', '~')
            ), 
        '')
    else:   
        sort_column = getattr(Author, sort_by)
    if sort_order == "desc":
        sort_column = sort_column.desc()
    
    authors = session.exec(select(Author).order_by(sort_column).offset(offset).limit(limit)).all()
    return authors

@app.get("/publications", response_model=list[PublicationPublic])
async def get_publications(*, session: Session = Depends(get_db_session), offset: int = 0, limit: int = Query(default=100, le=100)):
    publications = session.exec(select(Publication).offset(offset).limit(limit)).all()
    return publications

@app.get("/publication/{id}", response_model=PublicationPublic)
async def get_publication(id: int, session: Session = Depends(get_db_session)):
    db_publication = session.get(Publication, id)
    if not db_publication:
        raise HTTPException(status_code=404, detail="Publication not found")
    return db_publication

@app.post("/publication", response_model=PublicationPublicFull)
async def create_publication(*, session: Session = Depends(get_db_session), publication: PublicationCreateFull):
    db_publication = None
    if publication.doi:
        stmt = select(Publication).where(Publication.doi == publication.doi)
        db_publication = session.exec(stmt).first()
    else:
        stmt = select(Publication).where(
            Publication.year == publication.year, Publication.title == publication.title
        )
        db_publication = session.exec(stmt).first()
    print(db_publication)
    if db_publication:
        raise HTTPException(409, "Publication already exists")
    
    db_publication = Publication.model_validate(publication.model_dump(exclude={"authors", "source", "topics", "grants"}))
    session.add(db_publication)
    session.flush()

    for author_link in publication.authors:
        db_author = None
        author = author_link.author
        if author.openalex_id:
            stmt = select(Author).where(Author.openalex_id == author.openalex_id)
            db_author = session.exec(stmt).first()
        if not db_author and author.orcid:
            stmt = select(Author).where(Author.orcid == author.orcid)
            db_author = session.exec(stmt).first()
        if not db_author:
            db_author = Author.model_validate(author)
            session.add(db_author)
            session.flush()
        
        db_pub_author_link = PublicationAuthorLink(
            publication_id=db_publication.id,
            author_id=db_author.id,
            author_position=author_link.author_position,
            author_affilations_raw=author_link.raw_affiliations
        )
        session.add(db_pub_author_link)
        session.flush()

        for institution in author_link.institutions:
            db_institution = None
            if institution.openalex_id:
                stmt = select(Institution).where(Institution.openalex_id == institution.openalex_id)
                db_institution = session.exec(stmt).first()
            if not db_institution:
                db_institution = Institution.model_validate(institution)
                session.add(db_institution)
                session.flush()
            db_pub_author_link.author_affiliations.append(db_institution)

    if publication.source:
        db_source = None
        if publication.source.openalex_id:
            stmt = select(Source).where(Source.openalex_id == publication.source.openalex_id)
            db_source = session.exec(stmt).first()
        if not db_source and publication.source.issn_l:
            stmt = select(Source).where(Source.issn_l == publication.source.issn_l)
            db_source = session.exec(stmt).first()
        if not db_source:
            stmt = select(Source).where(Source.display_name == publication.source.display_name)
            db_source = session.exec(stmt).first()
        if not db_source:
            db_source = Source.model_validate(publication.source.model_dump())
            session.add(db_source)
            session.flush()
        db_publication.source = db_source

    for topic in publication.topics:
        db_topic = None
        if topic.openalex_id:
            stmt = select(Topic).where(Topic.openalex_id == topic.openalex_id)
            db_topic = session.exec(stmt).first()
        if not db_topic:
            db_topic = Topic.model_validate(topic)
            session.add(db_topic)
            session.flush()
        db_publication.topics.append(db_topic)

    for grant in publication.grants:
        db_funder = None
        if grant.funder.openalex_id:
            stmt = select(Funder).where(Funder.openalex_id == grant.funder.openalex_id)
            db_funder = session.exec(stmt).first()
        if not db_funder and grant.funder.doi:
            stmt = select(Funder).where(Funder.doi == grant.funder.doi)
            db_funder = session.exec(stmt).first()
        if not db_funder:
            db_funder = Funder.model_validate(grant.funder.model_dump())
            session.add(db_funder)
            session.flush()
        stmt = select(Grant).where(Grant.award_id == grant.award_id, Grant.funder_id == db_funder.id)
        db_grant = session.exec(stmt).first()
        if not db_grant:
            db_grant = Grant.model_validate(grant.model_dump(exclude={"funder"}))
            db_grant.funder = db_funder
            db_grant.publication = db_publication
            session.add(db_grant)
            session.flush()
    
    session.commit()
    session.refresh(db_publication)
    return db_publication