"""The job list page. Start it with `uv run jobfinder ui` from the project folder."""

from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

import streamlit as st
from sqlmodel import Session

from jobfinder.config import ConfigError, JobType, load_config
from jobfinder.db.models import Job, JobStatus
from jobfinder.db.repo import open_db
from jobfinder.job_list import (
    SENIORITY_TEXT,
    VISIBLE,
    JobFilters,
    escape_markdown,
    list_jobs,
    safe_url,
    salary_text,
    score_badge,
    set_status,
    source_names,
)

DB_PATH = Path("data/jobs.db")
CONFIG_PATH = Path("config.yaml")
PAGE_SIZE = 25
ACTIONS = {
    JobStatus.SAVED: "Save",
    JobStatus.APPLIED: "Applied",
    JobStatus.HIDDEN: "Hide",
    JobStatus.NEW: "Back to new",
}
FIRST_SEEN = {
    "Any time": None,
    "Last day": 1,
    "Last 3 days": 3,
    "Last week": 7,
    "Last 2 weeks": 14,
    "Last 30 days": 30,
}


def main() -> None:
    st.set_page_config(page_title="jobfinder", page_icon="🔎", layout="wide")
    st.title("Jobs for you")
    if not DB_PATH.exists():
        st.info("No jobs yet. Run `uv run jobfinder init`, then `uv run jobfinder run`.")
        return
    engine = open_db(DB_PATH)
    try:
        with Session(engine) as session:
            filters = sidebar_filters(session)
            if not filters.statuses:
                st.info("Pick at least one status in the sidebar.")
                return
            show_jobs(list_jobs(session, filters, datetime.now(UTC)))
    finally:
        engine.dispose()


def sidebar_filters(session: Session) -> JobFilters:
    currency = _currency()
    with st.sidebar:
        st.header("Filters")
        min_score = st.slider("Minimum score", 0, 100, 0, step=5)
        include_unscored = st.checkbox("Show jobs not scored yet", value=True)
        statuses = st.multiselect(
            "Status", list(JobStatus), default=list(VISIBLE), format_func=_status_label
        )
        sources = st.multiselect("Sources", source_names(session), placeholder="All sources")
        job_types = st.multiselect(
            "Job type",
            list(get_args(JobType)),
            placeholder="All job types",
            help="Jobs whose type is unknown are always shown.",
        )
        location = st.text_input("Location contains", placeholder="e.g. Jakarta")
        min_salary = st.number_input(
            f"Minimum monthly salary ({currency})",
            min_value=0,
            value=0,
            step=500_000,
            help="0 means no minimum. Jobs with no salary information are always shown.",
        )
        first_seen = st.selectbox("First seen", list(FIRST_SEEN))
    return JobFilters(
        statuses=tuple(statuses),
        min_score=min_score,
        include_unscored=include_unscored,
        sources=tuple(sources),
        job_types=tuple(job_types),
        location=location,
        min_salary=int(min_salary) or None,
        currency=currency,
        seen_within_days=FIRST_SEEN[first_seen],
    )


def show_jobs(jobs: list[Job]) -> None:
    if not jobs:
        st.info("No jobs match these filters.")
        return
    pages = (len(jobs) + PAGE_SIZE - 1) // PAGE_SIZE
    st.caption(f"{len(jobs)} jobs, best matches first.")
    page = st.number_input("Page", min_value=1, max_value=pages, value=1) if pages > 1 else 1
    start = (int(page) - 1) * PAGE_SIZE
    for job in jobs[start : start + PAGE_SIZE]:
        job_card(job)


def job_card(job: Job) -> None:
    with st.container(border=True):
        info, actions = st.columns([5, 1])
        with info:
            title = f"**{escape_markdown(job.title)}** · {escape_markdown(job.company)}"
            st.markdown(f"{score_badge(job)} {title}")
            st.caption(escape_markdown(" · ".join(_details(job))))
            for reason in job.score_reasons:
                st.markdown(f"- {escape_markdown(reason)}")
            for flag in job.red_flags:
                st.markdown(f"- ⚠️ {escape_markdown(flag)}")
            st.caption(escape_markdown(salary_text(job)))
        with actions:
            url = safe_url(job.url)
            if url:
                st.link_button("Open original", url, width="stretch")
            for status, label in ACTIONS.items():
                if status != job.status:
                    st.button(
                        label,
                        key=f"{status}-{job.id}",
                        on_click=change_status,
                        args=(job.id, status),
                        width="stretch",
                    )


def change_status(job_id: int, status: JobStatus) -> None:
    """Button callback: runs before the page redraws, so the list shows the change at once."""
    engine = open_db(DB_PATH)
    try:
        with Session(engine) as session:
            set_status(session, job_id, status)
    finally:
        engine.dispose()


def _details(job: Job) -> list[str]:
    details = [job.location or "No location", job.source, f"first seen {_date(job.first_seen)}"]
    if job.posted_at:
        details.append(f"posted {_date(job.posted_at)}")
    if job.seniority_match:
        details.append(SENIORITY_TEXT[job.seniority_match])
    if job.status != JobStatus.NEW:
        details.append(_status_label(job.status))
    return details


def _date(moment: datetime) -> str:
    return moment.astimezone().strftime("%d %b %Y")  # Shown in this computer's time zone.


def _status_label(status: JobStatus) -> str:
    return status.value.capitalize()


def _currency() -> str:
    try:
        return load_config(CONFIG_PATH).preferences.currency
    except ConfigError:
        return "IDR"


main()
