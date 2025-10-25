
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, col, func, select
from sqlalchemy.orm import selectinload

from app.database import get_db_session
from app.models import Domain, DomainPublicWithCount, DomainPublicWithCountFullHierarchy, Publication, PublicationTopicLink, Subfield, SubfieldPublicWithCount, Topic, TopicField, TopicFieldPublicWithCount, TopicPublicWithCount
from app.schemas import DomainQueryParamsTopicEndpoints, YearQueryParams
from app.services.helper import get_domain_filter, get_domain_filter_with_joins, get_domain_nested_with_count, get_publication_year_filter


router = APIRouter(
    tags=['domains']
)

@router.get("/topics/counts", response_model=list[TopicPublicWithCount])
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

@router.get("/subfields/counts", response_model=list[SubfieldPublicWithCount])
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

@router.get("/fields/counts", response_model=list[TopicFieldPublicWithCount])
async def get_fields_publication_counts(
    *, 
    session: Session = Depends(get_db_session),
    domain_id: int | None = Query(default=None),
    year_query: Annotated[YearQueryParams, Depends()],
):
    stmt = (
        select(TopicField, func.count(func.distinct(col(PublicationTopicLink.publication_id))).label("publication_count"))
        .select_from(TopicField)
        .outerjoin(Subfield, col(Subfield.topicfield_id) == col(TopicField.id))
        .outerjoin(Topic, col(Topic.subfield_id) == col(Subfield.id))
        .outerjoin(PublicationTopicLink, col(PublicationTopicLink.topic_id) == col(Topic.id))

    )

    if year_query.min_year is not None or year_query.max_year is not None or not year_query.include_missing_year:
        year_filter = get_publication_year_filter(year_query)
        stmt = stmt.outerjoin(Publication, col(Publication.id) == col(PublicationTopicLink.publication_id)).where(year_filter)
    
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

@router.get("/domains/counts", response_model=list[DomainPublicWithCount], tags=["dashboard"])
async def get_domains_publication_counts(
    *, 
    session: Session = Depends(get_db_session),
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParamsTopicEndpoints, Depends()],
):
    stmt = (
        select(Domain, func.count(func.distinct(col(PublicationTopicLink.publication_id))).label("publication_count"))
        .select_from(Domain)
        .outerjoin(TopicField, col(TopicField.domain_id) == col(Domain.id))
        .outerjoin(Subfield, col(Subfield.topicfield_id) == col(TopicField.id))
        .outerjoin(Topic, col(Topic.subfield_id) == col(Subfield.id))
        .outerjoin(PublicationTopicLink, col(PublicationTopicLink.topic_id) == col(Topic.id))
    )

    if domain_query.topic_level and domain_query.topic_level_entity_id:
        stmt = stmt.where(get_domain_filter(domain_query.topic_level, domain_query.topic_level_entity_id))

    if year_query.min_year is not None or year_query.max_year is not None or not year_query.include_missing_year:
        year_filter = get_publication_year_filter(year_query)
        stmt = stmt.outerjoin(Publication, col(Publication.id) == col(PublicationTopicLink.publication_id)).where(year_filter)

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


@router.get("/domains/nested-counts", response_model=list[DomainPublicWithCountFullHierarchy], tags=["dashboard"])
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