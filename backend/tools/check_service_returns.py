import ast
from pathlib import Path
import re
import sys

BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]
PACKAGE_DIRECTORY = BACKEND_DIRECTORY / "spotify_web_player_api"
SERVICE_MODULE_STEM = re.compile(r"(.+_)?(service|client)")
KNOWN_BAD_SOURCE = (
    "def read_pair() -> tuple[str, int]:\n    return ('', 0)\n"
    "def read_mapping() -> dict[str, int]:\n    return {}\n"
    "def read_optional_pair() -> tuple[str, int] | None:\n    return None\n"
    "def read_names() -> tuple[str, ...]:\n    return ()\n"
    "def read_model() -> list[str]:\n    return []\n"
)
KNOWN_BAD_FUNCTION_NAMES = {"read_pair", "read_mapping", "read_optional_pair"}


def is_unnamed_bundle(annotation: ast.AST) -> bool:
    match annotation:
        case ast.Subscript(value=ast.Name(id="tuple"), slice=ast.Tuple(elts=[_, ast.Constant(value=last_member)])):
            return last_member is not Ellipsis
        case ast.Subscript(value=ast.Name(id="tuple" | "dict")):
            return True
        case _:
            return False


def collect_unnamed_bundle_returns(module: ast.Module) -> set[str]:
    return {
        node.name
        for node in ast.walk(module)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.returns is not None
        and any(is_unnamed_bundle(annotation) for annotation in ast.walk(node.returns))
    }


def main() -> None:
    problems = [
        f"{module_path.relative_to(BACKEND_DIRECTORY).as_posix()}:{function_name} returns a fixed-length tuple or a "
        f"dict: a service or client returns a typed model, so name the parts"
        for module_path in sorted(PACKAGE_DIRECTORY.rglob("*.py"))
        if SERVICE_MODULE_STEM.fullmatch(module_path.stem)
        for function_name in sorted(collect_unnamed_bundle_returns(ast.parse(module_path.read_text(encoding="utf-8"))))
    ]
    if collect_unnamed_bundle_returns(ast.parse(KNOWN_BAD_SOURCE)) != KNOWN_BAD_FUNCTION_NAMES:
        problems.append("the rule no longer finds exactly the unnamed bundles in its known-bad source")
    for problem in problems:
        print(problem)
    print(f"service returns: {len(problems)} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
