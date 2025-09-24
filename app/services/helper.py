from sqlalchemy import ColumnElement, Select
from sqlmodel import and_, col, func, or_, select
from sqlalchemy.orm import aliased

from app.params import YearQueryParams
from app.models import Domain, DomainPublicWithCountFullHierarchy, Publication, PublicationAuthorLink, Subfield, SubfieldPublicWithCountFullHierarchy, Topic, TopicField, TopicFieldPublicWithCountFullHierarchy, TopicPublicWithCount


def get_publication_year_where_clause(year_query: YearQueryParams) -> ColumnElement[bool]:
    min_year = year_query.min_year
    max_year = year_query.max_year
    include_missing_year = year_query.include_missing_year
    conditions = [col(Publication.year) != None]
    if min_year is not None:
        conditions.append(col(Publication.year) >= min_year)
    if max_year is not None:
        conditions.append(col(Publication.year) <= max_year)
    year_range_expr = and_(*conditions)
    where_stmt = or_(year_range_expr, Publication.year == None) if include_missing_year else year_range_expr
    return where_stmt

def get_graph_edges_stmt(where_stmt: ColumnElement[bool]):
    pa_link1 = aliased(PublicationAuthorLink)
    pa_link2 = aliased(PublicationAuthorLink)
    edge_stmt = (
        select(
            col(pa_link1.author_id).label("a1"),
            col(pa_link2.author_id).label("a2"),
            func.count(func.distinct(col(pa_link1.publication_id))).label("weight")
        )
        .join(pa_link2, and_((pa_link1.publication_id == pa_link2.publication_id), (col(pa_link1.author_id) < col(pa_link2.author_id))))
        .join(Publication, and_(Publication.id == pa_link1.publication_id))
        .where(where_stmt)
        .group_by(col(pa_link1.author_id), col(pa_link2.author_id))
    )
    return edge_stmt

def get_topic_with_count(topic: Topic, topic_publications_map: dict[int, set[int]]) -> TopicPublicWithCount:
    publication_ids = topic_publications_map.get(topic.id or -1, set())
    return TopicPublicWithCount.model_validate({
        **topic.model_dump(), 
        "publication_count": len(publication_ids)
    })

def get_subfield_nested_with_count(subfield: Subfield, topic_publications_map: dict[int, set[int]]) -> SubfieldPublicWithCountFullHierarchy:
    topics = [get_topic_with_count(topic, topic_publications_map) for topic in subfield.topics]
    publication_ids: set[int] = set()
    for topic in subfield.topics:
        publication_ids.update(topic_publications_map.get(topic.id or -1, set()))
    return SubfieldPublicWithCountFullHierarchy.model_validate({
        **subfield.model_dump(),
        "publication_count": len(publication_ids),
        "topics": topics,
    })

def get_field_nested_with_count(field: TopicField, topic_publications_map: dict[int, set[int]]) -> TopicFieldPublicWithCountFullHierarchy:
    subfields = [get_subfield_nested_with_count(subfield, topic_publications_map) for subfield in field.subfields]
    publication_ids: set[int] = set()
    for subfield in field.subfields:
        for topic in subfield.topics:
            publication_ids.update(topic_publications_map.get(topic.id or -1, set()))

    return TopicFieldPublicWithCountFullHierarchy.model_validate({
        **field.model_dump(),
        "publication_count": len(publication_ids),
        "subfields": subfields,
    })

def get_domain_nested_with_count(domain: Domain, topic_publications_map: dict[int, set[int]]) -> DomainPublicWithCountFullHierarchy:
    fields = [get_field_nested_with_count(field, topic_publications_map) for field in domain.topicfields]
    publication_ids: set[int] = set()
    for field in domain.topicfields:
        for subfield in field.subfields:
            for topic in subfield.topics:
                publication_ids.update(topic_publications_map.get(topic.id or -1, set()))
    return DomainPublicWithCountFullHierarchy.model_validate({
        **domain.model_dump(),
        "publication_count": len(publication_ids),
        "fields": fields,
    })