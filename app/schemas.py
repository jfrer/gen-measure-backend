from typing import Literal, NamedTuple
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement
from sqlmodel import SQLModel

from app.enums import DataUsageRequestType

class PaginationParams(BaseModel):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=100)


class YearQueryParams(BaseModel):
    min_year: int | None = Field(default=None)
    max_year: int | None = Field(default=None)
    include_missing_year: bool = Field(default=True)

class DomainQueryParamsTopicEndpoints(BaseModel):
    topic_level: Literal["domain", "field", "subfield", "topic"] | None = Field(default=None)
    topic_level_entity_id: int | None = Field(default=None)

class DomainQueryParams(DomainQueryParamsTopicEndpoints):
    missing_topics_only: bool = Field(default=False)

class JoinFuncParams(NamedTuple):
    target: type[SQLModel]
    onclause: ColumnElement[bool]
    outer: bool = False

class TimeMetrics(BaseModel):
    year: int
    month: int | None = None
    day: int | None = None

class DataIntegrationCenterMetrics(BaseModel):
    data_integration_center_id: int
    avg_response_days: float | None
    min_response_days: float | None
    max_response_days: float | None
    response_count: int
    response_approved_count: int

class DataUsageRequestTypeMetrics(BaseModel):
    type: DataUsageRequestType
    data_integration_centers: list[DataIntegrationCenterMetrics]

class DataUsageRequestTimeMetrics(TimeMetrics):
    request_types: list[DataUsageRequestTypeMetrics]

class DataUsageMetricsResponse(BaseModel):
    data: list[DataUsageRequestTimeMetrics]

class ReturningUserMetric(BaseModel):
    lifetime_request_no: int
    user_count: int

class ReturningUserTimeMetrics(TimeMetrics):
    metrics: list[ReturningUserMetric]

class ReturningUsersMetricsResponse(BaseModel):
    data: list[ReturningUserTimeMetrics]

class LoginCountMetrics(BaseModel):
    count: int  # number of logins in the bucket
    user_count: int  # how many users had that many logins

class LoginTimeBucket(TimeMetrics):
    login_counts: list[LoginCountMetrics]

class UserLoginHistogramResponse(BaseModel):
    data: list[LoginTimeBucket]

class CountTimeMetrics(TimeMetrics):
    count: int

class DICAvailabilityMetric(BaseModel):
    data_integration_center_id: int
    percent: float
    
class DICAvailabilityTimeMetrics(TimeMetrics):
    data_integration_centers: list[DICAvailabilityMetric]


class SupportRequestMetrics(BaseModel):
    requests_opened: int = Field(description="Number of requests that were newly opened in that time bucket")
    requests_closed: int = Field(description="Number of requests that were newly closed in that time bucket")
    requests_open: int = Field(description="Total number of open requests at the end of the timeframe of the bucket")
    avg_closing_time_days: float | None = Field(description="Average time in days to close a request in that time bucket")
    avg_first_response_time_days: float | None = Field(description="Average time for first response to a request in that time bucket")
    avg_rating: float | None = Field(description="Average rating (1-5) for requests closed in that time bucket")
    first_responses: int = Field(description="Number of first responses to request in that time bucket. Useful as a weighting key to calculate averages over avg_first_response_time_days")
    closing_events: int = Field(description="Number of request closing events in that time bucket. Unlike requests_closed, this includes requests that were reopened and then closed again. Useful as a weighting key to calculate averages over avg_closing_time_days")

class SupportRequestTimeMetrics(TimeMetrics):
    metrics: SupportRequestMetrics
