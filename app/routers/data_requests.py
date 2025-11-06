import datetime
import logging
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, case, col, func, select, true

from app.database import get_db_session
from app.enums import DataUsageRequestType
from app.models import DataIntegrationCenter, DataUsageRequest, DataUsageRequestCreate, DataUsageRequestPublic, DataUsageRequestPublicWithStatuses, DataUsageRequestStatus, DataUsageRequestStatusCreate, DataUsageRequestStatusPublic, DataUsageResponse, DataUsageResponseCreate, DataUsageResponsePublic, NUMPartner, Project, User
from app.schemas import CountTimeMetrics, DataUsageMetricsResponse, PaginationParams
from app.services.helper import nest_data_usage_request_metrics

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/data-requests",
)

requests_router = APIRouter(
    prefix="/requests",
    tags=["data-requests"]
)

deposits_router = APIRouter(
    prefix="/deposits",
    tags=["data-deposits"]
)

@requests_router.get("/", response_model=list[DataUsageRequestPublic])
async def get_data_usage_requests(
    *, 
    session: Session = Depends(get_db_session), 
    pagination: Annotated[PaginationParams, Depends()]
):
    stmt = select(DataUsageRequest).offset(pagination.offset).limit(pagination.limit)
    db_requests = session.exec(stmt).all()
    return db_requests

@requests_router.post("/", response_model=DataUsageRequestPublic)
async def create_data_usage_request(
    *, 
    session: Session = Depends(get_db_session), 
    data_usage_request: DataUsageRequestCreate
):
    stmt = select(DataUsageRequest).where(DataUsageRequest.external_request_id == data_usage_request.external_request_id)
    db_request = session.exec(stmt).first()
    if db_request:
        raise HTTPException(409, "Data usage request already exists")
    
    db_applicant = session.get(User, data_usage_request.applicant_id)
    if not db_applicant:
        raise HTTPException(404, "Applicant user not found")
    
    if data_usage_request.project_id:
        db_project = session.get(Project, data_usage_request.project_id)
        if not db_project:
            raise HTTPException(404, "Project not found")
    
    db_request = DataUsageRequest.model_validate(data_usage_request)
    session.add(db_request)
    session.commit()
    session.refresh(db_request)
    return db_request
    
@requests_router.get(
    "/stats", 
    response_model=DataUsageMetricsResponse,
    tags=["dashboard"],
    description="Get the duration and response counts for each phase of a request. Values are aggregated and can be drilled-down by timeframes (year, month, day or time ranges), request type and by data integration center."
)
async def get_data_usage_requests_stats(
    *,
    year: int | None = Query(None),
    month: int | None = Query(None),
    request_type: DataUsageRequestType | None = Query(None),
    data_integration_center_id: int | None = Query(None),
    start_date: datetime.datetime | None = Query(None),
    end_date: datetime.datetime | None = Query(None),
    session: Session = Depends(get_db_session),
):
    if not year:
        level = "year"
    elif year and not month:
        level = "month"
    else:
        level = "day"

    date_col = col(DataUsageResponse.timestamp_utc)
    year_col = func.extract("year", date_col).label("year")
    month_col = func.extract("month", date_col).label("month")
    day_col = func.extract("day", date_col).label("day")
   
    #select
    stmt = (
        select(*[
            year_col,
            month_col,
            day_col,
            col(DataUsageRequestStatus.type).label("request_type"),
            col(DataUsageResponse.data_integration_center_id).label("data_integration_center_id"),
            func.avg(func.julianday(DataUsageResponse.timestamp_utc) - func.julianday(DataUsageRequestStatus.timestamp_utc)).label("avg_response_days"),
            func.min(func.julianday(DataUsageResponse.timestamp_utc) - func.julianday(DataUsageRequestStatus.timestamp_utc)).label("min_response_days"),
            func.max(func.julianday(DataUsageResponse.timestamp_utc) - func.julianday(DataUsageRequestStatus.timestamp_utc)).label("max_response_days"),
            func.count(col(DataUsageResponse.id)).label("response_count"),
            func.sum(case((DataUsageResponse.approved == True, 1), else_=0)).label("response_approved_count"),
        ])
        .join(DataUsageRequestStatus, DataUsageRequestStatus.id == DataUsageResponse.request_status_id)
        .join(DataUsageRequest, DataUsageRequest.id == DataUsageRequestStatus.request_id)
    )
    
    #filter
    if year:
        stmt = stmt.where(year_col == year)
    if month:
        stmt = stmt.where(month_col == month)
    if request_type:
        stmt = stmt.where(DataUsageRequestStatus.type == request_type)
    if data_integration_center_id:
        stmt = stmt.where(DataUsageResponse.data_integration_center_id == data_integration_center_id)
    if start_date:
        stmt = stmt.where(DataUsageResponse.timestamp_utc >= start_date)
    if end_date:
        stmt = stmt.where(DataUsageResponse.timestamp_utc <= end_date)

    #grouping
    group_fields = [DataUsageRequestStatus.type, DataUsageResponse.data_integration_center_id]
    order_cols = []
    if level == "year":
        group_fields.append(year_col)
        order_cols.append(year_col)
    elif level == "month":
        group_fields.extend([
            year_col,
            month_col
        ])
        order_cols.append(month_col)
    else:
        group_fields.extend([
            year_col,
            month_col,
            day_col
        ])
        order_cols.append(day_col)
    stmt = stmt.group_by(*group_fields)
    stmt = stmt.order_by(*order_cols)

    results = session.exec(stmt).all()

    return nest_data_usage_request_metrics(results, level)

@requests_router.get("/request-counts", response_model=list[CountTimeMetrics], tags=["dashboard"])
async def get_data_request_counts(
    *, 
    session: Session = Depends(get_db_session),
    year: int | None = Query(None),
    month: int | None = Query(None),
    request_type: DataUsageRequestType = Query(default=DataUsageRequestType.FEASABILITY),
    approved: bool | None = Query(default=None),
    start_date: datetime.datetime | None = Query(None),
    end_date: datetime.datetime | None = Query(None),
):
    if not year:
        level = "year"
    elif year and not month:
        level = "month"
    else:
        level = "day"
    date_col = col(DataUsageRequestStatus.timestamp_utc)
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
            func.count(func.distinct(col(DataUsageRequest.id))).label("count")
        ])
        .where(DataUsageRequestStatus.type == request_type)
        .join(DataUsageRequestStatus, DataUsageRequestStatus.request_id == DataUsageRequest.id)
        .group_by(*group_cols)
    )
    if approved is not None:
        stmt = stmt.outerjoin(DataUsageResponse, DataUsageResponse.request_status_id == DataUsageRequestStatus.id)
        approved_counts = func.count(func.distinct(case((DataUsageResponse.approved == True, DataUsageResponse.id), else_=None)))
        if approved:
            stmt = stmt.having(approved_counts > 0)
        else:
            stmt = stmt.having(approved_counts == 0)

    if year is not None:
        stmt = stmt.where(year_col == year)
    if month is not None:
        stmt = stmt.where(month_col == month)

    if start_date:
        stmt = stmt.where(date_col >= start_date)
    if end_date:
        stmt = stmt.where(date_col <= end_date)
    
    rows = session.exec(stmt).all()

    return [
        CountTimeMetrics(
            year=int(row.year),
            month=(row.month) if level in ("month", "day") else None,
            day=int(row.day) if level == "day" else None,
            count=row.count
        ) for row in rows
    ]

@requests_router.get("/responses", response_model=list[DataUsageResponsePublic])
async def get_data_usage_responses(
    *, 
    session: Session = Depends(get_db_session), 
    pagination: Annotated[PaginationParams, Depends()],
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None),
):
    stmt = select(DataUsageResponse).offset(pagination.offset).limit(pagination.limit)

    if start_date:
        stmt = stmt.where(DataUsageResponse.timestamp_utc >= start_date)
    if end_date:
        stmt = stmt.where(DataUsageResponse.timestamp_utc <= end_date)
    
    db_responses = session.exec(stmt).all()
    return db_responses


@requests_router.get("/{id}", response_model=DataUsageRequestPublicWithStatuses)
async def get_data_usage_request(id: int, session: Session = Depends(get_db_session)):
    db_request = session.get(DataUsageRequest, id)
    if not db_request:
        raise HTTPException(404, "Data usage request not found")
    return db_request

@requests_router.post("/status", response_model=DataUsageRequestStatusPublic)
async def add_data_usage_request_status(
    *,
    session: Session = Depends(get_db_session),
    request_status: DataUsageRequestStatusCreate
):
    db_request = session.get(DataUsageRequest, request_status.request_id)
    if not db_request:
        raise HTTPException(404, "Data usage request not found")
    db_request_status = DataUsageRequestStatus.model_validate(request_status)
    session.add(db_request_status)
    session.commit()
    session.refresh(db_request_status)
    return db_request_status

@requests_router.post("/response", response_model=DataUsageResponsePublic)
async def add_data_usage_request_response(
    *,
    session: Session = Depends(get_db_session),
    response: DataUsageResponseCreate
):
    db_request_status = session.get(DataUsageRequestStatus, response.request_status_id)
    if not db_request_status:
        raise HTTPException(404, "Data usage request status not found")
    
    if response.data_integration_center_id:
        db_data_integration_center = session.get(DataIntegrationCenter, response.data_integration_center_id)
        if not db_data_integration_center:
            raise HTTPException(404, "Data-Integration-Center not found")
    
    db_response = session.exec(
        select(DataUsageResponse)
        .where(DataUsageResponse.request_status_id == response.request_status_id)
        .where(DataUsageResponse.data_integration_center_id == response.data_integration_center_id)
    ).first()
    if db_response:
        raise HTTPException(409, "There already exists a response for this status and data integration center")

    db_response = DataUsageResponse.model_validate(response)
    session.add(db_response)
    session.commit()
    session.refresh(db_response)
    return db_response

@deposits_router.get("/")
async def get_data_deposit_requests():
    pass

@deposits_router.post("/")
async def create_data_deposit_request():
    pass

@deposits_router.get("/stats")
async def get_data_deposit_stats():
    pass

@deposits_router.get("/{id}")
async def get_data_deposit_request():
    pass

@deposits_router.post("/{request_id}/status")
async def add_data_deposit_request_status():
    pass

