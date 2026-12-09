import ast
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "spotify_web_player_api"
PACKAGE_ROOT_FILE_NAMES = frozenset({"__main__", "cli"})
LIFESPAN_FILE_NAMES = frozenset({"command", "composition"})
DOMAIN_FILE_KINDS = frozenset({"cli", "schemas", "service"})
INFRASTRUCTURE_FILE_KINDS = frozenset({"authentication", "client", "schemas"})
KNOWN_GOOD_PATHS = (
    "spotify_web_player_api/cli.py",
    "spotify_web_player_api/lifespan/__init__.py",
    "spotify_web_player_api/lifespan/composition.py",
    "spotify_web_player_api/lifespan/lifespan.md",
    "spotify_web_player_api/spotify/radio/__init__.py",
    "spotify_web_player_api/spotify/radio/radio.md",
    "spotify_web_player_api/spotify/radio/service.py",
    "spotify_web_player_api/spotify/radio/stations_service.py",
    "spotify_web_player_api/infrastructure/lyrics.py",
    "spotify_web_player_api/infrastructure/spotify_api/__init__.py",
    "spotify_web_player_api/infrastructure/spotify_api/spotify_api.md",
    "spotify_web_player_api/infrastructure/spotify_api/connect_client.py",
)
KNOWN_BAD_PROBLEM_STARTS = {
    "spotify_web_player_api/helpers.py": "spotify_web_player_api/helpers.py is not a file its directory lists",
    "spotify_web_player_api/lifespan/resources.py": (
        "spotify_web_player_api/lifespan/resources.py is not a file its directory lists"
    ),
    "spotify_web_player_api/spotify/stray_service.py": (
        "spotify_web_player_api/spotify/stray_service.py sits beside the packages"
    ),
    "spotify_web_player_api/spotify/radio/errors.py": (
        "spotify_web_player_api/spotify/radio/errors.py is not one of the file kinds"
    ),
    "spotify_web_player_api/spotify/radio/stations/__init__.py": (
        "spotify_web_player_api/spotify/radio/stations is a package inside a package"
    ),
    "spotify_web_player_api/spotify/radio/notes.md": (
        "spotify_web_player_api/spotify/radio/notes.md is not the folder's note"
    ),
    "spotify_web_player_api/spotify/podcasts/__init__.py": "spotify_web_player_api/spotify/podcasts has no podcasts.md",
    "spotify_web_player_api/spotify/podcasts/schemas.py": (
        "spotify_web_player_api/spotify/podcasts/schemas.py has an empty body"
    ),
    "spotify_web_player_api/infrastructure/spotify_api/types.py": (
        "spotify_web_player_api/infrastructure/spotify_api/types.py is not one of the file kinds"
    ),
}


def is_file_of_kind(module_path: Path, *, allowed_kinds: frozenset[str]) -> bool:
    return module_path.stem == "__init__" or any(
        module_path.stem == kind or module_path.stem.endswith(f"_{kind}") for kind in allowed_kinds
    )


def list_listed_directory_problems(
    directory: Path, *, backend_directory: Path, allowed_names: frozenset[str]
) -> list[str]:
    return [
        f"{module_path.relative_to(backend_directory)} is not a file its directory lists "
        f"({', '.join(sorted(allowed_names))}): move it into the package it belongs to"
        for module_path in sorted(directory.glob("*.py"))
        if module_path.stem != "__init__" and module_path.stem not in allowed_names
    ]


def list_note_problems(package_directory: Path, *, backend_directory: Path) -> list[str]:
    note_name = f"{package_directory.name}.md"
    missing = (
        []
        if (package_directory / note_name).exists()
        else [
            (
                f"{package_directory.relative_to(backend_directory)} has no {note_name}: a package says what it owns "
                f"in one or two plain paragraphs"
            )
        ]
    )
    stray = [
        f"{note_path.relative_to(backend_directory)} is not the folder's note: a package holds {note_name} and no "
        f"other Markdown"
        for note_path in sorted(package_directory.glob("*.md"))
        if note_path.name != note_name
    ]
    return [*missing, *stray]


def list_group_problems(
    group_directory: Path,
    *,
    backend_directory: Path,
    allowed_kinds: frozenset[str],
    allows_modules_beside_packages: bool,
) -> list[str]:
    problems = (
        []
        if allows_modules_beside_packages
        else [
            f"{module_path.relative_to(backend_directory)} sits beside the packages: move it into the package it "
            f"belongs to"
            for module_path in sorted(group_directory.glob("*.py"))
            if module_path.stem != "__init__"
        ]
    )
    for package_directory in sorted(path for path in group_directory.iterdir() if (path / "__init__.py").exists()):
        problems.extend(
            f"{nested_directory.relative_to(backend_directory)} is a package inside a package: packages are flat "
            f"siblings"
            for nested_directory in sorted(path.parent for path in package_directory.glob("*/__init__.py"))
        )
        problems.extend(
            f"{module_path.relative_to(backend_directory)} is not one of the file kinds "
            f"({', '.join(sorted(allowed_kinds))}): name it <kind>.py or <feature>_<kind>.py; errors and enums sit "
            f"in schemas.py or beside the class that raises them"
            for module_path in sorted(package_directory.glob("*.py"))
            if not is_file_of_kind(module_path, allowed_kinds=allowed_kinds)
        )
        problems.extend(list_note_problems(package_directory, backend_directory=backend_directory))
    return problems


def list_empty_module_problems(package_directory: Path, *, backend_directory: Path) -> list[str]:
    return [
        f"{module_path.relative_to(backend_directory)} has an empty body: a file exists only when something runs, "
        f"opens or raises through it, so delete it (__init__.py marks a package and is not a module here)"
        for module_path in sorted(package_directory.rglob("*.py"))
        if module_path.stem != "__init__" and not ast.parse(module_path.read_text(encoding="utf-8")).body
    ]


def list_layout_problems(backend_directory: Path) -> list[str]:
    package_directory = backend_directory / PACKAGE_NAME
    return [
        *list_listed_directory_problems(
            package_directory, backend_directory=backend_directory, allowed_names=PACKAGE_ROOT_FILE_NAMES
        ),
        *list_listed_directory_problems(
            package_directory / "lifespan", backend_directory=backend_directory, allowed_names=LIFESPAN_FILE_NAMES
        ),
        *list_note_problems(package_directory / "lifespan", backend_directory=backend_directory),
        *list_group_problems(
            package_directory / "spotify",
            backend_directory=backend_directory,
            allowed_kinds=DOMAIN_FILE_KINDS,
            allows_modules_beside_packages=False,
        ),
        *list_group_problems(
            package_directory / "infrastructure",
            backend_directory=backend_directory,
            allowed_kinds=INFRASTRUCTURE_FILE_KINDS,
            allows_modules_beside_packages=True,
        ),
        *list_empty_module_problems(package_directory, backend_directory=backend_directory),
    ]


def list_known_bad_fixture_problems() -> list[str]:
    with TemporaryDirectory() as fixture_directory:
        for relative_path in (*KNOWN_GOOD_PATHS, *KNOWN_BAD_PROBLEM_STARTS):
            fixture_path = Path(fixture_directory) / relative_path
            fixture_path.parent.mkdir(parents=True, exist_ok=True)
            fixture_path.write_text(
                "" if relative_path in KNOWN_BAD_PROBLEM_STARTS or fixture_path.stem == "__init__" else "FILLED = 1\n",
                encoding="utf-8",
            )
        found = list_layout_problems(Path(fixture_directory))
    expected = list(KNOWN_BAD_PROBLEM_STARTS.values())
    missing = [
        f"the layout rules miss their known-bad case: {problem_start}"
        for problem_start in expected
        if not any(problem.startswith(problem_start) for problem in found)
    ]
    unexpected = [
        f"the layout rules flag a known-good layout: {problem}"
        for problem in found
        if not any(problem.startswith(problem_start) for problem_start in expected)
        and "has an empty body" not in problem
    ]
    return [*missing, *unexpected]


def main() -> None:
    problems = [*list_layout_problems(BACKEND_DIRECTORY), *list_known_bad_fixture_problems()]
    for problem in problems:
        print(problem)
    print(f"file kinds: {len(problems)} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
