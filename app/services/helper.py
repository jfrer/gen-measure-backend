from sqlalchemy import ColumnElement, Select
from sqlmodel import and_, col, func, or_, select
from sqlalchemy.orm import aliased

from app.models import Publication, PublicationAuthorLink


def get_publication_year_where_clause(min_year: int | None, max_year: int | None, include_missing_year: bool) -> ColumnElement[bool]:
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
