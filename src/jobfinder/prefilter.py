"""Cheap checks that drop clearly unsuitable jobs before any LLM call, to keep costs down."""

import re

from jobfinder.config import PreferencesConfig
from jobfinder.db.models import RawJob


def passes_prefilter(job: RawJob, prefs: PreferencesConfig) -> bool:
    """Keep a job unless the user's preferences clearly rule it out.

    Unknown values (no location, job type or salary) never rule a job out.
    """
    text = f"{job.title}\n{job.description_snippet}"
    if any(_contains(job.title, word) for word in prefs.exclude_keywords):
        return False
    wanted = [(job.title, role) for role in prefs.roles]
    wanted += [(text, word) for word in prefs.include_keywords]
    if wanted and not any(_contains(where, word) for where, word in wanted):
        return False
    if job.location and prefs.locations:
        if not any(_contains(job.location, place) for place in prefs.locations):
            return False
    if job.job_type and prefs.job_types and job.job_type not in prefs.job_types:
        return False
    return not _below_min_salary(job, prefs)


def _contains(text: str, phrase: str) -> bool:
    """True if `phrase` appears in `text` as whole words, ignoring case ("C++" works too)."""
    pattern = r"(?<!\w)" + re.escape(phrase.strip()) + r"(?!\w)"
    return bool(phrase.strip()) and re.search(pattern, text, flags=re.IGNORECASE) is not None


def _below_min_salary(job: RawJob, prefs: PreferencesConfig) -> bool:
    top = job.salary_max if job.salary_max is not None else job.salary_min
    return (
        prefs.min_salary is not None
        and top is not None
        and job.salary_currency == prefs.currency
        and top < prefs.min_salary
    )
