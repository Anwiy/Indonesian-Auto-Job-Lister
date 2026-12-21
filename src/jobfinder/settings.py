"""Everything the Settings page saves: config.yaml values, the API key in .env, and the CV.

Kept apart from Streamlit so it can be tested. config.yaml is updated with ruamel.yaml,
which keeps the file's comments, and is only written after it passes the same checks
as `jobfinder run` (load_config).
"""

import io
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from jobfinder.config import AppConfig, ConfigError, load_config
from jobfinder.profile import SUPPORTED, CVError, load_cv

API_KEY_NAME = "LLM_API_KEY"
MAX_CV_BYTES = 10 * 1024 * 1024
_KEY_LINE = re.compile(rf"^\s*(export\s+)?{API_KEY_NAME}\s*=")
_KEY_CHARS = re.compile(r"^[A-Za-z0-9_\-.:/+=]+$")

KeyStatus = Literal["environment", "file", "missing"]


@dataclass
class SettingsForm:
    """The values the Settings page edits. Lists hold one entry per line of the form."""

    roles: list[str]
    include_keywords: list[str]
    exclude_keywords: list[str]
    locations: list[str]
    job_types: list[str]
    min_salary: int | None
    currency: str
    model: str
    max_jobs_per_run: int
    freshness_days: int
    sources: dict[str, tuple[bool, list[str]]] = field(default_factory=dict)


def read_config_document(config_path: Path, example_path: Path) -> CommentedMap:
    """config.yaml as an editable document, or the example if there is no config yet."""
    path = config_path if config_path.is_file() else example_path
    if not path.is_file():
        raise ConfigError(f"Neither {config_path} nor {example_path} exists.")
    try:
        doc = _yaml().load(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, YAMLError) as error:
        raise ConfigError(f"{path} can't be read ({error}). Fix it in a text editor.") from error
    if not isinstance(doc, CommentedMap):
        raise ConfigError(f"{path} is empty or has no 'key: value' settings.")
    return doc


def form_from_document(doc: CommentedMap) -> SettingsForm:
    """Fill the form from the document, using blanks where a value is missing or the wrong type."""
    prefs = _section(doc, "preferences")
    llm = _section(doc, "llm")
    sources = {
        name: (bool(conf.get("enabled", True)), _strings(conf.get("companies")))
        for name, conf in _section(doc, "sources").items()
        if isinstance(conf, dict)
    }
    return SettingsForm(
        roles=_strings(prefs.get("roles")),
        include_keywords=_strings(prefs.get("include_keywords")),
        exclude_keywords=_strings(prefs.get("exclude_keywords")),
        locations=_strings(prefs.get("locations")),
        job_types=_strings(prefs.get("job_types")),
        min_salary=_whole(prefs.get("min_salary")),
        currency=str(prefs.get("currency") or "IDR"),
        model=str(llm.get("model") or ""),
        max_jobs_per_run=_whole(llm.get("max_jobs_per_run")) or 100,
        freshness_days=_whole(doc.get("freshness_days")) or 14,
        sources=sources,
    )


def save_settings(form: SettingsForm, config_path: Path, example_path: Path) -> AppConfig:
    """Write the form into config.yaml, only if the result passes the usual config checks."""
    doc = read_config_document(config_path, example_path)
    prefs = _ensure_section(doc, "preferences")
    prefs["roles"] = _flow_list(form.roles)
    prefs["include_keywords"] = _flow_list(form.include_keywords)
    prefs["exclude_keywords"] = _flow_list(form.exclude_keywords)
    prefs["locations"] = _flow_list(form.locations)
    prefs["job_types"] = _flow_list(form.job_types)
    prefs["min_salary"] = form.min_salary
    prefs["currency"] = form.currency.strip().upper()
    llm = _ensure_section(doc, "llm")
    llm["model"] = form.model.strip()
    llm["max_jobs_per_run"] = form.max_jobs_per_run
    doc["freshness_days"] = form.freshness_days
    sources = _ensure_section(doc, "sources")
    for name, (enabled, companies) in form.sources.items():
        source = _ensure_section(sources, name, flow=True)
        source["enabled"] = enabled
        source["companies"] = _flow_list(companies)
    return _write_checked(doc, config_path)


def set_cv_path(cv_path: Path, config_path: Path, example_path: Path) -> AppConfig:
    """Point profile.cv_path at a newly uploaded CV."""
    doc = read_config_document(config_path, example_path)
    _ensure_section(doc, "profile")["cv_path"] = cv_path.as_posix()
    return _write_checked(doc, config_path)


def save_cv(
    file_name: str, data: bytes, profile_dir: Path, cache_dir: Path = Path("data/cache")
) -> tuple[Path, int]:
    """Save an uploaded CV as profile/cv.<ext> if it can be read. Returns (path, characters).

    The uploaded file's own name is only used for its extension, so a name like
    "../../x.pdf" can't write outside profile/.
    """
    suffix = Path(file_name).suffix.lower()
    if suffix not in SUPPORTED:
        raise CVError("The CV must be a PDF, TXT or MD file.")
    if len(data) > MAX_CV_BYTES:
        raise CVError("The CV is larger than 10 MB. Save a smaller copy and try again.")
    profile_dir.mkdir(parents=True, exist_ok=True)
    final = profile_dir / f"cv{suffix}"
    temporary = profile_dir / f".cv-upload{suffix}"
    temporary.write_bytes(data)
    try:
        characters = len(load_cv(temporary, cache_dir))  # Raises CVError if unreadable.
        os.replace(temporary, final)
    finally:
        temporary.unlink(missing_ok=True)
    return final, characters


def api_key_status(env_path: Path) -> KeyStatus:
    """Where the LLM key comes from, without ever returning the key itself."""
    if os.environ.get(API_KEY_NAME, "").strip():
        return "environment"
    return "file" if _key_line_has_value(env_path) else "missing"


def save_api_key(key: str, env_path: Path, example_path: Path) -> None:
    """Store the key in .env, replacing an old one and keeping every other line."""
    key = key.strip()
    if not key:
        raise ValueError("Paste a key first.")
    if len(key) > 500 or not _KEY_CHARS.match(key):
        raise ValueError(
            "That doesn't look like an API key: it has spaces, quotes or other unusual "
            "characters. Copy it again from your provider's website."
        )
    if env_path.is_file():
        lines = env_path.read_text(encoding="utf-8-sig").splitlines()
    elif example_path.is_file():
        lines = example_path.read_text(encoding="utf-8-sig").splitlines()
    else:
        lines = []
    new_line = f"{API_KEY_NAME}={key}"
    replaced = [new_line if _KEY_LINE.match(line) else line for line in lines]
    if new_line not in replaced:
        replaced.append(new_line)
    _write_atomically(env_path, "\n".join(replaced) + "\n", private=True)


def _write_checked(doc: CommentedMap, config_path: Path) -> AppConfig:
    """Check the new text with load_config, and only then replace config.yaml."""
    buffer = io.StringIO()
    _yaml().dump(doc, buffer)
    text = buffer.getvalue()
    candidate = config_path.with_name(f".{config_path.name}.new")
    candidate.write_text(text, encoding="utf-8")
    try:
        config = load_config(candidate)
    except ConfigError as error:
        candidate.unlink(missing_ok=True)
        raise ConfigError(str(error).replace(str(candidate), str(config_path))) from error
    os.replace(candidate, config_path)
    return config


def _write_atomically(path: Path, text: str, private: bool = False) -> None:
    """Write a new file next to the old one, then swap it in, so a crash can't leave half a file."""
    temporary = path.with_name(f".{path.name}.new")
    temporary.write_text(text, encoding="utf-8")
    if private:
        os.chmod(temporary, 0o600)  # Only you can read it (ignored on Windows).
    os.replace(temporary, path)


def _key_line_has_value(env_path: Path) -> bool:
    if not env_path.is_file():
        return False
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        if _KEY_LINE.match(line):
            value = line.split("=", 1)[1].split(" #", 1)[0].strip().strip("'\"")
            if value:
                return True
    return False


def _yaml() -> YAML:
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 4096  # Never wrap long lists onto new lines.
    yaml.representer.add_representer(
        type(None), lambda rep, _: rep.represent_scalar("tag:yaml.org,2002:null", "null")
    )
    return yaml


def _section(doc: dict[str, Any], name: str) -> dict[str, Any]:
    value = doc.get(name)
    return value if isinstance(value, dict) else {}


def _ensure_section(doc: CommentedMap, name: str, flow: bool = False) -> CommentedMap:
    value = doc.get(name)
    if not isinstance(value, CommentedMap):
        value = CommentedMap()
        if flow:
            value.fa.set_flow_style()
        doc[name] = value
    return value


def _flow_list(items: list[str]) -> CommentedSeq:
    """A one-line ["a", "b"] list, the style the example config uses."""
    seq = CommentedSeq(DoubleQuotedScalarString(item) for item in items)
    seq.fa.set_flow_style()
    return seq


def _strings(value: object) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def _whole(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def parse_lines(text: str) -> list[str]:
    """One entry per line; blank lines and repeats are dropped."""
    entries = (line.strip() for line in text.splitlines())
    return list(dict.fromkeys(entry for entry in entries if entry))
