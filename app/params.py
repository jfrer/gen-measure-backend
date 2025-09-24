from pydantic import BaseModel, Field

class PaginationParams(BaseModel):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=100)


class YearQueryParams(BaseModel):
    min_year: int | None = Field(default=None)
    max_year: int | None = Field(default=None)
    include_missing_year: bool = Field(default=True)