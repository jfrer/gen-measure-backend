from typing import Annotated, Literal
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.concurrency import asynccontextmanager
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, and_, col, select, func
from sqlalchemy.orm import aliased, selectinload
import logging
import time

from app.models import Author, AuthorPublic, AuthorPublicNetwork, AuthorPublicWithPublicationLinks, Domain, DomainPublicWithCount, DomainPublicWithCountFullHierarchy, Funder, Grant, Institution, Publication, PublicationAuthorLink, PublicationCreateFull, PublicationPublic, PublicationPublicFull, PublicationTopicLink, Source, SourcePublic, SourcePublicWithCount, Subfield, SubfieldPublicWithCount, Topic, TopicField, TopicFieldPublicWithCount, TopicPublicWithCount
from app.schemas import DomainQueryParams, DomainQueryParamsTopicEndpoints, PaginationParams, YearQueryParams
from app.services.helper import get_domain_filter, get_domain_filter_with_joins, get_domain_nested_with_count, get_graph_authors_stmt, get_graph_edges_stmt, get_publication_year_filter
from app.services.network_analysis import get_graph_json, get_graph_layout, get_network_stats, get_graph_from_edges_and_nodes
from .database import create_db_and_tables, get_db_session


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

logger = logging.getLogger(__name__)


    
@app.get("/")
async def ping():
    return { "message": "Hello world" }

@app.get("/author/{id}", response_model=AuthorPublicWithPublicationLinks)
async def get_author_by_id(id: int, session: Session = Depends(get_db_session)):
    db_author = session.get(Author, id)
    if not db_author:
        raise HTTPException(status_code=404, detail="Author not found")
    return db_author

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
    pagination: Annotated[PaginationParams, Depends()],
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
    
    authors = session.exec(select(Author).order_by(sort_column).offset(pagination.offset).limit(pagination.limit)).all()
    return authors

@app.get("/publications", response_model=list[PublicationPublic])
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

@app.get("/publications/counts")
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
@app.get("/publications/citations")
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
    
    result = session.exec(stmt).all()
    total = sum(list(result)) if result else 0 #type: ignore
    num_publications = len(list(result)) if result else 0
    
    return {
        "citations_total": total,
        "num_publications_with_citations": num_publications,
        "citations_average": total / num_publications if num_publications > 0 else 0
    }

@app.get("/publication/{id}", response_model=PublicationPublicFull)
async def get_publication(id: int, session: Session = Depends(get_db_session)):
    db_publication = session.get(Publication, id)
    if not db_publication:
        raise HTTPException(status_code=404, detail="Publication not found")
    return db_publication

@app.post("/publication", response_model=PublicationPublicFull)
async def create_publication(*, session: Session = Depends(get_db_session), publication: PublicationCreateFull):
    logger.error("Creating publication")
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
    logger.error("Publication created")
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

@app.get("/sources/ranking", response_model=list[SourcePublicWithCount])
async def get_sources_ranking(
    *,
    session: Session = Depends(get_db_session),
    limit: int | None = Query(default=None),
    ranking_key: Literal["impact_factor", "h_index", "i10_index"] = Query(default="impact_factor"),
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParams, Depends()]
):
    stmt = (
        select(Source, func.count(func.distinct(Publication.id)).label("publication_count"))
        .outerjoin(Publication, col(Publication.source_id) == col(Source.id))
    )

    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    for domain_join in domain_joins:
        stmt = stmt.join(domain_join.target, domain_join.onclause, isouter=domain_join.outer)
    if domain_filter is not None:
        stmt = stmt.where(domain_filter)
    
    year_filter = get_publication_year_filter(year_query)
    stmt =  (
        stmt
        .where(year_filter)
        .group_by(col(Source.id))
        .order_by(col(getattr(Source, ranking_key)).desc())
    ) 

    if limit is not None:
        stmt = stmt.limit(limit)
    
    results = session.exec(stmt).all()

    return [
        SourcePublicWithCount.model_validate({
            **source.model_dump(),
            "publication_count": count,
        }) for source, count in results
    ]

@app.get("/network-analysis/stats", response_class=JSONResponse)
async def get_network_analysis_statistics(
    *, 
    session: Session = Depends(get_db_session), 
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParams, Depends()],
):
    start_time = time.time()

    filter = get_publication_year_filter(year_query)
    
    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    if domain_filter is not None:
        filter = and_(filter, domain_filter)    
    else:
        domain_joins = []

    edge_stmt = get_graph_edges_stmt(filter, domain_joins)
    edges = session.exec(edge_stmt).all()
    
    author_ids = set()
    for a1, a2, _ in edges:
        author_ids.add(a1)
        author_ids.add(a2)
    
    author_stmt = select(Author).where(col(Author.id).in_(author_ids))
    authors = session.exec(author_stmt).all()

    db_time = time.time()

    graph = get_graph_from_edges_and_nodes(edges, list(authors))

    graph_time = time.time()
    #density, average clustering, overall clustering, diameter
    stats = await get_network_stats(graph)
    stats_time = time.time()
    logger.error(f"DB: {db_time - start_time}")
    logger.error(f"Graph: {graph_time - db_time}")
    logger.error(f"Stats: {stats_time - graph_time}")
    return stats

@app.get("/network-analysis/graph", response_class=JSONResponse)
async def get_network_analysis_graph(
    *, 
    session: Session = Depends(get_db_session),
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParams, Depends()]
):
    start_time = time.time()

    filter = get_publication_year_filter(year_query)
    
    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    if domain_filter is not None:
        filter = and_(filter, domain_filter)    
    else:
        domain_joins = []
    edge_stmt = get_graph_edges_stmt(filter, domain_joins)
    edges = session.exec(edge_stmt).all()

    author_ids = set[int]()
    for a1, a2, _ in edges:
        author_ids.add(a1)
        author_ids.add(a2)
    
    author_stmt = get_graph_authors_stmt(author_ids)
    author_results = session.exec(author_stmt).all()

    authors = [
        AuthorPublicNetwork(
            **author.model_dump(),
            publication_count=pub_count,
            primary_subfield_id=primary_subfield_id,
            primary_subfield_name=primary_subfield_name,
        ) for author, pub_count, primary_subfield_id, primary_subfield_name in author_results
    ]
    db_time = time.time()

    graph = get_graph_from_edges_and_nodes(edges, list(authors))

    graph_time = time.time()
    
    graph = await get_graph_layout(graph)

    layout_time = time.time()
    
    json = get_graph_json(graph)

    json_time = time.time()
    logger.error(f"DB: {db_time - start_time}")
    logger.error(f"Graph: {graph_time - db_time}")
    logger.error(f"Layout: {layout_time - graph_time}")
    logger.error(f"JSON: {json_time - layout_time}")
    return json

@app.get("/coauthorships/publications", response_model=list[Publication])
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

@app.get("/topics/counts", response_model=list[TopicPublicWithCount])
async def get_topics_publication_counts(
    *, 
    session: Session = Depends(get_db_session),
    subfield_id: int | None = Query(default=None),
    year_query: Annotated[YearQueryParams, Depends()],
):
    stmt = (
        select(Topic, func.count(func.distinct(col(PublicationTopicLink.publication_id))).label("publication_count"))
        .select_from(Topic)
        .outerjoin(PublicationTopicLink, col(PublicationTopicLink.topic_id) == col(Topic.id))
    )

    if year_query.min_year is not None or year_query.max_year is not None or not year_query.include_missing_year:
        year_filter = get_publication_year_filter(year_query)
        stmt = stmt.outerjoin(Publication, col(Publication.id) == col(PublicationTopicLink.publication_id)).where(year_filter)

    if subfield_id:
        stmt = stmt.where(Topic.subfield_id == subfield_id)

    stmt = (
        stmt
        .group_by(col(Topic.id))
        .order_by(func.count(func.distinct(col(PublicationTopicLink.publication_id))).desc())
    )

    results = session.exec(stmt).all()
    return [
        TopicPublicWithCount(
            **topic.model_dump(),
            publication_count = count
        ) for topic, count in results
    ]

@app.get("/subfields/counts", response_model=list[SubfieldPublicWithCount])
async def get_subfields_publication_counts(
    *, 
    session: Session = Depends(get_db_session),
    field_id: int | None = Query(default=None),
    year_query: Annotated[YearQueryParams, Depends()],
):
    stmt = (
        select(Subfield, func.count(func.distinct(col(PublicationTopicLink.publication_id))).label("publication_count"))
        .select_from(Subfield)
        .outerjoin(Topic, col(Topic.subfield_id) == col(Subfield.id))
        .outerjoin(PublicationTopicLink, col(PublicationTopicLink.topic_id) == col(Topic.id))
    )

    if year_query.min_year is not None or year_query.max_year is not None or not year_query.include_missing_year:
        year_filter = get_publication_year_filter(year_query)
        stmt = stmt.outerjoin(Publication, col(Publication.id) == col(PublicationTopicLink.publication_id)).where(year_filter)

    if field_id:
        stmt = stmt.where(Subfield.topicfield_id == field_id)

    stmt = (
        stmt        
        .group_by(col(Subfield.id))
        .order_by(func.count(func.distinct(col(PublicationTopicLink.publication_id))).desc())
    )
    results = session.exec(stmt).all()
    return [
        SubfieldPublicWithCount(
            **subfield.model_dump(),
            publication_count = count
        ) for subfield, count in results
    ]

@app.get("/fields/counts", response_model=list[TopicFieldPublicWithCount])
async def get_fields_publication_counts(
    *, 
    session: Session = Depends(get_db_session),
    domain_id: int | None = Query(default=None),
    year_query: Annotated[YearQueryParams, Depends()],
):
    stmt = (
        select(TopicField, func.count(func.distinct(col(PublicationTopicLink.publication_id))).label("publication_count"))
        .select_from(TopicField)
        .outerjoin(Subfield, and_(Subfield.topicfield_id == TopicField.id))
        .outerjoin(Topic, and_(Topic.subfield_id == Subfield.id))
        .outerjoin(PublicationTopicLink, and_(PublicationTopicLink.topic_id == Topic.id))

    )

    if year_query.min_year is not None or year_query.max_year is not None or not year_query.include_missing_year:
        year_filter = get_publication_year_filter(year_query)
        stmt = stmt.outerjoin(Publication, and_(Publication.id == PublicationTopicLink.publication_id)).where(year_filter)
    
    if domain_id:
        stmt = stmt.where(TopicField.domain_id == domain_id)

    stmt = (
        stmt
        .group_by(col(TopicField.id))
        .order_by(func.count(func.distinct(col(PublicationTopicLink.publication_id))).desc())
    )

    results = session.exec(stmt).all()
    return [
        TopicFieldPublicWithCount(
            **topicfield.model_dump(),
            publication_count = count
        ) for topicfield, count in results
    ]

@app.get("/domains/counts", response_model=list[DomainPublicWithCount])
async def get_domains_publication_counts(
    *, 
    session: Session = Depends(get_db_session),
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParamsTopicEndpoints, Depends()],
):
    stmt = (
        select(Domain, func.count(func.distinct(col(PublicationTopicLink.publication_id))).label("publication_count"))
        .select_from(Domain)
        .outerjoin(TopicField, and_(TopicField.domain_id == Domain.id))
        .outerjoin(Subfield, and_(Subfield.topicfield_id == TopicField.id))
        .outerjoin(Topic, and_(Topic.subfield_id == Subfield.id))
        .outerjoin(PublicationTopicLink, and_(PublicationTopicLink.topic_id == Topic.id))
    )

    if domain_query.topic_level and domain_query.topic_level_entity_id:
        stmt = stmt.where(get_domain_filter(domain_query.topic_level, domain_query.topic_level_entity_id))

    if year_query.min_year is not None or year_query.max_year is not None or not year_query.include_missing_year:
        year_filter = get_publication_year_filter(year_query)
        stmt = stmt.outerjoin(Publication, and_(Publication.id == PublicationTopicLink.publication_id)).where(year_filter)

    stmt = (
        stmt
        .group_by(col(Domain.id))
        .order_by(func.count(func.distinct(col(PublicationTopicLink.publication_id))).desc())
    )

    results = session.exec(stmt).all()
    return [
        DomainPublicWithCount(
            **domain.model_dump(),
            publication_count = count 
        ) for domain, count in results
    ]


@app.get("/domains/nested-counts", response_model=list[DomainPublicWithCountFullHierarchy])
async def get_domains_publication_counts_nested(
    *, 
    session: Session = Depends(get_db_session),
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParamsTopicEndpoints, Depends()],
):
    year_filter = get_publication_year_filter(year_query) 

    topic_mappings_stmt = (
        select(PublicationTopicLink.topic_id, Publication.id)
        .join(Publication, col(Publication.id) == col(PublicationTopicLink.publication_id))
        .where(year_filter)
    )

    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    for domain_join in domain_joins[1:]:
        topic_mappings_stmt = topic_mappings_stmt.join(domain_join.target, domain_join.onclause, isouter=domain_join.outer)
    if domain_filter is not None:
        topic_mappings_stmt = topic_mappings_stmt.where(domain_filter)

    topic_mappings_result = session.exec(topic_mappings_stmt).all()
    
    topic_publications_map: dict[int, set[int]] = {}
    for topic_id, publication_id in topic_mappings_result:
        topic_publications_map.setdefault(topic_id or -1, set()).add(publication_id or -1)
    
    hierarchy_stmt = select(Domain).options(
        selectinload(Domain.topicfields)
        .selectinload(TopicField.subfields)
        .selectinload(Subfield.topics)
    )

    domains = session.exec(hierarchy_stmt)
    
    return filter(lambda domain: domain.publication_count > 0, [get_domain_nested_with_count(domain, topic_publications_map) for domain in domains])