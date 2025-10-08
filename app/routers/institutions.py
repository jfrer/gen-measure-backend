from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, col, or_, select

from app.database import get_db_session
from app.models import Institution, InstitutionPublic, InstitutionPublicFull
from app.schemas import PaginationParams


router = APIRouter(
    prefix="/institutions",
    tags=["institutions"]
)

@router.get("/{id}", response_model=InstitutionPublicFull)
async def get_institution(id: int, session: Session = Depends(get_db_session)):
    db_institution = session.get(Institution, id)
    if not db_institution:
        raise HTTPException(status_code=404, detail="Institution not found")
    return db_institution

@router.get("/", response_model=list[InstitutionPublic])
async def get_institutions(
    *,
    session: Session = Depends(get_db_session),
    name_query: list[str] = Query(None),
    pagination: Annotated[PaginationParams, Depends()]
):
    stmt = select(Institution)
    if name_query is not None:
        stmt = stmt.where(
            or_(*[col(Institution.display_name).contains(q) for q in name_query])
        )
    stmt = stmt.offset(pagination.offset).limit(pagination.limit)
    db_institutions = session.exec(stmt).all()
    return db_institutions