import re
from pathlib import Path

import pytest

from ibmdoc import skills


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path


def test_bundled_skill_has_valid_frontmatter():
    text = skills.skill_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, flags=re.S)
    assert m, "SKILL.md must start with YAML frontmatter"
    front = m.group(1)
    assert re.search(r"^name: ibm-docs$", front, flags=re.M)
    assert re.search(r"^description: .{40,}$", front, flags=re.M)
    # Shared across agents: only the two portable keys.
    keys = re.findall(r"^([A-Za-z_-]+):", front, flags=re.M)
    assert keys == ["name", "description"]


def test_skill_mentions_every_command_it_relies_on():
    text = skills.skill_text()
    for cmd in ("ibmdoc products", "ibmdoc search", "ibmdoc show", "ibmdoc toc", "ibmdoc config"):
        assert cmd in text


def test_detects_only_existing_agent_folders(home):
    (home / ".claude").mkdir()
    (home / ".bob").mkdir()
    assert [a.key for a in skills.select_agents(None, home)] == ["claude", "bob"]


def test_install_paths_and_codex_uses_agents_folder(home):
    for name in (".claude", ".codex", ".bob"):
        (home / name).mkdir()
    results = skills.install(skills.select_agents(None, home), home)
    got = {r.agent.key: r.path.relative_to(home).as_posix() for r in results}
    assert got == {
        "claude": ".claude/skills/ibm-docs/SKILL.md",
        "codex": ".agents/skills/ibm-docs/SKILL.md",
        "bob": ".bob/skills/ibm-docs/SKILL.md",
    }
    assert all(r.action == "installed" for r in results)
    assert all(r.path.read_text(encoding="utf-8") == skills.skill_text() for r in results)


def test_reinstall_is_unchanged_and_update_detected(home):
    agents = skills.select_agents(["claude"], home)
    skills.install(agents, home)
    assert skills.install(agents, home)[0].action == "unchanged"
    target = agents[0].target(home)
    target.write_text("old", encoding="utf-8")
    assert skills.install(agents, home)[0].action == "updated"
    assert target.read_text(encoding="utf-8") == skills.skill_text()


def test_dry_run_writes_nothing(home):
    agents = skills.select_agents(["claude"], home)
    assert skills.install(agents, home, dry_run=True)[0].action == "would-install"
    assert not (home / ".claude").exists()


def test_other_files_in_skill_folder_are_left_alone(home):
    agents = skills.select_agents(["bob"], home)
    skills.install(agents, home)
    extra = agents[0].target(home).parent / "notes.txt"
    extra.write_text("keep", encoding="utf-8")
    skills.install(agents, home)
    assert extra.read_text(encoding="utf-8") == "keep"


def test_explicit_targets(home):
    assert [a.key for a in skills.select_agents(["all"], home)] == ["claude", "codex", "bob"]
    assert [a.key for a in skills.select_agents(["codex", "codex"], home)] == ["codex"]
    with pytest.raises(skills.SkillError, match="unknown target"):
        skills.select_agents(["vscode"], home)
