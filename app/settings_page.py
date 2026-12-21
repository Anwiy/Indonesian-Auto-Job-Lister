"""The Settings page: preferences, sources and model (config.yaml), the API key (.env) and
the CV (profile/). Shown by streamlit_app.py."""

from pathlib import Path
from typing import get_args

import streamlit as st

from jobfinder.config import ConfigError, JobType
from jobfinder.profile import CVError
from jobfinder.settings import (
    SettingsForm,
    api_key_status,
    form_from_document,
    parse_lines,
    read_config_document,
    save_api_key,
    save_cv,
    save_settings,
    set_cv_path,
)
from jobfinder.sources import AVAILABLE

CONFIG_PATH = Path("config.yaml")
EXAMPLE_PATH = Path("config.example.yaml")
ENV_PATH = Path(".env")
ENV_EXAMPLE_PATH = Path(".env.example")
PROFILE_DIR = Path("profile")
CACHE_DIR = Path("data/cache")
KEY_STATUS_TEXT = {
    "environment": "Using the LLM_API_KEY environment variable, which takes priority over a "
    "key saved here.",
    "file": "A key is saved in .env. It is never shown; paste a new one to replace it.",
    "missing": "No key saved yet. Local models (e.g. Ollama) don't need one.",
}


def main() -> None:
    st.title("Settings")
    if not CONFIG_PATH.exists():
        st.info(
            "Welcome! Fill in these settings to get started. They are saved to config.yaml, "
            "which you can also edit by hand."
        )
    message = st.session_state.pop("settings_saved", None)
    if message:
        st.success(message)
    try:
        doc = read_config_document(CONFIG_PATH, EXAMPLE_PATH)
    except ConfigError as error:
        st.error(str(error))
        return
    api_key_section()
    profile = doc.get("profile")
    cv_section(profile.get("cv_path") if isinstance(profile, dict) else None)
    settings_form(form_from_document(doc))


def api_key_section() -> None:
    st.subheader("LLM API key")
    st.caption(KEY_STATUS_TEXT[api_key_status(ENV_PATH)])
    # A new widget key after each save makes Streamlit drop the typed key from memory.
    version = st.session_state.setdefault("api_key_box", 0)
    with st.form("api_key", clear_on_submit=True):
        key = st.text_input(
            "New API key", type="password", autocomplete="off", key=f"api-key-{version}"
        )
        if st.form_submit_button("Save key"):
            try:
                save_api_key(key, ENV_PATH, ENV_EXAMPLE_PATH)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state["api_key_box"] = version + 1
                st.session_state.pop(f"api-key-{version}", None)
                _saved("API key saved to .env.")


def cv_section(cv_path: object) -> None:
    st.subheader("CV")
    current = Path(str(cv_path)) if cv_path else None
    if current and current.is_file():
        st.caption(f"Current CV: {current.as_posix()}")
    else:
        st.caption("No CV found yet.")
    upload = st.file_uploader(
        "Upload a new CV (PDF, TXT or MD)",
        type=["pdf", "txt", "md"],
        help="Saved as profile/cv.pdf (or .txt/.md), replacing a CV of the same type.",
    )
    if upload is not None and st.button("Use this CV"):
        try:
            saved, characters = save_cv(upload.name, upload.getvalue(), PROFILE_DIR, CACHE_DIR)
            set_cv_path(saved, CONFIG_PATH, EXAMPLE_PATH)
        except (CVError, ConfigError) as error:
            st.error(str(error))
        else:
            _saved(f"CV saved to {saved.as_posix()} ({characters:,} characters of text read).")


def settings_form(form: SettingsForm) -> None:
    with st.form("settings"):
        st.subheader("What you're looking for")
        roles = st.text_area(
            "Roles (one per line)",
            "\n".join(form.roles),
            help="A job is kept if its title contains one of these.",
        )
        include = st.text_area(
            "Include keywords (one per line)",
            "\n".join(form.include_keywords),
            help="...or if its title or description contains one of these. "
            "Leave empty to match on roles only.",
        )
        exclude = st.text_area(
            "Exclude keywords (one per line)",
            "\n".join(form.exclude_keywords),
            help="Jobs whose title contains one of these are skipped.",
        )
        locations = st.text_area(
            "Locations (one per line)",
            "\n".join(form.locations),
            help="Jobs with no location are kept. 'Remote' matches remote jobs in any "
            "country; 'Remote, Indonesia' is narrower.",
        )
        choices = list(get_args(JobType))
        job_types = st.multiselect(
            "Job types",
            choices,
            default=[kind for kind in form.job_types if kind in choices],
            help="Leave empty for any. Jobs whose type is unknown are always kept.",
        )
        salary_column, currency_column = st.columns(2)
        min_salary = salary_column.number_input(
            "Minimum monthly salary",
            min_value=0,
            value=form.min_salary or 0,
            step=500_000,
            help="0 means no minimum.",
        )
        currency = currency_column.text_input("Currency", form.currency, max_chars=3)

        st.subheader("Job sources")
        sources = {}
        for name in [*AVAILABLE, *(name for name in form.sources if name not in AVAILABLE)]:
            enabled, companies = form.sources.get(name, (False, []))
            on = st.checkbox(f"Use {name}", value=enabled, key=f"source-{name}")
            names = st.text_area(
                f"{name} company board names (one per line)",
                "\n".join(companies),
                key=f"companies-{name}",
            )
            if name not in AVAILABLE:
                st.caption(f"{name} isn't available yet; these names are kept for later.")
            sources[name] = (on, parse_lines(names))

        st.subheader("LLM and runs")
        model = st.text_input(
            "Model",
            form.model,
            help="Any LiteLLM model name, e.g. gemini/gemini-3.5-flash-lite or ollama/llama3.",
        )
        max_jobs = st.number_input(
            "Jobs to score per run", min_value=1, value=form.max_jobs_per_run
        )
        freshness = st.number_input(
            "Hide jobs not seen for this many days", min_value=1, value=form.freshness_days
        )
        if st.form_submit_button("Save settings", type="primary"):
            new_form = SettingsForm(
                roles=parse_lines(roles),
                include_keywords=parse_lines(include),
                exclude_keywords=parse_lines(exclude),
                locations=parse_lines(locations),
                job_types=job_types,
                min_salary=int(min_salary) or None,
                currency=currency,
                model=model,
                max_jobs_per_run=int(max_jobs),
                freshness_days=int(freshness),
                sources=sources,
            )
            try:
                save_settings(new_form, CONFIG_PATH, EXAMPLE_PATH)
            except ConfigError as error:
                st.error(str(error))
            else:
                _saved("Settings saved to config.yaml. They apply from the next jobfinder run.")


def _saved(message: str) -> None:
    """Redraw the page so it shows the saved values, with a note saying what was saved."""
    st.session_state["settings_saved"] = message
    st.rerun()


main()
