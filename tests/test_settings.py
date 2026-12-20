from pathlib import Path

import pytest

from ibmdoc import settings


def make_data_dir(root: Path) -> Path:
    (root / "products" / "configs").mkdir(parents=True)
    (root / "products" / "content").mkdir(parents=True)
    return root


def env_for(tmp_path: Path, **extra: str) -> dict[str, str]:
    # APPDATA / XDG_CONFIG_HOME point into tmp_path so tests never see real config.
    base = {"APPDATA": str(tmp_path / "appdata"), "XDG_CONFIG_HOME": str(tmp_path / "xdg")}
    base.update(extra)
    return base


def test_default_paths_per_platform(tmp_path):
    env = env_for(tmp_path)
    assert settings.default_data_dir(env, "win32") == tmp_path / "appdata" / settings.APP_DIR_NAME
    assert settings.default_data_dir(env, "linux") == tmp_path / "xdg" / settings.APP_DIR_NAME
    mac = settings.default_data_dir(env, "darwin")
    assert mac.parts[-3:] == ("Library", "Application Support", settings.APP_DIR_NAME)


def test_config_file_location(tmp_path):
    env = env_for(tmp_path)
    win = tmp_path / "appdata" / "ibmdoc" / "config.toml"
    posix = tmp_path / "xdg" / "ibmdoc" / "config.toml"
    assert settings.config_file_path(env, "win32") == win
    assert settings.config_file_path(env, "linux") == posix


def test_cli_beats_env_beats_config_beats_auto(tmp_path):
    cli_dir = make_data_dir(tmp_path / "cli")
    env_dir = make_data_dir(tmp_path / "env")
    cfg_dir = make_data_dir(tmp_path / "cfg")
    auto_dir = make_data_dir(tmp_path / "appdata" / settings.APP_DIR_NAME)

    cfg_file = tmp_path / "appdata" / "ibmdoc" / "config.toml"
    cfg_file.parent.mkdir(parents=True)
    cfg_file.write_text(f"data_dir = '{cfg_dir}'\n", encoding="utf-8")

    env = env_for(tmp_path, **{settings.ENV_VAR: str(env_dir)})

    r = settings.resolve(str(cli_dir), env, "win32")
    assert (r.data_dir, r.source) == (cli_dir, settings.SOURCE_CLI)

    r = settings.resolve(None, env, "win32")
    assert (r.data_dir, r.source) == (env_dir, settings.SOURCE_ENV)

    r = settings.resolve(None, env_for(tmp_path), "win32")
    assert (r.data_dir, r.source) == (cfg_dir, settings.SOURCE_CONFIG)

    cfg_file.unlink()
    r = settings.resolve(None, env_for(tmp_path), "win32")
    assert (r.data_dir, r.source) == (auto_dir, settings.SOURCE_AUTO)


def test_invalid_explicit_value_does_not_fall_back(tmp_path):
    # A valid auto-detected folder exists, but the explicit env value is wrong.
    make_data_dir(tmp_path / "appdata" / settings.APP_DIR_NAME)
    env = env_for(tmp_path, **{settings.ENV_VAR: str(tmp_path / "nope")})
    with pytest.raises(settings.SettingsError) as exc:
        settings.resolve(None, env, "win32")
    msg = str(exc.value)
    assert "$IBMDOC_DATA_DIR" in msg
    assert "Get user data location" in msg


def test_missing_products_subfolders_reported(tmp_path):
    bad = tmp_path / "bad"
    (bad / "products" / "configs").mkdir(parents=True)  # no content/
    problems = settings.validate(bad)
    assert len(problems) == 1 and "content" in problems[0]


def test_toml_with_windows_backslashes_via_literal_string(tmp_path):
    d = make_data_dir(tmp_path / "x")
    cfg = tmp_path / "appdata" / "ibmdoc" / "config.toml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(f"data_dir = '{d}'\n", encoding="utf-8")
    assert settings.resolve(None, env_for(tmp_path), "win32").data_dir == d


def test_bad_toml_and_bad_type(tmp_path):
    cfg = tmp_path / "appdata" / "ibmdoc" / "config.toml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("data_dir = [", encoding="utf-8")
    with pytest.raises(settings.SettingsError, match="Invalid TOML"):
        settings.resolve(None, env_for(tmp_path), "win32")
    cfg.write_text("data_dir = 5\n", encoding="utf-8")
    with pytest.raises(settings.SettingsError, match="non-empty string"):
        settings.resolve(None, env_for(tmp_path), "win32")
