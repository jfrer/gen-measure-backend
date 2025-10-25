from typing import Annotated, Literal
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, col, func, select

from app.database import get_db_session
from app.models import Publication, Source, SourcePublicWithCount
from app.schemas import DomainQueryParams, YearQueryParams
from app.services.helper import get_domain_filter_with_joins, get_publication_year_filter


router = APIRouter(
    prefix="/sources",
    tags=["sources"]
)

@router.get("/ranking", response_model=list[SourcePublicWithCount], tags=["dashboard"])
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