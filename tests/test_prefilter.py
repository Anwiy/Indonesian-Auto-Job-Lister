from typing import Any

import pytest

from jobfinder.config import PreferencesConfig
from jobfinder.db.models import RawJob
from jobfinder.prefilter import passes_prefilter

PREFS = PreferencesConfig(
    roles=["Data Analyst", "AI Engineer"],
    include_keywords=["python", "c++"],
    exclude_keywords=["senior", "lead"],
    locations=["Jakarta", "Remote"],
    job_types=["intern", "full-time"],
    min_salary=8_000_000,
    currency="IDR",
)


def job(**changes: Any) -> RawJob:
    fields = {
        "source": "test",
        "url": "https://example.com/1",
        "title": "Data Analyst",
        "company": "PT Contoh",
        "location": "Jakarta, Indonesia",
    }
    return RawJob(**(fields | changes))


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"title": "Junior AI Engineer"},
        {"title": "Backend Developer", "description_snippet": "We use Python daily."},
        {"title": "Game Developer", "description_snippet": "Modern C++ required."},
        {"description_snippet": "You will report to a senior manager."},
        {"location": ""},
        {"location": "Remote, Indonesia"},
        {"job_type": "intern"},
        {"salary_max": 9_000_000, "salary_currency": "IDR"},
        {"salary_max": 500, "salary_currency": "USD"},
    ],
)
def test_kept(changes: dict[str, Any]) -> None:
    assert passes_prefilter(job(**changes), PREFS)


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "Senior Data Analyst"},
        {"title": "Data Analyst Team LEAD"},
        {"title": "Accountant", "description_snippet": "Excel and SAP."},
        {"title": "Pythonista Wanted"},
        {"title": "Data Analyst", "location": "Surabaya"},
        {"job_type": "contract"},
        {"salary_max": 6_000_000, "salary_currency": "IDR"},
        {"salary_min": 5_000_000, "salary_currency": "IDR"},
    ],
)
def test_dropped(changes: dict[str, Any]) -> None:
    assert not passes_prefilter(job(**changes), PREFS)


def test_unset_preferences_rule_nothing_out() -> None:
    prefs = PreferencesConfig(roles=["Data Analyst"])
    assert passes_prefilter(job(location="Bali", job_type="contract", salary_max=1), prefs)
