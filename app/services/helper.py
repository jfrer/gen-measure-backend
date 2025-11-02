from collections import defaultdict
from typing import Any, Literal
from fastapi import HTTPException
from sqlalchemy import ColumnElement, Select
from sqlmodel import SQLModel, Session, and_, col, exists, func, not_, or_, select
from sqlalchemy.orm import aliased

from app.schemas import DomainQueryParams, DomainQueryParamsTopicEndpoints, JoinFuncParams, YearQueryParams
from app.models import Author, Domain, DomainPublicWithCountFullHierarchy, Publication, PublicationAuthorLink, PublicationTopicLink, Subfield, SubfieldPublicWithCountFullHierarchy, SupportRequest, SupportRequestStatus, Topic, TopicField, TopicFieldPublicWithCountFullHierarchy, TopicPublicWithCount


def get_publication_year_filter(params: YearQueryParams) -> ColumnElement[bool]:
    min_year = params.min_year
    max_year = params.max_year
    include_missing_year = params.include_missing_year
    conditions = [col(Publication.year) != None]
    if min_year is not None:
        conditions.append(col(Publication.year) >= min_year)
    if max_year is not None:
        conditions.append(col(Publication.year) <= max_year)
    year_range_expr = and_(*conditions)
    where_stmt = or_(year_range_expr, Publication.year == None) if include_missing_year else year_range_expr
    return where_stmt

domain_level_map = {
    "domain": col(Domain.id),
    "field": col(TopicField.id),
    "subfield": col(Subfield.id),
    "topic": col(Topic.id),
}

def get_domain_filter(topic_level: Literal["domain", "field", "subfield", "topic"], id: int):
    return domain_level_map[topic_level] == id

def get_domain_filter_with_joins(params: DomainQueryParams | DomainQueryParamsTopicEndpoints) -> tuple[list[JoinFuncParams], ColumnElement[bool] | None]:
    '''
    Returns: 
        - list of joins in order from the reference point of Publication
        - filter to use in where() or None
    '''
    level = params.topic_level
    id = params.topic_level_entity_id
    if isinstance(params, DomainQueryParams):
        missing_only = params.missing_topics_only
        if missing_only:
            return [], not_(
                exists().where(col(PublicationTopicLink.publication_id) == col(Publication.id))
            )

    if not level or not id:
        return [], None
    
    joins = [
        JoinFuncParams(target=PublicationTopicLink, onclause=col(PublicationTopicLink.publication_id) == col(Publication.id), outer=True),
        JoinFuncParams(target=Topic, onclause=col(Topic.id) == col(PublicationTopicLink.topic_id), outer=True)
    ]
    if level != "topic":
        joins.append(JoinFuncParams(target=Subfield, onclause=col(Subfield.id) == col(Topic.subfield_id), outer=True))
        if level != "subfield":
            joins.append(JoinFuncParams(target=TopicField, onclause=col(TopicField.id) == col(Subfield.topicfield_id), outer=True))
            if level != "field":
                joins.append(JoinFuncParams(target=Domain, onclause=col(Domain.id) == col(TopicField.domain_id), outer=True))

    return joins, get_domain_filter(level, id)

def get_graph_edges_stmt(where_stmt: ColumnElement[bool], additional_joins: list[JoinFuncParams]):
    pa_link1 = aliased(PublicationAuthorLink)
    pa_link2 = aliased(PublicationAuthorLink)
    edge_stmt = (
        select(
            col(pa_link1.author_id).label("a1"),
            col(pa_link2.author_id).label("a2"),
            func.count(func.distinct(col(pa_link1.publication_id))).label("weight")
        )
        .join(pa_link2, and_((pa_link1.publication_id == pa_link2.publication_id), (col(pa_link1.author_id) < col(pa_link2.author_id))))
        .join(Publication, col(Publication.id) == col(pa_link1.publication_id))

    )
    for add_join in additional_joins:
        edge_stmt = edge_stmt.join(add_join.target, add_join.onclause, isouter=add_join.outer)
    edge_stmt = (
      edge_stmt
        .where(where_stmt)
        .group_by(col(pa_link1.author_id), col(pa_link2.author_id))  
    )

    return edge_stmt

def get_graph_authors_stmt(author_ids: set[int]):
    pub_counts = (
        select(
            col(PublicationAuthorLink.author_id).label("author_id"),
            func.count(func.distinct(PublicationAuthorLink.publication_id)).label("pub_count")
        )
        .where(col(PublicationAuthorLink.author_id).in_(author_ids))
        .group_by(col(PublicationAuthorLink.author_id))
        .cte("pub_counts")
    )

    author_subfield_sum = (
        select(
            col(PublicationAuthorLink.author_id).label("author_id"),
            col(Subfield.id).label("subfield_id"),
            func.sum(PublicationTopicLink.score).label("total_score")
        )
        .outerjoin(
            PublicationTopicLink,
            col(PublicationTopicLink.publication_id) == col(PublicationAuthorLink.publication_id)
        )
        .outerjoin(Topic, col(Topic.id) == col(PublicationTopicLink.topic_id))
        .outerjoin(Subfield, col(Subfield.id) == col(Topic.subfield_id))
        .where(col(PublicationAuthorLink.author_id).in_(author_ids))
        .group_by(col(PublicationAuthorLink.author_id), col(Subfield.id))
        .cte("author_subfield_sum")
    )

    ranked = (
        select(
            author_subfield_sum.c.author_id,
            author_subfield_sum.c.subfield_id,
            func.row_number().over(
                partition_by=author_subfield_sum.c.author_id,
                order_by=author_subfield_sum.c.total_score.desc().nulls_last()
            ).label("rank")
        ).cte("ranked")
    )

    top_subfields = (
        select(
            ranked.c.author_id,
            ranked.c.subfield_id.label("primary_subfield_id")
        ).where(ranked.c.rank == 1)
        .cte("top_subfields")
    )

    top_subfields_with_names = (
        select(
            top_subfields.c.author_id,
            top_subfields.c.primary_subfield_id,
            col(Subfield.display_name).label("primary_subfield_name"),
        )
        .outerjoin(Subfield, col(Subfield.id) == top_subfields.c.primary_subfield_id)
        .cte("top_subfields_with_names")
    )

    return (
        select(
            Author,
            pub_counts.c.pub_count,
            top_subfields_with_names.c.primary_subfield_id,
            top_subfields_with_names.c.primary_subfield_name,
        )
        .outerjoin(pub_counts, pub_counts.c.author_id == Author.id)
        .outerjoin(top_subfields_with_names, top_subfields_with_names.c.author_id == Author.id)
        .where(col(Author.id).in_(author_ids))
    )

def get_topic_with_count(topic: Topic, topic_publications_map: dict[int, set[int]]) -> TopicPublicWithCount:
    publication_ids = topic_publications_map.get(topic.id or -1, set())
    return TopicPublicWithCount.model_validate({
        **topic.model_dump(), 
        "publication_count": len(publication_ids)
    })

def get_subfield_nested_with_count(subfield: Subfield, topic_publications_map: dict[int, set[int]]) -> SubfieldPublicWithCountFullHierarchy:
    topics = filter(lambda topic: topic.publication_count > 0,[get_topic_with_count(topic, topic_publications_map) for topic in subfield.topics])
    publication_ids: set[int] = set()
    for topic in subfield.topics:
        publication_ids.update(topic_publications_map.get(topic.id or -1, set()))
    return SubfieldPublicWithCountFullHierarchy.model_validate({
        **subfield.model_dump(),
        "publication_count": len(publication_ids),
        "topics": topics,
    })

def get_field_nested_with_count(field: TopicField, topic_publications_map: dict[int, set[int]]) -> TopicFieldPublicWithCountFullHierarchy:
    subfields = filter(lambda subfield: subfield.publication_count > 0, [get_subfield_nested_with_count(subfield, topic_publications_map) for subfield in field.subfields])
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
    fields = filter(lambda field: field.publication_count > 0, [get_field_nested_with_count(field, topic_publications_map) for field in domain.topicfields])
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

def nest_data_usage_request_metrics(results, level: str):
    """Transform flat SQL rows into nested hierarchical JSON."""
    data: defaultdict[tuple, dict[str, Any]] = defaultdict(lambda: {"request_types": defaultdict(lambda: {"data_integration_centers": defaultdict(dict)})})

    for row in results:
        year = int(row.year) if row.year else None
        month = int(row.month) if row.month and level in ["month", "day"] else None
        day = int(row.day) if row.day and level == "day" else None
        key = (year,) if level == "year" else (year, month) if level == "month" else (year, month, day)
        entry = data[key]

        # Record the time grouping
        entry["year"] = year
        if month: entry["month"] = month
        if day: entry["day"] = day

        # Add metrics for request_type / num_partner
        rt = entry["request_types"][row.request_type]
        rt["data_integration_centers"][row.data_integration_center_id] = {
            "data_integration_center_id": row.data_integration_center_id,
            "avg_response_days": row.avg_response_days,
            "min_response_days": row.min_response_days,
            "max_response_days": row.max_response_days,
            "response_count": row.response_count,
            "response_approved_count": row.response_approved_count
        }

    # Flatten nested dicts → lists
    output = []
    for key, entry in data.items():
        entry["request_types"] = [
            {
                "type": rt_type,
                "data_integration_centers": list(rt_data["data_integration_centers"].values())
            }
            for rt_type, rt_data in entry["request_types"].items()
        ]
        output.append(entry)
    return {"data": output}


def update_relationship(
    session: Session,
    parent_obj,
    relation_attr: str,
    model,
    ids_to_add: list[int],
    ids_to_remove: list[int],
):
    relation_list = getattr(parent_obj, relation_attr)
    # Add new related objects
    for obj_id in ids_to_add or []:
        db_obj = session.get(model, obj_id)
        if not db_obj:
            raise HTTPException(status_code=404, detail=f"{model.__name__} with id {obj_id} not found")
        if db_obj not in relation_list:
            relation_list.append(db_obj)

    # Remove related objects
    for obj_id in ids_to_remove or []:
        db_obj = session.get(model, obj_id)
        if not db_obj:
            raise HTTPException(status_code=404, detail=f"{model.__name__} with id {obj_id} not found")
        if db_obj in relation_list:
            relation_list.remove(db_obj)


def filter_by_latest_status_is_closing(
    statement,
    is_closing: bool | None,
):
    """Optionally filter SupportRequests based on their latest status' is_closing flag.

    If is_closing is None, the statement is returned unchanged.
    If False, SupportRequests with no statuses are also included.
    """

    if is_closing is None:
        return statement  # No filtering

    latest_status_subq = (
        select(
            col(SupportRequestStatus.support_request_id).label("support_request_id"),
            func.max(col(SupportRequestStatus.timestamp_utc)).label("latest_ts"),
        )
        .group_by(col(SupportRequestStatus.support_request_id))
        .subquery()
    )

    latest_status_alias = (
        select(SupportRequestStatus)
        .join(
            latest_status_subq,
            (col(SupportRequestStatus.support_request_id) == latest_status_subq.c.support_request_id)
            & (col(SupportRequestStatus.timestamp_utc) == latest_status_subq.c.latest_ts),
        )
        .subquery()
    )

    # LEFT JOIN → include requests with no statuses
    statement = (
        statement.outerjoin(latest_status_alias, col(SupportRequest.id) == latest_status_alias.c.support_request_id)
        .where(
            or_(
                latest_status_alias.c.is_closing == is_closing,
                # If filtering for is_closing=False, include requests with no statuses
                latest_status_alias.c.is_closing.is_(None) if not is_closing else False,
            )
        )
    )

    return statement