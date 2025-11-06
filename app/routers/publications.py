from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, and_, col, func, select
from sqlalchemy.orm import aliased

from app.database import get_db_session
from app.models import Author, Domain, Funder, Grant, Institution, Publication, PublicationAuthorLink, PublicationCreateFull, PublicationPublic, PublicationPublicFull, PublicationTopicLink, Source, Subfield, Topic, TopicField
from app.schemas import DomainQueryParams, PaginationParams, YearQueryParams
from app.services.helper import get_domain_filter_with_joins, get_publication_year_filter


router = APIRouter(
    prefix="/publications",
    tags=["publications"]
)

@router.get("/", response_model=list[PublicationPublic])
async def get_publications(
    *,
    session: Session = Depends(get_db_session), 
    pagination: Annotated[PaginationParams, Depends()],
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParams, Depends()]
):
    year_filter = get_publication_year_filter(year_query)

    stmt = select(Publication)
    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    for domain_join in domain_joins:
        stmt = stmt.join(domain_join.target, domain_join.onclause, isouter=domain_join.outer)
    if domain_filter is not None:
        stmt = stmt.where(domain_filter)
    
    publications = session.exec(
        stmt
        .where(year_filter)
        .group_by(col(Publication.id))
        .offset(pagination.offset)
        .limit(pagination.limit)
    ).all()
    return publications

@router.get("/counts", tags=["dashboard"])
async def get_publications_count(
    *, 
    session: Session = Depends(get_db_session), 
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParams, Depends()],
):
    stmt = select(
        Publication.year,
        func.count(func.distinct(col(Publication.id))).label("count"),
    ).select_from(Publication)
    
    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    for domain_join in domain_joins:
        stmt = stmt.join(domain_join.target, domain_join.onclause, isouter=domain_join.outer)
    if domain_filter is not None:
        stmt = stmt.where(domain_filter)
    
    year_filter = get_publication_year_filter(year_query)
    stmt = stmt.where(year_filter)

    stmt = stmt.group_by(col(Publication.year))

    results = session.exec(stmt).all()
    per_year = {}
    total = 0
    for year, count in results:
        if year is None:
            per_year["missing"] = count
        else:
            per_year[str(year)] = count
        total += count
    return {
        "per_year": per_year,
        "total": total,
    }
@router.get("/citations", tags=["dashboard"])
async def get_publications_citations_count(
    *, 
    session: Session = Depends(get_db_session),
    year_query_published: Annotated[YearQueryParams, Depends()], #TODO: add year_query_cited,
    domain_query: Annotated[DomainQueryParams, Depends()],
):
    stmt = select(Publication.citations_count).select_from(Publication).where(Publication.citations_count != None)
    
    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    for domain_join in domain_joins:
        stmt = stmt.join(domain_join.target, domain_join.onclause, isouter=domain_join.outer)
    if domain_filter is not None:
        stmt = stmt.where(domain_filter)

    year_filter = get_publication_year_filter(year_query_published)
    stmt = stmt.where(year_filter)
    stmt = stmt.group_by(col(Publication.id))
    
    result = session.exec(stmt).all()
    total = sum(list(result)) if result else 0 #type: ignore
    num_publications = len(list(result)) if result else 0
    
    return {
        "citations_total": total,
        "num_publications_with_citations": num_publications,
        "citations_average": total / num_publications if num_publications > 0 else 0
    }

@router.get("/{id}", response_model=PublicationPublicFull)
async def get_publication(id: int, session: Session = Depends(get_db_session)):
    db_publication = session.get(Publication, id)
    if not db_publication:
        raise HTTPException(status_code=404, detail="Publication not found")
    return db_publication

@router.post("/", response_model=PublicationPublicFull)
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
        if not db_author and not author.openalex_id and not author.orcid:
            stmt = select(Author).where(Author.display_name == author.display_name)
            db_author = session.exec(stmt).first()
            #only use db_author if also without ids
            if db_author and (db_author.openalex_id or db_author.orcid):
                db_author = None
        if not db_author:
            db_author = Author.model_validate(author)
            session.add(db_author)
            session.flush()
        stmt = ( 
            select(PublicationAuthorLink)
            .where(PublicationAuthorLink.publication_id == db_publication.id)
            .where(PublicationAuthorLink.author_id == db_author.id)
        )
        db_pub_author_link = session.exec(stmt).first()
        if not db_pub_author_link:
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
    #TODO: refactor, add helper method for hierarchy
    for topic_link in publication.topics:
        db_topic = None
        topic = topic_link.topic
        if topic.openalex_id:
            stmt = select(Topic).where(Topic.openalex_id == topic.openalex_id)
            db_topic = session.exec(stmt).first()
        if not db_topic:
            db_topic = Topic.model_validate(topic.model_dump())
            session.add(db_topic)
            session.flush()
        if topic.subfield:
            db_subfield = None
            subfield = topic.subfield
            if subfield.openalex_id:
                stmt = select(Subfield).where(Subfield.openalex_id == subfield.openalex_id)
                db_subfield = session.exec(stmt).first()
            if not db_subfield:
                db_subfield = Subfield.model_validate(subfield.model_dump())
                session.add(db_subfield)
                session.flush()
            db_topic.subfield = db_subfield
            if subfield.topicfield:
                db_topicfield = None
                topicfield = subfield.topicfield
                if topicfield.openalex_id:
                    stmt = select(TopicField).where(TopicField.openalex_id == topicfield.openalex_id)
                    db_topicfield = session.exec(stmt).first()
                if not db_topicfield:
                    db_topicfield = TopicField.model_validate(topicfield.model_dump())
                    session.add(db_topicfield)
                    session.flush()
                db_subfield.topicfield = db_topicfield
                if topicfield.domain:
                    db_domain = None
                    domain = topicfield.domain
                    if domain.openalex_id:
                        stmt = select(Domain).where(Domain.openalex_id == domain.openalex_id)
                        db_domain = session.exec(stmt).first()
                    if not db_domain:
                        db_domain = Domain.model_validate(domain.model_dump())
                        session.add(db_domain)
                        session.flush()
                    db_topicfield.domain = db_domain
        
        stmt = (
            select(PublicationTopicLink)
            .where(PublicationTopicLink.publication_id == db_publication.id)
            .where(PublicationTopicLink.topic_id == db_topic.id)
        )
        db_publication_topic_link = session.exec(stmt).first()
        if not db_publication_topic_link:
            db_publication_topic_link = PublicationTopicLink(
                publication_id=db_publication.id,
                topic_id=db_topic.id,
                score=topic_link.score,
            )
            session.add(db_publication_topic_link)
            session.flush()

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

@router.get("/coauthorships/", response_model=list[Publication])
def get_coauthor_publications(
    *,
    session: Session = Depends(get_db_session),
    author1_id: int = Query(),
    author2_id: int = Query(),
):
    pa_link1 = aliased(PublicationAuthorLink)
    pa_link2 = aliased(PublicationAuthorLink)
    stmt = (
        select(Publication)
        .join(pa_link1, col(pa_link1.publication_id) == col(Publication.id))
        .join(
            pa_link2,
            and_((pa_link2.publication_id == Publication.id), (col(pa_link2.author_id) == author2_id))
        )
        .where(col(pa_link1.author_id) == author1_id)
    )
    db_publications = session.exec(stmt).all()
    return db_publications