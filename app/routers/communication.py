#Workshops, Presentations, Messages, MediaResonance

import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, col, func, select

from app.database import get_db_session
from app.enums import PresentationType, WorkshopType
from app.models import MessageCount, MessageCountCreate, MessageCountPublic, Presentation, PresentationCreate, PresentationPublic, Workshop, WorkshopCreate, WorkshopPublic
from app.schemas import CountTimeMetrics, PaginationParams


router = APIRouter(
    prefix="/communication",
    tags=["communication"]
)

@router.post("/workshops", response_model=WorkshopPublic)
def create_workshop(workshop: WorkshopCreate, session: Session = Depends(get_db_session)):
    db_workshop = Workshop.model_validate(workshop)
    session.add(db_workshop)
    session.commit()
    session.refresh(db_workshop)
    return db_workshop


@router.get("/workshops", response_model=list[WorkshopPublic])
def list_workshops(
    *, 
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()],
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None) 
):
    stmt = select(Workshop)
    if start_date:
        stmt = stmt.where(MessageCount.date >= start_date)
    if end_date:
        stmt = stmt.where(MessageCount.date <= end_date)
    stmt.order_by(col(Workshop.date))
    return session.exec(stmt.offset(pagination.offset).limit(pagination.limit)).all()

@router.get(
    "/workshops/counts", 
    response_model=list[CountTimeMetrics], 
    tags=["dashboard"],
    description="Get the workshop or meeting counts per aggragation level. Querying by year or month drills down in aggregation. Get the meeting counts by changing the workshop_type to meeting (default=workshop)."
)
def get_workshop_counts(
    *, 
    year: int | None = Query(None),
    month: int | None = Query(None),
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()],
    workshop_type: WorkshopType = Query(WorkshopType.WORKSHOP),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    if not year:
        level = "year"
    elif year and not month:
        level = "month"
    else:
        level = "day"
    date_col = col(Workshop.date)
    year_col = func.extract("year", date_col).label("year")
    month_col = func.extract("month", date_col).label("month")
    day_col = func.extract("day", date_col).label("day")

    group_cols = [year_col]
    if level in ("month", "day"):
        group_cols.append(month_col)
    if level == "day":
        group_cols.append(day_col)

    stmt = (
        select(*[
            *group_cols, 
            func.count(col(Workshop.id)).label("count")
        ])
        .group_by(*group_cols)
        .where(col(Workshop.type) == workshop_type)
    )
    if year is not None:
        stmt = stmt.where(year_col == year)
    if month is not None:
        stmt = stmt.where(month_col == month)

    if start_date:
        stmt = stmt.where(date_col >= start_date)
    if end_date:
        stmt = stmt.where(date_col <= end_date)

    rows = session.exec(stmt.offset(pagination.offset).limit(pagination.limit)).all()
    return [
        CountTimeMetrics(
            year=int(row.year),
            month=(row.month) if level in ("month", "day") else None,
            day=int(row.day) if level == "day" else None,
            count=row.count
        ) for row in rows
    ]


@router.get("/workshops/{id}", response_model=WorkshopPublic)
def get_workshop(id: int, session: Session = Depends(get_db_session)):
    db_workshop = session.get(Workshop, id)
    if not db_workshop:
        raise HTTPException(404, "Workshop not found")
    return db_workshop

@router.post("/message-counts", response_model=MessageCountPublic)
def create_message_count(message_count: MessageCountCreate, session: Session = Depends(get_db_session)):
    db_message_count = session.exec(
        select(MessageCount)
        .where(MessageCount.date == message_count.date)
    ).first()
    if db_message_count:
        raise HTTPException(409, "Message count with this date already exists")
    
    db_message_count = MessageCount.model_validate(message_count)
    session.add(db_message_count)
    session.commit()
    session.refresh(db_message_count)
    return db_message_count

@router.get("/message-counts", response_model=list[MessageCountPublic])
def list_message_counts(
    *, 
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()],
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    stmt = select(MessageCount)
    if start_date:
        stmt = stmt.where(MessageCount.date >= start_date)
    if end_date:
        stmt = stmt.where(MessageCount.date <= end_date)
    db_message_counts = session.exec(stmt.offset(pagination.offset).limit(pagination.limit)).all()
    return db_message_counts

@router.get("/message-counts/aggregated", response_model=list[CountTimeMetrics], tags=["dashboard"])
def get_message_counts_aggregated(
    *, 
    year: int | None = Query(None),
    month: int | None = Query(None),
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()],
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    if not year:
        level = "year"
    elif year and not month:
        level = "month"
    else:
        level = "day"
    date_col = col(MessageCount.date)
    year_col = func.extract("year", date_col).label("year")
    month_col = func.extract("month", date_col).label("month")
    day_col = func.extract("day", date_col).label("day")

    group_cols = [year_col]
    if level in ("month", "day"):
        group_cols.append(month_col)
    if level == "day":
        group_cols.append(day_col)

    stmt = (
        select(*[
            *group_cols, 
            func.sum(col(MessageCount.count)).label("count")
        ])
        .group_by(*group_cols)
    )
    if year is not None:
        stmt = stmt.where(year_col == year)
    if month is not None:
        stmt = stmt.where(month_col == month)

    if start_date:
        stmt = stmt.where(date_col>= start_date)
    if end_date:
        stmt = stmt.where(date_col <= end_date)

    rows = session.exec(stmt.offset(pagination.offset).limit(pagination.limit)).all()
    return [
        CountTimeMetrics(
            year=int(row.year),
            month=(row.month) if level in ("month", "day") else None,
            day=int(row.day) if level == "day" else None,
            count=row.count
        ) for row in rows
    ]

@router.get("/message-counts/{id}", response_model=MessageCountPublic)
def get_message_count(id: int, session: Session = Depends(get_db_session)):
    db_message_count = session.get(MessageCount, id)
    if not db_message_count:
        raise HTTPException(404, "MessageCount not found")
    return db_message_count

@router.post("/presentations", response_model=PresentationPublic)
def create_presentation(presentation: PresentationCreate, session: Session = Depends(get_db_session)):
    db_presentation = Presentation.model_validate(presentation)
    session.add(db_presentation)
    session.commit()
    session.refresh(db_presentation)
    return db_presentation


@router.get("/presentations", response_model=list[PresentationPublic])
def list_presentations(
    *, 
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()],
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    stmt = select(Presentation)
    if start_date:
        stmt = stmt.where(Presentation.date >= start_date)
    if end_date:
        stmt = stmt.where(Presentation.date <= end_date)
    
    stmt.order_by(col(Presentation.date))
    return session.exec(stmt.offset(pagination.offset).limit(pagination.limit)).all()

@router.get(
    "/presentations/counts", 
    response_model=list[CountTimeMetrics], 
    tags=["dashboard"],
    description="Get the presentation or keynote counts per aggragation level. Querying by year or month drills down in aggregation. Get the keynote counts by changing the presentation_type to keynote (default=presentation)."
)
def get_presentation_counts(
    *, 
    year: int | None = Query(None),
    month: int | None = Query(None),
    session: Session = Depends(get_db_session),
    presentation_type: PresentationType = Query(default=PresentationType.PRESENTATION), 
    pagination: Annotated[PaginationParams, Depends()],
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    if not year:
        level = "year"
    elif year and not month:
        level = "month"
    else:
        level = "day"
    date_col = col(Presentation.date)
    year_col = func.extract("year", date_col).label("year")
    month_col = func.extract("month", date_col).label("month")
    day_col = func.extract("day", date_col).label("day")

    group_cols = [year_col]
    if level in ("month", "day"):
        group_cols.append(month_col)
    if level == "day":
        group_cols.append(day_col)

    stmt = (
        select(*[
            *group_cols, 
            func.count(col(Presentation.id)).label("count")
        ])
        .group_by(*group_cols)
        .where(col(Presentation.type) == presentation_type)
    )
    if year is not None:
        stmt = stmt.where(year_col == year)
    if month is not None:
        stmt = stmt.where(month_col == month)

    if start_date:
        stmt = stmt.where(date_col>= start_date)
    if end_date:
        stmt = stmt.where(date_col <= end_date)

    rows = session.exec(stmt.offset(pagination.offset).limit(pagination.limit)).all()
    return [
        CountTimeMetrics(
            year=int(row.year),
            month=(row.month) if level in ("month", "day") else None,
            day=int(row.day) if level == "day" else None,
            count=row.count
        ) for row in rows
    ]

@router.get("/presentations/{id}", response_model=PresentationPublic)
def get_presentation(id: int, session: Session = Depends(get_db_session)):
    db_presentation = session.get(Presentation, id)
    if not db_presentation:
        raise HTTPException(404, "Presentation not found")
    return db_presentation