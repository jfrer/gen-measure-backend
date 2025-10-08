from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, func, select

from app.database import get_db_session
from app.models import Author, AuthorPublic, AuthorPublicWithPublicationLinks
from app.schemas import PaginationParams

router = APIRouter(
    prefix="/authors",
    tags=["authors"]
)

@router.get("/{id}", response_model=AuthorPublicWithPublicationLinks)
async def get_author_by_id(id: int, session: Session = Depends(get_db_session)):
    db_author = session.get(Author, id)
    if not db_author:
        raise HTTPException(status_code=404, detail="Author not found")
    return db_author

@router.get("/orcid", response_model=AuthorPublicWithPublicationLinks)
async def get_author_by_ORCID(orc_id: str, session: Session = Depends(get_db_session)):
    db_author = session.exec(select(Author).where(Author.orcid == orc_id)).first()
    if not db_author:
        raise HTTPException(status_code=404, detail="Author not found")
    return db_author

@router.get("/openalexid", response_model=AuthorPublicWithPublicationLinks)
async def get_author_by_openalex_id(openalex_id: str, session: Session = Depends(get_db_session)):
    db_author = session.exec(select(Author).where(Author.openalex_id == openalex_id)).first()
    if not db_author:
        raise HTTPException(status_code=404, detail="Author not found")
    return db_author

@router.get("/", response_model=list[AuthorPublic])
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