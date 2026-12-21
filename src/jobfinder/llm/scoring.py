"""Score jobs with the LLM and check its answers against the schema in PRD §9."""

import json
import logging
import re
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from jobfinder.db.models import Confidence, Job, ScoreStatus, SeniorityMatch
from jobfinder.llm.client import LLMClient, LLMJobError
from jobfinder.llm.prompts import SYSTEM_PROMPT, build_job_prompt

log = logging.getLogger(__name__)


class InvalidScoreError(Exception):
    """The LLM's answer was not the JSON we asked for."""


class SalaryEstimate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    min: int | None = Field(default=None, ge=0)
    max: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    confidence: Confidence = Confidence.LOW

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min is larger than max")
        if self.min is None and self.max is None:
            self.confidence = Confidence.LOW
        return self


class ScoreResult(BaseModel):
    """One validated LLM answer. Unknown extra keys are ignored."""

    model_config = ConfigDict(extra="ignore")

    score: int = Field(ge=0, le=100)
    reasons: list[str] = Field(min_length=1)
    red_flags: list[str] = []
    seniority_match: SeniorityMatch
    salary_estimate: SalaryEstimate = SalaryEstimate()


def parse_score(text: str) -> ScoreResult:
    """Parse and validate an LLM answer, allowing it to be wrapped in a ```json fence."""
    fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, flags=re.DOTALL)
    try:
        return ScoreResult.model_validate(json.loads(fenced.group(1) if fenced else text))
    except (ValueError, ValidationError) as error:
        raise InvalidScoreError(str(error)) from error


def score_job(client: LLMClient, cv_text: str, job: Job) -> ScoreResult | None:
    """Score one job, asking twice if the first answer is invalid.

    Returns None if the job can't be scored. LLMSetupError and LLMTemporaryError are raised
    for the caller, because they affect every job, not just this one.
    """
    prompt = build_job_prompt(cv_text, job)
    for attempt in (1, 2):
        try:
            return parse_score(client.complete(SYSTEM_PROMPT, prompt))
        except InvalidScoreError as error:
            log.warning("Invalid LLM answer for job %s (attempt %d): %s", job.id, attempt, error)
        except LLMJobError as error:
            log.warning("LLM can't score job %s: %s", job.id, error)
            return None
    return None


def apply_score(job: Job, result: ScoreResult | None, model: str) -> None:
    """Store a score on the job, or mark it score_failed if there is none."""
    job.llm_model = model
    if result is None:
        job.score_status = ScoreStatus.FAILED
        return
    estimate = result.salary_estimate
    job.score_status = ScoreStatus.SCORED
    job.score = result.score
    job.score_reasons = result.reasons
    job.red_flags = result.red_flags
    job.seniority_match = result.seniority_match
    job.salary_estimate_min = estimate.min
    job.salary_estimate_max = estimate.max
    job.salary_estimate_currency = estimate.currency
    job.salary_estimate_confidence = estimate.confidence
