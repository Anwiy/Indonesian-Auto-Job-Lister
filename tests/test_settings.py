import shutil
from pathlib import Path

import pytest
import yaml

from jobfinder.config import ConfigError, load_config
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

ROOT = Path(__file__).parent.parent
FAKE_KEY = "test-key-123"
EXAMPLE = "config.example.yaml"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("config.example.yaml", ".env.example"):
        shutil.copyfile(ROOT / name, tmp_path / name)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    return tmp_path


def example_form(project: Path) -> SettingsForm:
    return form_from_document(read_config_document(project / "x.yaml", project / EXAMPLE))


def test_form_starts_from_the_example_when_there_is_no_config(project: Path) -> None:
    form = example_form(project)
    assert form.roles == ["AI Engineer", "Machine Learning Engineer", "Data Analyst"]
    assert form.sources["greenhouse"] == (True, ["example-co"])
    assert (form.min_salary, form.currency, form.max_jobs_per_run) == (None, "IDR", 100)


def test_saving_creates_config_that_passes_the_usual_checks(project: Path) -> None:
    form = example_form(project)
    form.roles = ["Data Analyst", "BI Analyst"]
    form.locations = ["Jakarta", "Remote, Indonesia"]
    form.min_salary = 8_000_000
    form.sources["greenhouse"] = (True, ["xendit", "agoda"])
    form.max_jobs_per_run = 10
    config_path = project / "config.yaml"
    save_settings(form, config_path, project / EXAMPLE)
    config = load_config(config_path)
    assert config.preferences.roles == ["Data Analyst", "BI Analyst"]
    assert config.preferences.locations == ["Jakarta", "Remote, Indonesia"]
    assert config.preferences.min_salary == 8_000_000
    assert config.sources["greenhouse"].companies == ["xendit", "agoda"]
    assert config.llm.max_jobs_per_run == 10


def test_saving_keeps_comments_and_untouched_settings(project: Path) -> None:
    config_path = project / "config.yaml"
    text = (project / EXAMPLE).read_text(encoding="utf-8")
    text = text.replace("freshness_days: 14", "freshness_days: 14\n# my own note")
    text = text.replace("min_score: 80", "min_score: 90")
    text = text.replace("cv_path: profile/cv.pdf", 'cv_path: "profile/my cv.pdf"')
    config_path.write_text(text, encoding="utf-8")
    form = form_from_document(read_config_document(config_path, project / EXAMPLE))
    form.roles = ["Data Analyst"]
    save_settings(form, config_path, project / EXAMPLE)
    saved = config_path.read_text(encoding="utf-8")
    assert "# my own note" in saved
    assert "# checked against job titles only" in saved
    assert 'roles: ["Data Analyst"]' in saved
    assert 'cv_path: "profile/my cv.pdf" # PDF, TXT or MD' in saved
    assert load_config(config_path).alerts.telegram.min_score == 90


def test_invalid_settings_change_nothing(project: Path) -> None:
    config_path = project / "config.yaml"
    shutil.copyfile(project / EXAMPLE, config_path)
    before = config_path.read_bytes()
    form = example_form(project)
    form.roles = []
    form.currency = "rupiah"
    with pytest.raises(ConfigError) as error:
        save_settings(form, config_path, project / EXAMPLE)
    assert "preferences.roles" in str(error.value)
    assert "preferences.currency" in str(error.value)
    assert str(config_path) in str(error.value)
    assert config_path.read_bytes() == before
    assert sorted(path.name for path in project.iterdir()) == [
        ".env.example",
        "config.example.yaml",
        "config.yaml",
    ]


def test_odd_values_are_saved_as_text(project: Path) -> None:
    form = example_form(project)
    form.roles = ["yes", "null", "C++ #1", 'Say "hi"', "a: b"]
    config_path = project / "config.yaml"
    save_settings(form, config_path, project / EXAMPLE)
    assert load_config(config_path).preferences.roles == form.roles


def test_form_survives_a_badly_edited_config(project: Path) -> None:
    config_path = project / "config.yaml"
    config_path.write_text(
        "preferences: [oops]\nllm: {model: 5, max_jobs_per_run: true}\nsources: {lever: 3}\n",
        encoding="utf-8",
    )
    form = form_from_document(read_config_document(config_path, project / EXAMPLE))
    assert (form.roles, form.model, form.max_jobs_per_run, form.sources) == ([], "5", 100, {})


@pytest.mark.parametrize("text", ["", "- just\n- a list\n", "key: [unclosed\n"])
def test_unreadable_config_is_explained(project: Path, text: str) -> None:
    config_path = project / "config.yaml"
    config_path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError):
        read_config_document(config_path, project / EXAMPLE)


def test_new_source_is_added(project: Path) -> None:
    form = example_form(project)
    form.sources["ashby"] = (False, ["someco"])
    config_path = project / "config.yaml"
    save_settings(form, config_path, project / EXAMPLE)
    assert load_config(config_path).sources["ashby"].companies == ["someco"]


def test_parse_lines() -> None:
    assert parse_lines(" Data Analyst \n\nBI Analyst\nData Analyst\n") == [
        "Data Analyst",
        "BI Analyst",
    ]


# --- CV ---


def test_cv_is_saved_and_config_points_to_it(project: Path) -> None:
    profile = project / "profile"
    saved, characters = save_cv("My CV.txt", b"Data analyst with SQL.", profile, project / "c")
    assert saved == profile / "cv.txt"
    assert characters == len("Data analyst with SQL.")
    config_path = project / "config.yaml"
    set_cv_path(saved, config_path, project / EXAMPLE)
    assert load_config(config_path).profile.cv_path == saved
    assert [path.name for path in profile.iterdir()] == ["cv.txt"]


def test_upload_name_cannot_escape_the_profile_folder(project: Path) -> None:
    saved, _ = save_cv("../../evil.txt", b"text", project / "profile", project / "c")
    assert saved == project / "profile" / "cv.txt"
    assert not (project.parent / "evil.txt").exists()


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("cv.docx", b"text", "PDF, TXT or MD"),
        ("cv.txt", b"x" * (10 * 1024 * 1024 + 1), "10 MB"),
        ("cv.txt", b"   \n  ", "No text found"),
        ("cv.pdf", b"not really a pdf", "PDF"),
    ],
)
def test_bad_cv_keeps_the_old_one(project: Path, name: str, data: bytes, message: str) -> None:
    profile = project / "profile"
    profile.mkdir()
    (profile / "cv.txt").write_text("old CV", encoding="utf-8")
    (profile / "cv.pdf").write_bytes(b"old pdf")
    with pytest.raises(CVError, match=message):
        save_cv(name, data, profile, project / "c")
    assert (profile / "cv.txt").read_text(encoding="utf-8") == "old CV"
    assert (profile / "cv.pdf").read_bytes() == b"old pdf"
    assert sorted(path.name for path in profile.iterdir()) == ["cv.pdf", "cv.txt"]


# --- API key ---


def test_key_status(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = project / ".env"
    assert api_key_status(env) == "missing"
    env.write_text("LLM_API_KEY=\n# LLM_API_KEY=old\n", encoding="utf-8")
    assert api_key_status(env) == "missing"
    env.write_text("export LLM_API_KEY = 'abc' # mine\n", encoding="utf-8")
    assert api_key_status(env) == "file"
    monkeypatch.setenv("LLM_API_KEY", "from-env")
    assert api_key_status(env) == "environment"


def test_key_is_saved_into_a_copy_of_the_example(project: Path) -> None:
    env = project / ".env"
    save_api_key(f"  {FAKE_KEY}  ", env, project / ".env.example")
    lines = env.read_text(encoding="utf-8").splitlines()
    assert f"LLM_API_KEY={FAKE_KEY}" in lines
    assert "TELEGRAM_BOT_TOKEN=" in lines
    assert sum(line.startswith("LLM_API_KEY") for line in lines) == 1


def test_new_key_replaces_the_old_one_and_keeps_other_lines(project: Path) -> None:
    env = project / ".env"
    env.write_text("# my keys\nLLM_API_KEY=old\nTELEGRAM_CHAT_ID=42\n", encoding="utf-8")
    save_api_key(FAKE_KEY, env, project / ".env.example")
    assert env.read_text(encoding="utf-8") == (
        f"# my keys\nLLM_API_KEY={FAKE_KEY}\nTELEGRAM_CHAT_ID=42\n"
    )
    assert [path.name for path in project.iterdir() if path.name.startswith(".env.")] == [
        ".env.example"
    ]


@pytest.mark.parametrize("key", ["", "   ", "two words", 'quote"d', "hash#tag", "a\nb", "x" * 501])
def test_odd_keys_are_rejected(project: Path, key: str) -> None:
    env = project / ".env"
    env.write_text("LLM_API_KEY=old\n", encoding="utf-8")
    with pytest.raises(ValueError):
        save_api_key(key, env, project / ".env.example")
    assert env.read_text(encoding="utf-8") == "LLM_API_KEY=old\n"


def test_saved_key_is_read_by_the_app(project: Path) -> None:
    from jobfinder.config import load_secrets

    env = project / ".env"
    save_api_key(FAKE_KEY, env, project / ".env.example")
    secret = load_secrets(env).llm_api_key
    assert secret is not None and secret.get_secret_value() == FAKE_KEY


def test_example_config_still_parses_with_pyyaml(project: Path) -> None:
    assert yaml.safe_load((project / EXAMPLE).read_text(encoding="utf-8"))["llm"]
