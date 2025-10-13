import datetime
from typing import Literal, get_args
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.database import get_db_session
from app.enums import DataUsageRequestType, get_enum_values
from app.schemas import DataUsageMetricsResponse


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

@requests_router.get("/")
async def get_data_usage_requests():
    pass

@requests_router.post("/")
async def create_data_usage_request():
    pass

@requests_router.get("/stats", response_model=DataUsageMetricsResponse, description="Get the duration for each phase of a request. Values are aggregated and can be drilled-down by timeframes (year, month, day or time ranges), request type and by num partner.")
async def get_data_usage_requests_stats(
    *,
    year: int | None = Query(None),
    month: int | None = Query(None),
    request_type: DataUsageRequestType | None = Query(None),
    num_partner_id: int | None = Query(None),
    start_date: datetime.datetime | None = Query(None),
    end_date: datetime.datetime | None = Query(None),
    session: Session = Depends(get_db_session),
):
    pass

@requests_router.get("/{id}")
async def get_data_usage_request():
    pass

@requests_router.post("/{request_id}/status")
async def add_data_usage_request_status():
    pass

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

