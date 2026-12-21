import ast
from pathlib import Path
import re
import sys

BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]
PACKAGE_DIRECTORY = BACKEND_DIRECTORY / "spotify_web_player_api"
MODEL_MODULE_STEM = re.compile(r"(.+_)?schemas")
PROCESS_CLOCK_ATTRIBUTES = frozenset(
    {
        ("datetime", "now"),
        ("datetime", "utcnow"),
        ("datetime", "today"),
        ("date", "today"),
        ("time", "time"),
        ("time", "time_ns"),
        ("time", "monotonic"),
    }
)
KNOWN_BAD_SOURCE = (
    "def read_age(created_at):\n    return datetime.now(UTC) - created_at\n"
    "def read_stamp():\n    return time.time()\n"
    "def read_day():\n    return datetime.date.today()\n"
    "def read_given_age(created_at, *, now):\n    return now - created_at\n"
)
KNOWN_BAD_CLOCK_READ_COUNT = 3


def list_clock_read_lines(module: ast.Module) -> list[int]:
    return sorted(
        node.lineno
        for node in ast.walk(module)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name | ast.Attribute)
        and ((node.value.id if isinstance(node.value, ast.Name) else node.value.attr), node.attr)
        in PROCESS_CLOCK_ATTRIBUTES
    )


def main() -> None:
    problems = [
        f"{module_path.relative_to(BACKEND_DIRECTORY).as_posix()}:{line_number} reads the process clock: a model "
        f"holds fields and behaviour over its own fields, so the client or service reads the clock and passes it in"
        for module_path in sorted(PACKAGE_DIRECTORY.rglob("*.py"))
        if MODEL_MODULE_STEM.fullmatch(module_path.stem)
        for line_number in list_clock_read_lines(ast.parse(module_path.read_text(encoding="utf-8")))
    ]
    if len(list_clock_read_lines(ast.parse(KNOWN_BAD_SOURCE))) != KNOWN_BAD_CLOCK_READ_COUNT:
        problems.append("the rule no longer finds exactly the clock reads in its known-bad source")
    for problem in problems:
        print(problem)
    print(f"clock reads: {len(problems)} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
