from pathlib import Path

import pytest

from jobfinder.config import ConfigError, load_config, load_secrets

ROOT = Path(__file__).parent.parent
EXAMPLE = ROOT / "config.example.yaml"


@pytest.fixture(autouse=True)
def no_real_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the developer's own environment variables out of the tests."""
    for name in ("LLM_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)


def write_config(tmp_path: Path, old: str = "", new: str = "") -> Path:
    """Write a copy of the example config with one piece of text replaced."""
    text = EXAMPLE.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "config.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path


def test_example_config_is_valid() -> None:
    config = load_config(EXAMPLE)
    assert config.preferences.currency == "IDR"
    assert config.sources["greenhouse"].enabled
    assert config.freshness_days == 14


def test_missing_file_says_what_to_do(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=r"not found. Copy config\.example\.yaml"):
        load_config(tmp_path / "config.yaml")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "is empty"),
        (b"- just\n- a list\n", "has no .key: value. settings"),
        (b"roles: [unclosed", "not valid YAML"),
        ("llm: caf\u00e9".encode("latin-1"), "not a UTF-8"),
    ],
)
def test_unreadable_file_is_reported(tmp_path: Path, content: bytes, message: str) -> None:
    path = tmp_path / "config.yaml"
    path.write_bytes(content)
    with pytest.raises(ConfigError, match=message):
        load_config(path)


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        ("min_salary: null", "min_salry: null", "preferences.min_salry"),
        ("min_salary: null", "min_salary: -1", "preferences.min_salary"),
        ('"intern", "full-time"', '"internship"', "preferences.job_types.0"),
        ("currency: IDR", "currency: Rupiah", "preferences.currency"),
        ("min_score: 80", "min_score: 101", "alerts.telegram.min_score"),
        ("freshness_days: 14", "freshness_days: 0", "freshness_days"),
    ],
)
def test_bad_value_names_the_field(tmp_path: Path, old: str, new: str, field: str) -> None:
    with pytest.raises(ConfigError) as caught:
        load_config(write_config(tmp_path, old, new))
    assert f"- {field}: " in str(caught.value)


def test_all_problems_are_reported_together(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("freshness_days: 0\n", encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        load_config(path)
    for field in ("profile", "preferences", "llm", "sources", "freshness_days"):
        assert f"- {field}: " in str(caught.value)


def test_secrets_are_read_but_hidden_when_printed(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_API_KEY=test-key\nUNRELATED=x\n", encoding="utf-8")
    secrets = load_secrets(env_file)
    assert secrets.llm_api_key is not None
    assert secrets.llm_api_key.get_secret_value() == "test-key"
    assert "test-key" not in repr(secrets)


def test_blank_or_missing_secrets_are_none(tmp_path: Path) -> None:
    assert load_secrets(ROOT / ".env.example").llm_api_key is None
    assert load_secrets(tmp_path / "missing.env").llm_api_key is None
