import calendar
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

    # ------------------------------------------------------------------ #
    # Time bounds setup
    # ------------------------------------------------------------------ #
    user_start = datetime.datetime.combine(start_date, datetime.time.min) if start_date else None
    user_end = datetime.datetime.combine(end_date, datetime.time.max) if end_date else None

    if year and month:
        drill_start = datetime.datetime(year, month, 1)
        last_day = calendar.monthrange(year, month)[1]
        drill_end = datetime.datetime(year, month, last_day, 23, 59, 59)
    elif year:
        drill_start = datetime.datetime(year, 1, 1)
        drill_end = datetime.datetime(year, 12, 31, 23, 59, 59)
    else:
        drill_start = drill_end = None

    global_start = max(filter(None, [user_start, drill_start]), default=None)
    global_end = min(filter(None, [user_end, drill_end]), default=None)

    def within_bounds(col_expr):
        clauses = []
        if global_start:
            clauses.append(col_expr >= global_start)
        if global_end:
            clauses.append(col_expr <= global_end)
        return and_(*clauses) if clauses else true()

    # ------------------------------------------------------------------ #
    # Grouping level and strftime pattern
    # ------------------------------------------------------------------ #
    if year and month:
        strftime_mask = "%Y-%m-%d"
    elif year:
        strftime_mask = "%Y-%m"
    else:
        strftime_mask = "%Y"

    grp_label = func.strftime(strftime_mask, col(SupportRequest.timestamp_utc)).label("bucket")

    # ------------------------------------------------------------------ #
    # Requests opened
    # ------------------------------------------------------------------ #
    opened_q = (
        select(grp_label, func.count(col(SupportRequest.id)).label("opened"))
        .where(within_bounds(col(SupportRequest.timestamp_utc)))
        .group_by(grp_label)
    )
    opened_map = dict(session.exec(opened_q).all())

    # ------------------------------------------------------------------ #
    # Closing stats
    # ------------------------------------------------------------------ #
    close_join_q = (
        select(
            func.strftime(strftime_mask, col(SupportRequestStatus.timestamp_utc)).label("bucket"),
            func.count(func.distinct(col(SupportRequestStatus.support_request_id))).label("closed"),
            func.count(col(SupportRequestStatus.support_request_id)).label("closing_events"),
            func.avg(
                func.julianday(col(SupportRequestStatus.timestamp_utc))
                - func.julianday(col(SupportRequest.timestamp_utc))
            ).label("avg_close_days"),
        )
        .join(SupportRequest, col(SupportRequest.id) == col(SupportRequestStatus.support_request_id))
        .where(
            and_(
                col(SupportRequestStatus.is_closing).is_(True),
                col(SupportRequestStatus.timestamp_utc) <= (global_end or datetime.datetime.max),
                # allow closings for requests opened earlier than window
                (global_start is None) or (col(SupportRequestStatus.timestamp_utc) >= global_start), # type: ignore
            )
        )
        .group_by("bucket")
    )
    closed_map = {r.bucket: (r.closed, r.closing_events, r.avg_close_days) for r in session.exec(close_join_q)} # type: ignore

    # ------------------------------------------------------------------ #
    # First response stats
    # ------------------------------------------------------------------ #
    first_resp_subq = (
        select(
            col(SupportRequestStatus.support_request_id).label("rq_id"),
            func.min(col(SupportRequestStatus.timestamp_utc)).label("first_resp_ts"),
        )
        .group_by(col(SupportRequestStatus.support_request_id))
        .subquery()
    )

    first_resp_q = (
        select(
            func.strftime(strftime_mask, first_resp_subq.c.first_resp_ts).label("bucket"),
            func.count(first_resp_subq.c.rq_id).label("first_response_count"),  # NEW
            func.avg(
                func.julianday(first_resp_subq.c.first_resp_ts)
                - func.julianday(col(SupportRequest.timestamp_utc))
            ).label("avg_first_days"),
        )
        .join(SupportRequest, col(SupportRequest.id) == first_resp_subq.c.rq_id)
        .where(
            and_(
                first_resp_subq.c.first_resp_ts <= (global_end or datetime.datetime.max),
                (global_start is None) or (first_resp_subq.c.first_resp_ts >= global_start), # type: ignore
            )
        )
        .group_by("bucket")
    )
    
    # map: bucket -> (count, avg_days)
    first_resp_map = {r.bucket: (int(r.first_response_count), r.avg_first_days) for r in session.exec(first_resp_q)} # type: ignore


    # ------------------------------------------------------------------ #
    # Average rating
    # ------------------------------------------------------------------ #
    rating_q = (
        select(
            func.strftime(strftime_mask, col(SupportRequestStatus.timestamp_utc)).label("bucket"),
            func.avg(col(SupportRequestFeedback.rating)).label("avg_rating"),
        )
        .join(
            SupportRequestStatus,
            col(SupportRequestStatus.support_request_id)
            == col(SupportRequestFeedback.support_request_id),
        )
        .where(
            and_(
                col(SupportRequestStatus.is_closing).is_(True),
                within_bounds(col(SupportRequestStatus.timestamp_utc)),
            )
        )
        .group_by("bucket")
    )
    rating_map = dict(session.exec(rating_q).all())

    # ------------------------------------------------------------------ #
    # Buckets & open-request computation
    # ------------------------------------------------------------------ #
    buckets = []
    bucket_starts = []
    bucket_ends = []

    if year and month:
        for d in range(1, calendar.monthrange(year, month)[1] + 1):
            start = datetime.datetime(year, month, d)
            end = start.replace(hour=23, minute=59, second=59)
            key = f"{year:04d}-{month:02d}-{d:02d}"
            buckets.append((key, start, end, year, month, d))
            bucket_starts.append(start)
            bucket_ends.append(end)
    elif year:
        for m in range(1, 13):
            start = datetime.datetime(year, m, 1)
            last = calendar.monthrange(year, m)[1]
            end = datetime.datetime(year, m, last, 23, 59, 59)
            key = f"{year:04d}-{m:02d}"
            buckets.append((key, start, end, year, m, None))
            bucket_starts.append(start)
            bucket_ends.append(end)
    else:
        yr_min, yr_max = session.exec(
            select(
                func.min(func.strftime("%Y", col(SupportRequest.timestamp_utc))),
                func.max(func.strftime("%Y", col(SupportRequest.timestamp_utc))),
            ).where(within_bounds(col(SupportRequest.timestamp_utc)))
        ).one()
        if not yr_min:
            return []
        for y in range(int(yr_min), int(yr_max) + 1):
            start = datetime.datetime(y, 1, 1)
            end = datetime.datetime(y, 12, 31, 23, 59, 59)
            key = f"{y:04d}"
            buckets.append((key, start, end, y, None, None))
            bucket_starts.append(start)
            bucket_ends.append(end)

    overall_earliest_start = min(bucket_starts)
    overall_latest_end = max(bucket_ends)

    close_time_subq = (
        select(
            col(SupportRequestStatus.support_request_id).label("rq_id"),
            func.min(col(SupportRequestStatus.timestamp_utc))
            .filter(col(SupportRequestStatus.is_closing))
            .label("closed_at"),
        )
        .group_by(col(SupportRequestStatus.support_request_id))
        .subquery()
    )

    reqs = session.exec(
        select(
            col(SupportRequest.id),
            col(SupportRequest.timestamp_utc).label("opened_at"),
            close_time_subq.c.closed_at,
        )
        .join(close_time_subq, close_time_subq.c.rq_id == col(SupportRequest.id), isouter=True)
        .where(
            and_(
                col(SupportRequest.timestamp_utc) <= overall_latest_end,
                (close_time_subq.c.closed_at.is_(None))
                | (close_time_subq.c.closed_at >= overall_earliest_start),
            )
        )
    ).all()

    open_map = {}
    for bucket, start, end, *_ in buckets:
        open_count = sum(
            1
            for r in reqs
            if r.opened_at <= end and (r.closed_at is None or r.closed_at > end) # type: ignore
        )
        open_map[bucket] = open_count

    # ------------------------------------------------------------------ #
    # Assemble results
    # ------------------------------------------------------------------ #
    results: list[SupportRequestTimeMetrics] = []
    for bucket, _, _, y, m, d in buckets:
        opened = int(opened_map.get(bucket, 0))
        closed, closing_events, avg_close = closed_map.get(bucket, (0, 0, None))
        first_count, first_days = first_resp_map.get(bucket, (0, None))  # NEW
        rating = rating_map.get(bucket)
        open_count = open_map.get(bucket, 0)

        results.append(
            SupportRequestTimeMetrics(
                year=y,
                month=m,
                day=d,
                metrics=SupportRequestMetrics(
                    requests_opened=opened,
                    requests_closed=closed,
                    requests_open=open_count,
                    avg_closing_time_days=round(avg_close, 3) if avg_close is not None else None,
                    avg_first_response_time_days=round(first_days, 3) if first_days is not None else None,
                    avg_rating=round(rating, 3) if rating is not None else None,
                    first_responses=first_count,
                    closing_events=closing_events,
                ),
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