from pathlib import Path
import pkgutil
import re
import subprocess
from tempfile import TemporaryDirectory
import tomllib
from unittest import TestCase

PROJECT_DIRECTORY = Path(__file__).parents[1]
SOMETIMES_DEFINED = """
import random

if random.random() > 0.5:
    sometimes = "yes"
"""
TYPE_ERRORS = """
import random
from typing import cast

from incomplete import sometimes


class Parent:
    def get_number(self) -> int:
        return 1


class Child(Parent):
    def get_number(self) -> int:
        return 2


class Partial:
    if random.random() > 0.5:
        enabled = True


def check_incorrect_type(value: bytes) -> None:
    if value[0] != b"x":
        raise ValueError(value)


def read_missing(names: list) -> str:
    if random.random() > 0.5:
        text = str(Partial.enabled)
    return text


def get_text(value: int) -> str:
    return cast(str, value)


def read_ignored() -> int:
    return unknown  # ty: ignore


def get_extra_ignore() -> int:
    return 1  # ty: ignore[invalid-explicit-return]
"""


class LintRulesTest(TestCase):
    """A misspelled or renamed rule switches itself off without a word, so each one has to fire on bad code here."""

    def read_findings(self, command: list[str], *, source: str | None = None) -> str:
        completed = subprocess.run(
            [PROJECT_DIRECTORY / ".venv/bin" / command[0], *command[1:]],
            cwd=PROJECT_DIRECTORY,
            input=source,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 1, completed.stderr)
        return completed.stdout

    def test_every_banned_api_is_reported(self) -> None:
        project = tomllib.loads((PROJECT_DIRECTORY / "pyproject.toml").read_text())
        banned = set(project["tool"]["ruff"]["lint"]["flake8-tidy-imports"]["banned-api"])
        for path in banned:
            if "." in path:
                pkgutil.resolve_name(path)
        source = "".join(
            f"from {package} import {name}\n" if package else f"import {name}\n"
            for package, _, name in (path.rpartition(".") for path in banned)
        )
        findings = self.read_findings(["ruff", "check", "--output-format=concise", "-"], source=source)
        self.assertEqual(set(re.findall(r"TID251 `([^`]+)` is banned", findings)), banned)

    def test_every_strict_type_rule_is_reported(self) -> None:
        project = tomllib.loads((PROJECT_DIRECTORY / "pyproject.toml").read_text())
        rules = {name for name, level in project["tool"]["ty"]["rules"].items() if level == "error"}
        with TemporaryDirectory(dir=PROJECT_DIRECTORY) as folder:
            (Path(folder) / "incomplete.py").write_text(SOMETIMES_DEFINED)
            (Path(folder) / "sample.py").write_text(TYPE_ERRORS)
            findings = self.read_findings(
                ["ty", "check", "--output-format=concise", "--extra-search-path", folder, f"{folder}/sample.py"]
            )
        self.assertLessEqual(rules, set(re.findall(r"error\[([a-z-]+)\]", findings)))
