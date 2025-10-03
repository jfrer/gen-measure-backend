from typing import Literal, NamedTuple
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement
from sqlmodel import SQLModel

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