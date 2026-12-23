import tomllib
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_both_dependency_lists_match():
    project = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pinned = (BACKEND / "requirements.txt").read_text(encoding="utf-8").split()
    assert project["dependencies"] == pinned
