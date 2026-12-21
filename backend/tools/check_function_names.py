import ast
from collections.abc import Iterator
from pathlib import Path
import re
import sys

BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]
SCANNED_DIRECTORIES = ("spotify_web_player_api", "tools")
CLI_MODULE_STEM = re.compile(r"(.+_)?cli")
CLI_COMMAND_NAME = re.compile(r"run_[a-z0-9_]+_command")
CLI_COMMAND_DECORATOR_NAME = "command"
PREPOSITIONS_AFTER_A_VERB = frozenset({"for", "by"})
VERBS_THAT_TAKE_FOR = frozenset({"wait", "listen", "raise"})
ALLOWED_VERBS = frozenset(
    {
        "add",
        "build",
        "check",
        "collect",
        "configure",
        "create",
        "delete",
        "fetch",
        "find",
        "forget",
        "generate",
        "get",
        "has",
        "is",
        "iterate",
        "lift",
        "list",
        "load",
        "locate",
        "open",
        "parse",
        "pause",
        "pick",
        "play",
        "query",
        "read",
        "remove",
        "render",
        "require",
        "resolve",
        "resume",
        "run",
        "search",
        "seek",
        "send",
        "set",
        "skip",
        "update",
    }
)
EXEMPT_FUNCTION_NAMES = {
    "main": "the entry point of a script under tools",
}
ATTRIBUTE_DECORATOR_NAMES = frozenset({"property", "cached_property", "setter"})
KNOWN_BAD_UNUSED_VERB = "unspoken"
KNOWN_BAD_CLI_MODULE_PATH = BACKEND_DIRECTORY / "spotify_web_player_api" / "spotify" / "known_bad" / "cli.py"
KNOWN_BAD_CLI_SOURCE = (
    '@command_line.command("add")\ndef add_collection() -> None:\n    pass\n'
    "@command_line.command\ndef run_list_collections() -> None:\n    pass\n"
    '@command_line.command("drop")\ndef run_drop_command() -> None:\n    pass\n'
)
KNOWN_BAD_CLI_COMMAND_COUNT = 2
KNOWN_BAD_PREPOSITION_SOURCE = (
    "def delete_for_playlist() -> None:\n    pass\n"
    "def find_by_uri() -> None:\n    pass\n"
    "def delete_items_for_playlist() -> None:\n    pass\n"
    "def wait_for_device() -> None:\n    pass\n"
)
KNOWN_BAD_PREPOSITION_COUNT = 2
type FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


def iterate_functions(statements: list[ast.stmt], *, qualified_prefix: str) -> Iterator[tuple[str, FunctionNode]]:
    for statement in statements:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
            qualified_name = f"{qualified_prefix}{statement.name}"
            yield qualified_name, statement
            yield from iterate_functions(statement.body, qualified_prefix=f"{qualified_name}.")
        elif isinstance(statement, ast.ClassDef):
            yield from iterate_functions(statement.body, qualified_prefix=f"{qualified_prefix}{statement.name}.")


def find_expression_name(expression: ast.expr) -> str | None:
    if isinstance(expression, ast.Subscript | ast.Call):
        return find_expression_name(expression.value if isinstance(expression, ast.Subscript) else expression.func)
    if isinstance(expression, ast.Name):
        return expression.id
    if isinstance(expression, ast.Attribute):
        return expression.attr
    return None


def is_read_as_attribute(function: FunctionNode) -> bool:
    return any(find_expression_name(decorator) in ATTRIBUTE_DECORATOR_NAMES for decorator in function.decorator_list)


def list_union_members(annotation: ast.expr) -> list[ast.expr]:
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return list_union_members(annotation.left) + list_union_members(annotation.right)
    return [annotation]


def is_none_annotation(annotation: ast.expr) -> bool:
    return isinstance(annotation, ast.Constant) and annotation.value is None


def is_variable_length_tuple_annotation(annotation: ast.expr) -> bool:
    return (
        isinstance(annotation, ast.Subscript)
        and find_expression_name(annotation) == "tuple"
        and isinstance(annotation.slice, ast.Tuple)
        and len(annotation.slice.elts) == 2
        and isinstance(annotation.slice.elts[1], ast.Constant)
        and annotation.slice.elts[1].value is Ellipsis
    )


def is_list_annotation(annotation: ast.expr) -> bool:
    return find_expression_name(annotation) in {"list", "Sequence"} or is_variable_length_tuple_annotation(annotation)


def find_return_contract_problem(function: FunctionNode) -> str | None:
    verb = function.name.split("_", maxsplit=1)[0]
    members = [] if function.returns is None else list_union_members(function.returns)
    has_none_member = any(is_none_annotation(member) for member in members)
    if verb == "get" and (not members or has_none_member):
        return "get_ returns one thing or raises, so its return type has no None; a lookup that can miss is find_"
    if verb == "find" and (not has_none_member or len(members) < 2):
        return "find_ returns one thing or None, so its return type is `<thing> | None`; a lookup that raises is get_"
    if verb == "list" and (len(members) != 1 or not is_list_annotation(members[0])):
        return "list_ returns a list, a Sequence or a tuple of any length"
    if verb == "count" and (len(members) != 1 or find_expression_name(members[0]) != "int"):
        return "count_ returns an int"
    return None


def find_verb_problem(function: FunctionNode) -> str | None:
    first_word = function.name.split("_", maxsplit=1)[0]
    if first_word in ALLOWED_VERBS:
        return None
    return (
        f"starts with `{first_word}`, which is not a verb in ALLOWED_VERBS: name it verb plus object, "
        "or add the verb to tools/check_function_names.py"
    )


def iterate_named_functions(module: ast.Module) -> Iterator[tuple[str, FunctionNode]]:
    for qualified_name, function in iterate_functions(module.body, qualified_prefix=""):
        is_dunder = function.name.startswith("__") and function.name.endswith("__")
        if not (is_dunder or function.name in EXEMPT_FUNCTION_NAMES or is_read_as_attribute(function)):
            yield qualified_name, function


def is_cli_command(function: FunctionNode) -> bool:
    return any(
        isinstance(callee := decorator.func if isinstance(decorator, ast.Call) else decorator, ast.Attribute)
        and callee.attr == CLI_COMMAND_DECORATOR_NAME
        for decorator in function.decorator_list
    )


def find_cli_command_name_problem(module_path: Path, *, function: FunctionNode) -> str | None:
    if not CLI_MODULE_STEM.fullmatch(module_path.stem) or not is_cli_command(function):
        return None
    if CLI_COMMAND_NAME.fullmatch(function.name):
        return None
    return "is a CLI command: a function a typer .command decorates in a cli module is named run_<command>_command"


def find_verb_into_preposition_problem(function: FunctionNode) -> str | None:
    match function.name.split("_", maxsplit=2):
        case [verb, preposition, *_] if preposition in PREPOSITIONS_AFTER_A_VERB and not (
            preposition == "for" and verb in VERBS_THAT_TAKE_FOR
        ):
            return (
                f"runs its verb into `{preposition}`, which says who or how and never what: "
                f"name the object between them ({verb}_<object>_{preposition}_...)"
            )
        case _:
            return None


def list_function_problems(module_path: Path, *, module: ast.Module) -> list[str]:
    relative_path = module_path.relative_to(BACKEND_DIRECTORY)
    return [
        f"{relative_path}:{function.lineno} {qualified_name} {problem}"
        for qualified_name, function in iterate_named_functions(module)
        for problem in (
            find_verb_problem(function),
            find_cli_command_name_problem(module_path, function=function),
            find_verb_into_preposition_problem(function),
            find_return_contract_problem(function),
        )
        if problem is not None
    ]


def list_unused_verbs(*, allowed_verbs: frozenset[str], used_verbs: set[str]) -> list[str]:
    return sorted(allowed_verbs - used_verbs)


def list_known_bad_fixture_problems(*, used_verbs: set[str]) -> list[str]:
    passing_unused_verbs = (
        []
        if KNOWN_BAD_UNUSED_VERB
        in list_unused_verbs(allowed_verbs=ALLOWED_VERBS | {KNOWN_BAD_UNUSED_VERB}, used_verbs=used_verbs)
        else [f"the unused verb rule passes its known-bad verb `{KNOWN_BAD_UNUSED_VERB}`"]
    )
    cli_command_problems = [
        problem
        for _, function in iterate_named_functions(ast.parse(KNOWN_BAD_CLI_SOURCE))
        if (problem := find_cli_command_name_problem(KNOWN_BAD_CLI_MODULE_PATH, function=function)) is not None
    ]
    passing_cli_commands = (
        []
        if len(cli_command_problems) == KNOWN_BAD_CLI_COMMAND_COUNT
        else [f"the CLI command rule finds {len(cli_command_problems)} misnamed commands in its known-bad module"]
    )
    preposition_problems = [
        problem
        for _, function in iterate_named_functions(ast.parse(KNOWN_BAD_PREPOSITION_SOURCE))
        if (problem := find_verb_into_preposition_problem(function)) is not None
    ]
    passing_prepositions = (
        []
        if len(preposition_problems) == KNOWN_BAD_PREPOSITION_COUNT
        else [f"the preposition rule finds {len(preposition_problems)} misnamed functions in its known-bad module"]
    )
    return [*passing_unused_verbs, *passing_cli_commands, *passing_prepositions]


def main() -> None:
    module_paths = sorted(
        module_path
        for scanned_directory in SCANNED_DIRECTORIES
        for module_path in (BACKEND_DIRECTORY / scanned_directory).rglob("*.py")
    )
    modules = {module_path: ast.parse(module_path.read_text(encoding="utf-8")) for module_path in module_paths}
    used_verbs = {
        function.name.split("_", maxsplit=1)[0]
        for module in modules.values()
        for _, function in iterate_named_functions(module)
    }
    problems = [
        *(
            problem
            for module_path, module in modules.items()
            for problem in list_function_problems(module_path, module=module)
        ),
        *(
            f"`{verb}` is in ALLOWED_VERBS and starts no function: delete it from tools/check_function_names.py"
            for verb in list_unused_verbs(allowed_verbs=ALLOWED_VERBS, used_verbs=used_verbs)
        ),
        *list_known_bad_fixture_problems(used_verbs=used_verbs),
    ]
    for problem in problems:
        print(problem)
    print(f"function names: {len(module_paths)} modules, {len(problems)} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
