from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, col, func, or_, select

from app.database import get_db_session
from app.models import AuthorPublicationInstitutionLink, Institution, InstitutionPublic, InstitutionPublicFull, InstitutionPublicWithCounts, PublicationAuthorLink
from app.schemas import PaginationParams


router = APIRouter(
    prefix="/institutions",
    tags=["institutions"]
)

@router.get("/", response_model=list[InstitutionPublic])
async def get_institutions(
    *,
    session: Session = Depends(get_db_session),
    name_query: list[str] = Query(None),
    sort_by: Literal["id", "display_name"] = Query(default="id"),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    pagination: Annotated[PaginationParams, Depends()]
):
    sort_column = col(getattr(Institution, sort_by))
    if sort_order == "desc":
        sort_column = sort_column.desc()

    stmt = select(Institution)
    if name_query is not None:
        stmt = stmt.where(
            or_(*[col(Institution.display_name).contains(q) for q in name_query])
        )
    stmt = stmt.order_by(sort_column).offset(pagination.offset).limit(pagination.limit)
    db_institutions = session.exec(stmt).all()
    return db_institutions

@router.get("/stats", response_model=list[InstitutionPublicWithCounts])
async def get_institutions_stats(
    *,
    session: Session = Depends(get_db_session),
    name_query: list[str] = Query(None),
    sort_by: Literal["id", "display_name", "publication_count", "author_count"] = Query(default="id"),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    pagination: Annotated[PaginationParams, Depends()]
):


    publication_count = func.count(func.distinct(col(PublicationAuthorLink.publication_id))).label("publication_id")
    author_count = func.count(func.distinct(col(PublicationAuthorLink.author_id))).label("author_count")

    if sort_by == "publication_count":
        sort_column = publication_count
    elif sort_by == "author_count":
        sort_column = author_count
    else:
        sort_column = col(getattr(Institution, sort_by))
    if sort_order == "desc":
        sort_column = sort_column.desc()

    stmt = (
        select(Institution, publication_count, author_count)
        .select_from(Institution)
        .join(AuthorPublicationInstitutionLink, col(AuthorPublicationInstitutionLink.institution_id) == col(Institution.id))
        .join(PublicationAuthorLink, col(PublicationAuthorLink.id) == col(AuthorPublicationInstitutionLink.author_publication_id))
    )
    if name_query is not None:
        stmt = stmt.where(
            or_(*[col(Institution.display_name).contains(q) for q in name_query])
        )
    stmt = (
        stmt
        .group_by(col(Institution.id))
        .order_by(sort_column)
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    results = session.exec(stmt).all()
    return [
        InstitutionPublicWithCounts(
            **insti.model_dump(),
            publication_count=pub_count,
            author_count=author_count
        ) for insti, pub_count, author_count in results
    ]

@router.get("/{id}", response_model=InstitutionPublicFull)
async def get_institution(id: int, session: Session = Depends(get_db_session)):
    db_institution = session.get(Institution, id)
    if not db_institution:
        raise HTTPException(status_code=404, detail="Institution not found")
    return db_institution

#TODO NUMPartner here