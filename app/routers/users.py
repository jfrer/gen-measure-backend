from collections import defaultdict
import datetime
import logging
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, col, exists, func, select

from app.database import get_db_session
from app.enums import DataUsageRequestType
from app.models import DataUsageRequest, DataUsageRequestStatus, User, UserCreate, UserLoginLog, UserLoginLogCreateWithExternalID, UserLoginLogPublic, UserPublic
from app.schemas import LoginCountMetrics, LoginTimeBucket, PaginationParams, ReturningUserMetric, ReturningUserTimeMetrics, ReturningUsersMetricsResponse, UserLoginHistogramResponse

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/users",
    tags=["users"]
)

#user und user logins

@router.get("/", response_model=list[UserPublic])
async def get_users(
    *, 
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()]
):
    stmt = select(User).offset(pagination.offset).limit(pagination.limit)
    db_users = session.exec(stmt).all()
    return db_users

@router.post("/", response_model=UserPublic)
async def create_user(
    *, 
    session: Session = Depends(get_db_session),
    user: UserCreate
):
    db_user = session.exec(select(User).where(User.external_id == user.external_id)).first()
    if db_user:
        raise HTTPException(409, "User already exists")
    db_user = User.model_validate(user)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user

@router.get(
    "/request-counts", 
    response_model=ReturningUsersMetricsResponse,
    tags=["dashboard"],
    description="Return the user count and their lifetime data request count per bucket. Bucket size is determined by query parameters (e.g. year=2025->buckets are months of 2025 that show the amount of users that made their nth lifetime data request in that month)."
)
async def get_user_request_counts(
    *, 
    session: Session = Depends(get_db_session),
    year: int | None = Query(None),
    month: int | None = Query(None),
    request_type: DataUsageRequestType | None = Query(None),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
    
):
    # --- Determine bucket granularity ---
    if not year:
        level = "year"
    elif not month:
        level = "month"
    else:
        level = "day"

    # --- Get earliest feasibility timestamp for each request ---
    feas_start = (
        select(
            DataUsageRequestStatus.request_id,
            DataUsageRequest.applicant_id,
            func.min(DataUsageRequestStatus.timestamp_utc).label("start_time"),
        )
        .join(DataUsageRequest, col(DataUsageRequest.id) == col(DataUsageRequestStatus.request_id))
        .where(DataUsageRequestStatus.type == DataUsageRequestType.FEASABILITY)
        .group_by(col(DataUsageRequestStatus.request_id))
        .subquery()
    )

    # --- Apply only global time filters (not drilldown filters) ---
    stmt = select(*[
        feas_start.c.applicant_id,
        feas_start.c.start_time,
        func.extract("year", feas_start.c.start_time).label("year"),
        func.extract("month", feas_start.c.start_time).label("month"),
        func.extract("day", feas_start.c.start_time).label("day"),
    ])

    if start_date:
        stmt = stmt.where(feas_start.c.start_time >= start_date)
    if end_date:
        stmt = stmt.where(feas_start.c.start_time <= end_date)

    if request_type:
        stmt = stmt.where(
            exists(
                select(1)
                .select_from(DataUsageRequestStatus)
                .where(
                    DataUsageRequestStatus.request_id == feas_start.c.request_id,
                    DataUsageRequestStatus.type == request_type,
                )
            )
        )

    stmt = stmt.order_by(feas_start.c.applicant_id, feas_start.c.start_time)
    rows = session.exec(stmt).all()
    # rows = (applicant_id, start_time, year, month, day)

    # --- Compute lifetime counts ---
    cumulative_counts: dict[int, int] = {}
    buckets: dict[tuple[int, int | None, int | None], dict[int, int]] = {}

    for applicant_id, _, y, m, d in rows:
        y = int(y)
        m = int(m) if level in ("month", "day") else None
        d = int(d) if level == "day" else None
        key = (y, m, d)

        cumulative_counts[applicant_id] = cumulative_counts.get(applicant_id, 0) + 1
        lifetime_count = cumulative_counts[applicant_id]

        if key not in buckets:
            buckets[key] = {}

        buckets[key][lifetime_count] = buckets[key].get(lifetime_count, 0) + 1

    # --- Filter buckets by drilldown selection ---
    filtered_buckets = {
        (y, m, d): hist
        for (y, m, d), hist in buckets.items()
        if (
            (not year or y == year) and
            (not month or m == month)
        )
    }

    # --- Convert to response format ---
    data = [
        ReturningUserTimeMetrics(
            year=y,
            month=m,
            day=d,
            metrics=[
                ReturningUserMetric(lifetime_request_no=req_count, user_count=user_count)
                for req_count, user_count in sorted(hist.items())
            ],
        )
        for (y, m, d), hist in sorted(filtered_buckets.items())
    ]

    return ReturningUsersMetricsResponse(data=data)


@router.get("/external-id/{external_id}", response_model=UserPublic)
async def get_user_by_external_id(
    external_id: str,
    session: Session = Depends(get_db_session)
):
    db_user = session.exec(select(User).where(User.external_id == external_id)).first()
    if not db_user:
        raise HTTPException(404, "User not found")
    return db_user


@router.post("/logs", response_model=UserLoginLogPublic)
async def create_login_log(
    *,
    session: Session = Depends(get_db_session),
    login_log: UserLoginLogCreateWithExternalID
):
    db_user = None
    if login_log.user_id:
        db_user = session.get(User, login_log.user_id)
    elif login_log.external_id:
        db_user = session.exec(
            select(User).where(User.external_id == login_log.external_id)
        ).first()
    else: 
        raise HTTPException(400, "No user id or external user id provided")
    
    if not db_user:
        raise HTTPException(404, "User not found")
    
    db_login_log = session.exec(
        select(UserLoginLog)
        .where(UserLoginLog.user_id == db_user.id)
        .where(UserLoginLog.date == login_log.date)
    ).first()
    
    if db_login_log:
        raise HTTPException(409, "There already exists a login log for this user and day")
    
    extra_data = { "user_id": db_user.id }
    db_login_log = UserLoginLog.model_validate(login_log.model_dump(exclude={"external_id"}), update=extra_data)

    session.add(db_login_log)
    session.commit()
    session.refresh(db_login_log)
    return db_login_log

@router.get(
    "/login-counts", 
    response_model=UserLoginHistogramResponse,
    tags=["dashboard"],
    description="Histogram of user login frequencies per time bucket (year/month/day)."
)
async def get_login_counts(
    *,
    session: Session = Depends(get_db_session),
    year: int | None = Query(None),
    month: int | None = Query(None),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    # Determine grouping level:
    # no year -> bucket by year
    # year only -> bucket by month
    # year + month -> bucket by day
    if year is None:
        level = "year"
    elif month is None:
        level = "month"
    else:
        level = "day"

    # Base: derive year/month/day columns
    date_col = col(UserLoginLog.date)
    year_col = func.extract("year", date_col).label("year")
    month_col = func.extract("month", date_col).label("month")
    day_col = func.extract("day", date_col).label("day")


    group_cols = [UserLoginLog.user_id, year_col]
    if level in ("month", "day"):
        group_cols.append(month_col)
    if level == "day":
        group_cols.append(day_col)
    # Filtering based on drill-down parameters
    stmt = (
        select(*[
            *group_cols,
            func.count(col(UserLoginLog.id)).label("login_count")
        ])
        .group_by(*group_cols)
    )


    if year is not None:
        stmt = stmt.where(year_col == year)
    if month is not None:
        stmt = stmt.where(month_col == month)

    if start_date:
        stmt = stmt.where(date_col >= start_date)
    if end_date:
        stmt = stmt.where(date_col <= end_date)

    rows = session.exec(stmt).all()

    logger.error(rows)

    # rows = [(user_id, login_count, year, month, day), ...]
    buckets: dict[tuple[int, int | None, int | None], dict[int, int]] = {}

    for row in rows:
        y = int(row.year)
        m = int(row.month) if level in ("month", "day") else None
        d = int(row.day) if level == "day" else None
        key = (y, m, d)

        if key not in buckets:
            buckets[key] = defaultdict(int)

        buckets[key][row.login_count] += 1
    logger.error(buckets)
    # Convert to output format
    results = []
    for (y, m, d), histogram in sorted(buckets.items()):
        results.append(
            LoginTimeBucket(
                year=y,
                month=m,
                day=d,
                login_counts=[
                    LoginCountMetrics(count=n, user_count=c)
                    for n, c in sorted(histogram.items())
                ]
            )
        )

    return UserLoginHistogramResponse(data=results)


@router.get("/{user_id}/logs", response_model=list[UserLoginLogPublic])
async def get_login_logs(
    *,
    user_id: int,
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()]
):
    db_user_login_logs = session.exec(
        select(UserLoginLog)
        .where(UserLoginLog.user_id == user_id)
        .order_by(col(UserLoginLog.date).desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    ).all()

    return db_user_login_logs


@router.get("/{id}", response_model=UserPublic)
async def get_user(
    id: int,
    session: Session = Depends(get_db_session)
):
    db_user = session.get(User, id)
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user