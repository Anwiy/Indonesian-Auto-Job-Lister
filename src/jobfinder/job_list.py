"""What the job list page needs: filtering and sorting jobs, changing a job's status, and
turning job fields into safe display text. Kept apart from Streamlit so it can be tested."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from sqlmodel import Session, col, or_, select

from jobfinder.db.models import Job, JobStatus, ScoreStatus, SeniorityMatch

VISIBLE = (JobStatus.NEW, JobStatus.SAVED, JobStatus.APPLIED)
STRONG_FIT, PARTIAL_FIT = 80, 50  # The same bands the scoring prompt uses.
SENIORITY_TEXT = {
    SeniorityMatch.UNDER: "may need more experience than your CV shows",
    SeniorityMatch.MATCH: "fits your level",
    SeniorityMatch.OVER: "below your level",
}

# Every character that Markdown or Streamlit (":red[...]", "$math$") could treat as formatting.
_MARKDOWN_CHARS = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$:&])")


@dataclass(frozen=True)
class JobFilters:
    """What to show. Empty tuples mean "any". Jobs with an unknown job type or salary are
    never hidden by those filters, the same rule the prefilter uses."""

    statuses: tuple[JobStatus, ...] = VISIBLE
    min_score: int = 0
    include_unscored: bool = True
    sources: tuple[str, ...] = ()
    job_types: tuple[str, ...] = ()
    location: str = ""
    min_salary: int | None = None
    currency: str = "IDR"
    seen_within_days: int | None = None


def list_jobs(session: Session, filters: JobFilters, now: datetime) -> list[Job]:
    """Jobs matching the filters: best score first, unscored jobs last, newest first on ties."""
    scored_enough = col(Job.score) >= filters.min_score
    query = select(Job).where(
        col(Job.status).in_(filters.statuses),
        or_(scored_enough, col(Job.score).is_(None)) if filters.include_unscored else scored_enough,
    )
    if filters.sources:
        query = query.where(col(Job.source).in_(filters.sources))
    if filters.job_types:
        query = query.where(
            or_(col(Job.job_type).is_(None), col(Job.job_type).in_(filters.job_types))
        )
    if filters.location.strip():
        query = query.where(col(Job.location).icontains(filters.location.strip(), autoescape=True))
    if filters.seen_within_days is not None:
        query = query.where(col(Job.first_seen) >= now - timedelta(days=filters.seen_within_days))
    query = query.order_by(
        col(Job.score).is_(None), col(Job.score).desc(), col(Job.first_seen).desc(), col(Job.id)
    )
    return [job for job in session.exec(query).all() if not _below_min_salary(job, filters)]


def source_names(session: Session) -> list[str]:
    return sorted(session.exec(select(Job.source).distinct()).all())


def set_status(session: Session, job_id: int, status: JobStatus) -> bool:
    """Mark a job saved, applied, hidden or new again. False if the job no longer exists."""
    job = session.get(Job, job_id)
    if job is None:
        return False
    job.status = status
    session.add(job)
    session.commit()
    return True


def safe_url(url: str) -> str | None:
    """The link if it is a normal web address. Links come from other sites, so a
    "javascript:" or "file:" link must never become a button."""
    url = url.strip()
    parts = urlsplit(url)
    return url if parts.scheme in ("http", "https") and parts.netloc else None


def escape_markdown(text: str) -> str:
    """Show text from job sites or the LLM as plain words, never as hidden links, images or
    styling. Streamlit still makes a written-out address (https://..., www..., emails)
    clickable; that link shows exactly where it goes, so it can't disguise itself."""
    return _MARKDOWN_CHARS.sub(r"\\\1", " ".join(text.split()))


def score_badge(job: Job) -> str:
    """A coloured Streamlit Markdown badge for the score."""
    if job.score_status == ScoreStatus.FAILED:
        return ":gray-background[could not be scored]"
    if job.score is None:
        return ":gray-background[not scored yet]"
    if job.score >= STRONG_FIT:
        color = "green"
    elif job.score >= PARTIAL_FIT:
        color = "orange"
    else:
        color = "red"
    return f":{color}-background[**{job.score}**]"


def salary_text(job: Job) -> str:
    """Posted salary if the listing has one, otherwise the LLM's estimate, clearly labelled."""
    posted = _amount_range(job.salary_min, job.salary_max, job.salary_currency)
    if posted:
        return f"Posted salary: {posted}"
    estimate = _amount_range(
        job.salary_estimate_min, job.salary_estimate_max, job.salary_estimate_currency
    )
    if estimate:
        confidence = job.salary_estimate_confidence
        label = f"LLM guess, {confidence} confidence" if confidence else "LLM guess"
        return f"Estimated salary ({label}): {estimate} a month"
    return "No salary information"


def _amount_range(low: int | None, high: int | None, currency: str | None) -> str | None:
    amounts = list(dict.fromkeys(n for n in (low, high) if n is not None))  # drop a repeat
    if not amounts:
        return None
    return f"{currency or ''} {' – '.join(f'{n:,}' for n in amounts)}".strip()


def _below_min_salary(job: Job, filters: JobFilters) -> bool:
    if filters.min_salary is None:
        return False
    top = _top_salary(job, filters.currency)
    return top is not None and top < filters.min_salary


def _top_salary(job: Job, currency: str) -> int | None:
    """The highest known salary in `currency`: posted first, then the LLM's estimate."""
    if job.salary_currency == currency:
        posted = job.salary_max if job.salary_max is not None else job.salary_min
        if posted is not None:
            return posted
    if job.salary_estimate_currency == currency:
        if job.salary_estimate_max is not None:
            return job.salary_estimate_max
        return job.salary_estimate_min
    return None
