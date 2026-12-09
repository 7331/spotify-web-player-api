from pathlib import Path
import re
import resource
import subprocess
import sys
import tomllib

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter

RULE_FILES = ("semgrep/house-rules.yaml", "semgrep/naming-rules.yaml")
KNOWN_BAD_FIXTURE = "semgrep/tests/known_bad.py"
KNOWN_GOOD_FIXTURE = "semgrep/tests/known_good.py"
BANNED_API_FIXTURE = "semgrep/tests/banned_api_bad.py"
BANNED_API_RULE_CODE = "TID251"
BANNED_NAME = re.compile(r"`([^`]+)` is banned")
RULE_ID = re.compile(r"^  - id: (\S+)$", re.MULTILINE)
SEMGREP_COMMAND = (
    "uvx",
    f"semgrep=={Path('semgrep/version.txt').read_text(encoding='utf-8').strip()}",
    "scan",
    *(argument for rule_file in RULE_FILES for argument in ("--config", rule_file)),
    "--metrics=off",
    "--strict",
    "--quiet",
    "--timeout",
    "60",
    "--json",
    "spotify_web_player_api",
    "tools",
    KNOWN_BAD_FIXTURE,
    KNOWN_GOOD_FIXTURE,
)
SEMGREP_TIMEOUT_SECONDS = 600
MESSAGE_PREVIEW_LENGTH = 200


class SemgrepPosition(BaseModel):
    model_config = ConfigDict(extra="ignore")

    line: int


class SemgrepFindingExtra(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message: str = ""


class SemgrepFinding(BaseModel):
    model_config = ConfigDict(extra="ignore")

    check_id: str
    path: str
    start: SemgrepPosition
    extra: SemgrepFindingExtra


class SemgrepError(BaseModel):
    model_config = ConfigDict(extra="ignore")

    error_type: JsonValue = Field(default="", validation_alias="type")
    path: str = ""
    message: JsonValue = ""


class SemgrepReport(BaseModel):
    model_config = ConfigDict(extra="ignore")

    results: list[SemgrepFinding]
    errors: list[SemgrepError]


class RuffFinding(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str
    message: str


def lift_stack_limit() -> None:
    _, hard_limit = resource.getrlimit(resource.RLIMIT_STACK)
    resource.setrlimit(resource.RLIMIT_STACK, (hard_limit, hard_limit))


def run_house_rules() -> SemgrepReport:
    lift_stack_limit()
    completed = subprocess.run(
        SEMGREP_COMMAND,
        capture_output=True,
        timeout=SEMGREP_TIMEOUT_SECONDS,
        check=False,
    )
    if not completed.stdout:
        sys.stderr.write(completed.stderr.decode(errors="replace"))
        raise SystemExit(completed.returncode or 1)
    return SemgrepReport.model_validate_json(completed.stdout)


def collect_rule_ids() -> set[str]:
    return {
        rule_id for rule_file in RULE_FILES for rule_id in RULE_ID.findall(Path(rule_file).read_text(encoding="utf-8"))
    }


def list_silent_banned_api_names() -> list[str]:
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    completed = subprocess.run(
        (
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "--select",
            BANNED_API_RULE_CODE,
            "--output-format",
            "json",
            BANNED_API_FIXTURE,
        ),
        capture_output=True,
        timeout=SEMGREP_TIMEOUT_SECONDS,
        check=False,
    )
    fired_names = {
        banned_name[1]
        for finding in TypeAdapter(list[RuffFinding]).validate_json(completed.stdout)
        if finding.code == BANNED_API_RULE_CODE and (banned_name := BANNED_NAME.search(finding.message)) is not None
    }
    return sorted(set(project["tool"]["ruff"]["lint"]["flake8-tidy-imports"]["banned-api"]) - fired_names)


def main() -> None:
    report = run_house_rules()
    silent_banned_api_names = list_silent_banned_api_names()
    silent_rule_ids = sorted(
        collect_rule_ids()
        - {
            finding.check_id.rsplit(".", maxsplit=1)[-1]
            for finding in report.results
            if finding.path == KNOWN_BAD_FIXTURE
        }
    )
    findings = [finding for finding in report.results if finding.path != KNOWN_BAD_FIXTURE]
    for finding in findings:
        print(
            f"{finding.path}:{finding.start.line} {finding.check_id}: {finding.extra.message[:MESSAGE_PREVIEW_LENGTH]}"
        )
    for error in report.errors:
        print(
            f"semgrep {str(error.error_type)[:MESSAGE_PREVIEW_LENGTH]} {error.path}: {str(error.message)[:MESSAGE_PREVIEW_LENGTH]}"
        )
    for silent_rule_id in silent_rule_ids:
        print(
            f"{silent_rule_id} finds nothing in {KNOWN_BAD_FIXTURE}: the rule no longer matches, or has no violation there"
        )
    for silent_name in silent_banned_api_names:
        print(f"banned-api entry {silent_name} finds nothing in {BANNED_API_FIXTURE}: add its violation there")
    print(
        f"house rules: {len(findings)} findings, {len(report.errors)} errors, {len(silent_rule_ids)} rules silent on "
        f"the known-bad file, {len(silent_banned_api_names)} silent banned-api entries"
    )
    sys.exit(1 if findings or report.errors or silent_rule_ids or silent_banned_api_names else 0)


if __name__ == "__main__":
    main()
