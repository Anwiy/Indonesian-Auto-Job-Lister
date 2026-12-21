"""One run: fetch → prefilter → save → expire → score."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session, col, func, select

from jobfinder.config import AppConfig
from jobfinder.db.models import Job, JobStatus, ScoreStatus
from jobfinder.db.repo import expire_jobs, save_jobs
from jobfinder.llm.client import LLMClient, LLMTemporaryError
from jobfinder.llm.scoring import apply_score, score_job
from jobfinder.prefilter import passes_prefilter
from jobfinder.sources.base import BaseSource, SearchQuery

SCORABLE = (JobStatus.NEW, JobStatus.SAVED, JobStatus.APPLIED)

log = logging.getLogger(__name__)


@dataclass
class RunReport:
    fetched: int = 0
    kept: int = 0
    new: int = 0
    expired: int = 0
    scored: int = 0
    failed: int = 0
    waiting: int = 0
    stopped: str | None = None


def run_pipeline(
    session: Session,
    config: AppConfig,
    sources: Sequence[BaseSource],
    llm: LLMClient,
    cv_text: str,
    now: datetime,
) -> RunReport:
    """Run every step once. LLMSetupError is raised to the caller; jobs scored so far are kept."""
    report = RunReport()
    prefs = config.preferences
    query = SearchQuery(roles=tuple(prefs.roles), locations=tuple(prefs.locations))
    for source in sources:
        try:
            raw_jobs = source.fetch(query)
        except Exception:  # A bug in one source must not stop the others.
            log.exception("Source %r failed; skipping it this run.", source.name)
            continue
        kept = [job for job in raw_jobs if passes_prefilter(job, prefs)]
        report.fetched += len(raw_jobs)
        report.kept += len(kept)
        report.new += save_jobs(session, kept, now)
    report.expired = expire_jobs(session, config.freshness_days, now)
    _score_pending(session, llm, cv_text, config.llm.max_jobs_per_run, report)
    report.waiting = session.exec(
        select(func.count()).select_from(Job).where(*_waiting_for_score())
    ).one()
    return report


def _score_pending(
    session: Session, llm: LLMClient, cv_text: str, limit: int, report: RunReport
) -> None:
    """Score the newest unscored jobs, saving after each so progress survives a crash."""
    jobs = session.exec(
        select(Job)
        .where(*_waiting_for_score())
        .order_by(col(Job.first_seen).desc(), col(Job.id).desc())
        .limit(limit)
    ).all()
    for job in jobs:
        try:
            result = score_job(llm, cv_text, job)
        except LLMTemporaryError as error:
            report.stopped = f"the LLM is unavailable ({error}). Unscored jobs wait for next run."
            return
        apply_score(job, result, llm.model)
        session.add(job)
        session.commit()
        if result is None:
            report.failed += 1
        else:
            report.scored += 1


def _waiting_for_score() -> tuple:
    return (col(Job.score_status) == ScoreStatus.PENDING, col(Job.status).in_(SCORABLE))
