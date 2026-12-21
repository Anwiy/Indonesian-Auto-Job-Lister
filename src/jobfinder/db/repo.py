"""Open the database, save jobs without duplicates, and expire old ones."""

import hashlib
import re
import unicodedata
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import URL, Engine
from sqlmodel import Session, SQLModel, col, create_engine, select, update

from jobfinder.db.models import Job, JobStatus, RawJob


def open_db(path: Path = Path("data/jobs.db")) -> Engine:
    """Open the SQLite file, creating it and its tables if they don't exist yet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(path)))
    SQLModel.metadata.create_all(engine)
    return engine


def dedup_hash(company: str, title: str, location: str) -> str:
    """Return the same hash for the same job, even if two sites format it differently."""
    key = "|".join(_normalize(part) for part in (company, title, location))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def save_jobs(session: Session, raw_jobs: Iterable[RawJob], now: datetime) -> int:
    """Add unseen jobs, refresh last_seen on known ones, and return how many were new."""
    new_count = 0
    for raw in raw_jobs:
        job_hash = dedup_hash(raw.company, raw.title, raw.location)
        job = session.exec(select(Job).where(Job.dedup_hash == job_hash)).first()
        if job is None:
            job = Job(**raw.model_dump(), dedup_hash=job_hash, first_seen=now, last_seen=now)
            new_count += 1
        else:
            job.last_seen = now
            if job.status == JobStatus.EXPIRED:
                job.status = JobStatus.NEW
        session.add(job)
    session.commit()
    return new_count


def expire_jobs(session: Session, freshness_days: int, now: datetime) -> int:
    """Expire NEW jobs not seen for freshness_days and return how many.

    Call this after save_jobs, so jobs that are still listed get refreshed first.
    Saved, applied and hidden jobs keep the user's mark.
    """
    cutoff = now - timedelta(days=freshness_days)
    result = session.exec(
        update(Job)
        .where(col(Job.status) == JobStatus.NEW, col(Job.last_seen) < cutoff)
        .values(status=JobStatus.EXPIRED)
    )
    session.commit()
    return result.rowcount


def _normalize(text: str) -> str:
    """Ignore case, spacing and punctuation, but keep + and # (C++ and C# are different jobs)."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[^\w+#]+", " ", text).strip()
