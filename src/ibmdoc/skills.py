"""Install the bundled agent skill into each coding agent's user-level skills folder."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from pathlib import Path

SKILL_NAME = "ibm-docs"


class SkillError(Exception):
    """Raised when the skill cannot be installed."""


@dataclass(frozen=True)
class Agent:
    key: str
    label: str
    marker_dir: str  # directory under $HOME that shows the agent is in use
    skills_dir: str  # user-level skills folder under $HOME

    def detected(self, home: Path) -> bool:
        return (home / self.marker_dir).is_dir()

    def target(self, home: Path) -> Path:
        return home / self.skills_dir / SKILL_NAME / "SKILL.md"


# Codex reads user skills from ~/.agents/skills (not ~/.codex/skills).
AGENTS = (
    Agent("claude", "Claude Code", ".claude", ".claude/skills"),
    Agent("codex", "Codex", ".codex", ".agents/skills"),
    Agent("bob", "IBM Bob", ".bob", ".bob/skills"),
)


@dataclass(frozen=True)
class Result:
    agent: Agent
    path: Path
    action: str  # installed | updated | unchanged | would-install | would-update | skipped


def skill_text() -> str:
    try:
        return (resources.files("ibmdoc") / "skill" / "SKILL.md").read_text(encoding="utf-8")
    except OSError as exc:
        raise SkillError(f"bundled SKILL.md is missing: {exc}") from exc


def select_agents(targets: list[str] | None, home: Path) -> list[Agent]:
    """Pick agents: explicit ``targets`` (or ``all``), else those detected under ``home``."""
    by_key = {a.key: a for a in AGENTS}
    if not targets:
        return [a for a in AGENTS if a.detected(home)]
    chosen: list[Agent] = []
    for t in targets:
        if t == "all":
            return list(AGENTS)
        if t not in by_key:
            raise SkillError(f"unknown target '{t}' (choose from: {', '.join(by_key)}, all)")
        if by_key[t] not in chosen:
            chosen.append(by_key[t])
    return chosen


def install(agents: list[Agent], home: Path, dry_run: bool = False) -> list[Result]:
    """Write SKILL.md for each agent. Only this skill's own file is touched."""
    text = skill_text()
    results: list[Result] = []
    for agent in agents:
        path = agent.target(home)
        existing = path.read_text(encoding="utf-8") if path.is_file() else None
        if existing == text:
            results.append(Result(agent, path, "unchanged"))
            continue
        updating = existing is not None
        if dry_run:
            results.append(Result(agent, path, "would-update" if updating else "would-install"))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        results.append(Result(agent, path, "updated" if updating else "installed"))
    return results
