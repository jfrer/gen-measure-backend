from sqlalchemy import ColumnElement
from sqlmodel import and_, col, or_

from app.models import Publication


def get_publication_year_where_clause(min_year: int | None, max_year: int | None, include_missing_year: bool) -> ColumnElement[bool]:
    conditions = [col(Publication.year) != None]
    if min_year is not None:
        conditions.append(col(Publication.year) >= min_year)
    if max_year is not None:
        conditions.append(col(Publication.year) <= max_year)
    year_range_expr = and_(*conditions)
    where_stmt = or_(year_range_expr, Publication.year == None) if include_missing_year else year_range_expr
    return where_stmt