from dataclasses import dataclass
from pathlib import Path


class SkillValidationError(RuntimeError):
    pass


REQUIRED_SKILL_SECTIONS = (
    "## Clarification",
    "## Source Ownership",
    "## Tool Sequence",
    "## Factuality",
    "## Failure Handling",
    "## Structured Output",
)


@dataclass(frozen=True)
class Skill:
    name: str
    instructions: str


class SkillLoader:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> Skill:
        try:
            content = self._path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SkillValidationError("trip-planner skill is unavailable") from exc
        missing = [section for section in REQUIRED_SKILL_SECTIONS if section not in content]
        if missing:
            raise SkillValidationError("trip-planner skill is missing required sections")
        return Skill(name="trip-planner", instructions=content)
