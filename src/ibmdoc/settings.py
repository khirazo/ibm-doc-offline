"""Resolve the IBM Documentation Offline data directory.

Resolution order (highest priority first):

1. CLI option ``--data-dir``
2. Environment variable ``IBMDOC_DATA_DIR``
3. Config file (TOML) key ``data_dir``
4. Platform auto-detection

``data_dir`` is the application root (the folder shown by the app's
"Products > Get user data location"); it contains ``products/``.
"""

from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

ENV_VAR = "IBMDOC_DATA_DIR"
APP_DIR_NAME = "IBM Documentation Offline"

SOURCE_CLI = "cli"
SOURCE_ENV = "env"
SOURCE_CONFIG = "config"
SOURCE_AUTO = "auto"


class SettingsError(Exception):
    """Raised when the data directory cannot be resolved or is invalid."""


@dataclass(frozen=True)
class Candidate:
    source: str
    detail: str  # human-readable origin, e.g. "--data-dir", "$IBMDOC_DATA_DIR"
    path: Path


@dataclass(frozen=True)
class Resolved:
    data_dir: Path
    source: str
    detail: str
    config_file: Path
    config_file_exists: bool

    @property
    def products_dir(self) -> Path:
        return self.data_dir / "products"


def config_file_path(environ: dict[str, str] | None = None, platform: str | None = None) -> Path:
    """Location of the TOML config file."""
    env = os.environ if environ is None else environ
    plat = sys.platform if platform is None else platform
    if plat == "win32":
        base = env.get("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Roaming"
        return root / "ibmdoc" / "config.toml"
    xdg = env.get("XDG_CONFIG_HOME")
    root = Path(xdg) if xdg else Path.home() / ".config"
    return root / "ibmdoc" / "config.toml"


def default_data_dir(environ: dict[str, str] | None = None, platform: str | None = None) -> Path:
    """Platform default for the Electron ``userData`` folder (inferred)."""
    env = os.environ if environ is None else environ
    plat = sys.platform if platform is None else platform
    if plat == "win32":
        base = env.get("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Roaming"
    elif plat == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        xdg = env.get("XDG_CONFIG_HOME")
        root = Path(xdg) if xdg else Path.home() / ".config"
    return root / APP_DIR_NAME


def _read_config(config_file: Path) -> dict:
    try:
        with config_file.open("rb") as fh:
            return tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise SettingsError(f"Invalid TOML in {config_file}: {exc}") from exc


def _expand(value: str) -> Path:
    return Path(os.path.expandvars(value)).expanduser()


def candidates(
    cli_value: str | None = None,
    environ: dict[str, str] | None = None,
    platform: str | None = None,
) -> tuple[list[Candidate], Path]:
    """Return candidates in priority order, plus the config file path."""
    env = os.environ if environ is None else environ
    config_file = config_file_path(env, platform)
    found: list[Candidate] = []

    if cli_value:
        found.append(Candidate(SOURCE_CLI, "--data-dir", _expand(cli_value)))

    env_value = env.get(ENV_VAR)
    if env_value:
        found.append(Candidate(SOURCE_ENV, f"${ENV_VAR}", _expand(env_value)))

    if config_file.is_file():
        value = _read_config(config_file).get("data_dir")
        if value is not None:
            if not isinstance(value, str) or not value:
                raise SettingsError(f"'data_dir' in {config_file} must be a non-empty string")
            found.append(Candidate(SOURCE_CONFIG, str(config_file), _expand(value)))

    found.append(Candidate(SOURCE_AUTO, "platform default", default_data_dir(env, platform)))
    return found, config_file


def validate(data_dir: Path) -> list[str]:
    """Return a list of problems (empty when the directory looks valid)."""
    problems: list[str] = []
    if not data_dir.is_dir():
        return [f"not a directory: {data_dir}"]
    for sub in ("configs", "content"):
        if not (data_dir / "products" / sub).is_dir():
            problems.append(f"missing folder: {data_dir / 'products' / sub}")
    return problems


def resolve(
    cli_value: str | None = None,
    environ: dict[str, str] | None = None,
    platform: str | None = None,
) -> Resolved:
    """Resolve and validate the data directory.

    The highest-priority value that is set is used; lower-priority values are
    not consulted as fallbacks, so a wrong explicit setting fails loudly
    instead of silently falling back to a different folder.
    """
    found, config_file = candidates(cli_value, environ, platform)
    chosen = found[0]
    problems = validate(chosen.path)
    if problems:
        lines = [
            "IBM Documentation Offline data folder is not valid "
            f"(from {chosen.detail}): {chosen.path}",
            *[f"  - {p}" for p in problems],
            "Checked, in priority order:",
            *[f"  {i}. {c.detail}: {c.path}" for i, c in enumerate(found, 1)],
            "Set the path shown by the app's Products > Get user data location, using one of:",
            "  --data-dir <path>",
            f"  environment variable {ENV_VAR}",
            f"  'data_dir' in {config_file}",
        ]
        raise SettingsError("\n".join(lines))
    return Resolved(
        data_dir=chosen.path,
        source=chosen.source,
        detail=chosen.detail,
        config_file=config_file,
        config_file_exists=config_file.is_file(),
    )
