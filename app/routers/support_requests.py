import datetime
import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, not_
from sqlmodel import Session, col, func, select, true

from app.database import get_db_session
from app.models import SupportRequest, SupportRequestCreate, SupportRequestFeedback, SupportRequestFeedbackCreate, SupportRequestFeedbackPublic, SupportRequestPublic, SupportRequestStatus, SupportRequestStatusCreate, SupportRequestStatusPublic
from app.schemas import SupportRequestMetrics, SupportRequestTimeMetrics
from app.services.helper import filter_by_latest_status_is_closing


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/support-requests",
    tags=["support-requests"]
)

@router.get("/requests", response_model=list[SupportRequestPublic])
async def get_requests(
    *, 
    session: Session = Depends(get_db_session),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None),
    is_closed: bool | None = Query(None, description="If true get only closed requests, if false only open requests.")
):
    stmt = select(SupportRequest)

    if start_date:
        stmt = stmt.where(SupportRequest.timestamp_utc >= start_date)
    if end_date:
        stmt = stmt.where(SupportRequest.timestamp_utc <= end_date)

    stmt = filter_by_latest_status_is_closing(stmt, is_closed)


    return session.exec(stmt).all()

@router.post("/requests", response_model=SupportRequestPublic)
async def create_request(
    *,
    session: Session = Depends(get_db_session),
    request: SupportRequestCreate
):
    db_request = session.exec(select(SupportRequest).where(SupportRequest.external_id == request.external_id)).first()
    if db_request:
        raise HTTPException(409, "Support Request already exists")
    db_request = SupportRequest.model_validate(request)

    session.add(db_request)
    session.commit()
    session.refresh(db_request)
    return db_request

@router.get("/requests/stats", response_model=list[SupportRequestTimeMetrics], description="Get the support request stats in a drillable way. All time filters refer to the date the opening, first response and closing (whatever makes sense in each context) of a request has happened.", tags=["dashboard"])
async def get_request_stats(
    *,
    session: Session = Depends(get_db_session),
    year: int | None = Query(None, description="Drill down by year -> get data monthly data for that year"),
    month: int | None = Query(None, description="Drill down by month -> get daily data for that month, only takes effect if a year is provided"),
    start_date: datetime.date | None = Query(None, description="Optional start date filter, ignored if outside of the drill down timeframe"),
    end_date: datetime.date | None = Query(None, description="Optional end date filter, ignored if outside of the drill down timeframe"),
):

    user_start = datetime.datetime.combine(start_date, datetime.datetime.min.time()) if start_date else None
    user_end = datetime.datetime.combine(end_date, datetime.datetime.max.time()) if end_date else None

    # Drilldown period
    drill_start, drill_end = None, None
    if year:
        if month:
            drill_start = datetime.datetime(year, month, 1)
            drill_end = (datetime.datetime(year + (month == 12), (month % 12) + 1, 1) - datetime.timedelta(seconds=1)
                         if month != 12 else datetime.datetime(year, 12, 31, 23, 59, 59))
        else:
            drill_start = datetime.datetime(year, 1, 1)
            drill_end = datetime.datetime(year, 12, 31, 23, 59, 59)

    global_start = max(filter(None, [user_start, drill_start]), default=None)
    global_end = min(filter(None, [user_end, drill_end]), default=None)

    def within_bounds(col_expr):
        clauses: list = []
        if global_start:
            clauses.append(col_expr >= global_start)
        if global_end:
            clauses.append(col_expr <= global_end)
        return and_(*clauses) if clauses else true()

    # --- Generate continuous buckets ----------------------------------------
    timeframe_points: list[tuple[datetime.datetime, datetime.datetime, int, int | None, int | None]] = []

    if year and month:
        # daily buckets
        start_dt = datetime.datetime(year, month, 1)
        last_day = (datetime.datetime(year, month + 1, 1) - datetime.timedelta(days=1)).day if month != 12 else 31
        for d in range(1, last_day + 1):
            bucket_start = datetime.datetime(year, month, d)
            bucket_end = bucket_start.replace(hour=23, minute=59, second=59)
            timeframe_points.append((bucket_start, bucket_end, year, month, d))
    elif year:
        # monthly buckets
        for m in range(1, 13):
            bucket_start = datetime.datetime(year, m, 1)
            bucket_end = datetime.datetime(year, m + 1, 1) - datetime.timedelta(seconds=1) if m != 12 else datetime.datetime(year, 12, 31, 23, 59, 59)
            timeframe_points.append((bucket_start, bucket_end, year, m, None))
    else:
        # yearly buckets
        # compute min/max year from database if user did not provide year
        year_min_max = session.exec(
            select(func.min(func.extract("year", col(SupportRequest.timestamp_utc))),
                   func.max(func.extract("year", col(SupportRequest.timestamp_utc))))
            .where(within_bounds(col(SupportRequest.timestamp_utc)))
        ).one()
        if not year_min_max:
            return []
        year_min, year_max = int(year_min_max[0]), int(year_min_max[1])
        for y in range(year_min, year_max + 1):
            bucket_start = datetime.datetime(y, 1, 1)
            bucket_end = datetime.datetime(y, 12, 31, 23, 59, 59)
            timeframe_points.append((bucket_start, bucket_end, y, None, None))

    results: list["SupportRequestTimeMetrics"] = []

    for start_dt, end_dt, y, m, d in timeframe_points:

        # --- Requests opened
        requests_opened = session.exec(
            select(func.count(col(SupportRequest.id)))
            .where(
                and_(
                    col(SupportRequest.timestamp_utc).between(start_dt, end_dt),
                    within_bounds(col(SupportRequest.timestamp_utc))
                )
            )
        ).one() or 0

        # --- Requests closed
        closed_ids_subq = (
            select(SupportRequestStatus.support_request_id)
            .where(
                and_(
                    col(SupportRequestStatus.is_closing).is_(True),
                    col(SupportRequestStatus.timestamp_utc).between(start_dt, end_dt),
                    within_bounds(col(SupportRequestStatus.timestamp_utc))
                )
            )
            .distinct()
            .subquery()
        )
        requests_closed = int(session.exec(select(func.count()).select_from(closed_ids_subq)).one() or 0)

        # --- Avg closing time
        closing_avg_row = session.exec(
            select(func.avg(
                func.julianday(col(SupportRequestStatus.timestamp_utc)) -
                func.julianday(col(SupportRequest.timestamp_utc))
            ))
            .join(SupportRequest, col(SupportRequest.id) == SupportRequestStatus.support_request_id)
            .where(
                and_(
                    col(SupportRequestStatus.is_closing).is_(True),
                    col(SupportRequestStatus.timestamp_utc).between(start_dt, end_dt),
                    within_bounds(col(SupportRequestStatus.timestamp_utc))
                )
            )
        ).one()
        avg_closing_days = float(closing_avg_row or 0.0)

        # --- Avg first response time
        first_resp_subq = (
            select(
                col(SupportRequestStatus.support_request_id).label("rq_id"),
                func.min(SupportRequestStatus.timestamp_utc).label("first_response_ts")
            )
            .group_by(col(SupportRequestStatus.support_request_id))
            .subquery()
        )
        first_resp_row = session.exec(
            select(func.avg(
                func.julianday(first_resp_subq.c.first_response_ts) -
                func.julianday(col(SupportRequest.timestamp_utc))
            ))
            .select_from(first_resp_subq)
            .join(SupportRequest, col(SupportRequest.id) == first_resp_subq.c.rq_id)
            .where(
                and_(
                    first_resp_subq.c.first_response_ts.between(start_dt, end_dt),
                    within_bounds(first_resp_subq.c.first_response_ts)
                )
            )
        ).one()
        avg_first_response_days = float(first_resp_row or 0.0)

        # --- Requests open at end of bucket
        closed_on_or_before_subq = (
            select(SupportRequestStatus.support_request_id)
            .where(
                and_(
                    col(SupportRequestStatus.is_closing).is_(True),
                    col(SupportRequestStatus.timestamp_utc) <= end_dt
                )
            )
            .distinct()
            .subquery()
        )
        open_count_row = session.exec(
            select(func.count(col(SupportRequest.id)))
            .where(
                and_(
                    col(SupportRequest.timestamp_utc) <= end_dt,
                    ~col(SupportRequest.id).in_(select(closed_on_or_before_subq.c.support_request_id)),
                    within_bounds(col(SupportRequest.timestamp_utc))
                )
            )
        ).one()
        requests_open = int(open_count_row or 0)

        avg_rating_row = session.exec(
            select(func.avg(col(SupportRequestFeedback.rating)))
            .join(SupportRequestStatus, col(SupportRequestStatus.support_request_id) == SupportRequestFeedback.support_request_id)
            .where(
                and_(
                    within_bounds(col(SupportRequestStatus.timestamp_utc)),
                    col(SupportRequestStatus.timestamp_utc).between(start_dt, end_dt),
                    col(SupportRequestStatus.is_closing) == True,
                )
            )
        ).one()
        avg_rating = float(avg_rating_row or 0.0)

        results.append(
            SupportRequestTimeMetrics(
                year=y,
                month=m,
                day=d,
                metrics=SupportRequestMetrics(
                    requests_opened=int(requests_opened),
                    requests_closed=int(requests_closed),
                    requests_open=int(requests_open),
                    avg_closing_time_days=round(avg_closing_days, 3) if closing_avg_row is not None else None,
                    avg_first_response_time_days=round(avg_first_response_days, 3) if first_resp_row is not None else None,
                    avg_rating=round(avg_rating, 3) if avg_rating > 0 else None,
                )
            )
        )

    return results



@router.get("/statuses", response_model=list[SupportRequestStatusPublic])
async def get_request_statuses(
    *, 
    session: Session = Depends(get_db_session),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    stmt = select(SupportRequestStatus)

    if start_date:
        stmt = stmt.where(SupportRequestStatus.timestamp_utc >= start_date)
    if end_date:
        stmt = stmt.where(SupportRequestStatus.timestamp_utc <= end_date)

    return session.exec(stmt).all()

@router.post("/statuses", response_model=SupportRequestStatusPublic)
async def create_request_status(
    *,
    session: Session = Depends(get_db_session),
    status: SupportRequestStatusCreate
):
    db_support_request = session.get(SupportRequest, status.support_request_id)
    if not db_support_request:
        raise HTTPException(404, "Support request not found")
    
    db_status = SupportRequestStatus.model_validate(status)

    session.add(db_status)
    session.commit()
    session.refresh(db_status)
    return db_status


@router.get("/feedbacks", response_model=list[SupportRequestFeedbackPublic])
async def get_request_feedbacks(
    *, 
    session: Session = Depends(get_db_session),
    start_date: datetime.date | None = Query(None, description="Select only feedbacks of support requests closed after or at this date"),
    end_date: datetime.date | None = Query(None, description="Select only feedbacks of support requests closed before or at this date")
):
    stmt = select(SupportRequestFeedback)

    #TODO: use date of latest status or if none then request date
    if start_date or end_date:
        stmt = stmt.join(SupportRequest, col(SupportRequest.id) == SupportRequestFeedback.support_request_id)
    if start_date:
        stmt = stmt.where(SupportRequest.timestamp_utc >= start_date)
    if end_date:
        stmt = stmt.where(SupportRequest.timestamp_utc <= end_date)

    return session.exec(stmt).all()


@router.post("/feedbacks", response_model=SupportRequestFeedbackPublic)
async def create_request_feedback(
    *,
    session: Session = Depends(get_db_session),
    feedback: SupportRequestFeedbackCreate
):
    db_support_request = session.get(SupportRequest, feedback.support_request_id)
    if not db_support_request:
        raise HTTPException(404, "Support request not found")

    db_feedback = SupportRequestFeedback.model_validate(feedback)

    if not feedback.rating in range(1, 6):
        raise HTTPException(422, "Rating needs to be an integer in range [1, 5]")

    session.add(db_feedback)
    session.commit()
    session.refresh(db_feedback)
    return db_feedback