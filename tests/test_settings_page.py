"""Runs the real app with Streamlit's test runner, in a temporary project folder."""

import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from jobfinder.config import load_config

ROOT = Path(__file__).parent.parent
ENTRY = ROOT / "app" / "streamlit_app.py"
SETTINGS = ROOT / "app" / "settings_page.py"
FAKE_KEY = "test-key-123"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("config.example.yaml", ".env.example"):
        shutil.copyfile(ROOT / name, tmp_path / name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    return tmp_path


def run(path: Path) -> AppTest:
    page = AppTest.from_file(str(path), default_timeout=30)
    page.run()
    assert not page.exception, page.exception
    return page


def text_of(page: AppTest) -> str:
    blocks = [*page.markdown, *page.caption, *page.info, *page.success, *page.error, *page.title]
    return "\n".join(block.value for block in blocks)


def save_button(page: AppTest):  # noqa: ANN201
    return next(button for button in page.button if button.label == "Save settings")


def test_first_launch_opens_settings(project: Path) -> None:
    assert run(ENTRY).title[0].value == "Settings"


def test_with_a_config_the_job_list_opens(project: Path) -> None:
    shutil.copyfile(project / "config.example.yaml", project / "config.yaml")
    assert run(ENTRY).title[0].value == "Jobs for you"


def test_saving_settings_writes_config(project: Path) -> None:
    page = run(SETTINGS)
    roles = next(area for area in page.text_area if area.label.startswith("Roles"))
    roles.set_value("Data Analyst\nBI Analyst")
    save_button(page).click()
    page.run()
    assert not page.exception
    assert load_config(project / "config.yaml").preferences.roles == ["Data Analyst", "BI Analyst"]
    assert "Settings saved to config.yaml" in text_of(page)


def test_invalid_settings_show_the_problem(project: Path) -> None:
    page = run(SETTINGS)
    roles = next(area for area in page.text_area if area.label.startswith("Roles"))
    roles.set_value("")
    save_button(page).click()
    page.run()
    assert "preferences.roles" in text_of(page)
    assert not (project / "config.yaml").exists()


def test_api_key_is_saved_and_never_shown(project: Path) -> None:
    page = run(SETTINGS)
    assert "No key saved yet" in text_of(page)
    key_box = next(box for box in page.text_input if box.label == "New API key")
    key_box.set_value(FAKE_KEY)
    next(button for button in page.button if button.label == "Save key").click()
    page.run()
    assert f"LLM_API_KEY={FAKE_KEY}" in (project / ".env").read_text(encoding="utf-8")
    assert "A key is saved in .env" in text_of(page)
    assert FAKE_KEY not in text_of(page)
    assert all(box.value != FAKE_KEY for box in page.text_input)
    assert FAKE_KEY not in repr(page.session_state.to_dict())
