"""Database tables, and the RawJob shape that every source must produce."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict
from pydantic import Field as PydanticField
from sqlalchemy import JSON, DateTime
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel

from jobfinder.config import JobType


class JobStatus(StrEnum):
    """What the user did with a job, or EXPIRED if the posting disappeared."""

    NEW = "new"
    SAVED = "saved"
    APPLIED = "applied"
    HIDDEN = "hidden"
    EXPIRED = "expired"


class ScoreStatus(StrEnum):
    """Kept apart from JobStatus, so a failed score can't overwrite "saved" or "applied"."""

    PENDING = "pending"
    SCORED = "scored"
    FAILED = "score_failed"


class SeniorityMatch(StrEnum):
    UNDER = "under"
    MATCH = "match"
    OVER = "over"


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class UTCDateTime(TypeDecorator[datetime]):
    """Store times as UTC. SQLite drops time zones, so 08:00 WIB would come back as 08:00 UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("datetime needs a time zone, e.g. datetime.now(UTC)")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class RawJob(BaseModel):
    """One listing as fetched from a source, before it is saved."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source: str = PydanticField(min_length=1)
    url: str = PydanticField(min_length=1)
    title: str = PydanticField(min_length=1)
    company: str = PydanticField(min_length=1)
    location: str = ""
    job_type: JobType | None = None
    description_snippet: str = ""
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    posted_at: AwareDatetime | None = None


class Job(SQLModel, table=True):
    """A saved listing (PRD §9)."""

    id: int | None = Field(default=None, primary_key=True)
    dedup_hash: str = Field(unique=True, index=True)

    source: str
    url: str
    title: str
    company: str
    location: str
    job_type: str | None = None
    description_snippet: str = ""
    salary_min: int | None = None  # posted salary only, never an estimate
    salary_max: int | None = None
    salary_currency: str | None = None

    posted_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    first_seen: datetime = Field(sa_type=UTCDateTime)
    last_seen: datetime = Field(sa_type=UTCDateTime)
    status: JobStatus = JobStatus.NEW

    score_status: ScoreStatus = ScoreStatus.PENDING
    score: int | None = None
    score_reasons: list[str] = Field(default_factory=list, sa_type=JSON)
    red_flags: list[str] = Field(default_factory=list, sa_type=JSON)
    seniority_match: SeniorityMatch | None = None
    salary_estimate_min: int | None = None  # LLM guess: always label it "estimate"
    salary_estimate_max: int | None = None
    salary_estimate_currency: str | None = None
    salary_estimate_confidence: Confidence | None = None
    llm_model: str | None = None
