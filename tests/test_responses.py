from annotationlib import Format, get_annotations
import inspect
from pathlib import Path
import re
import shlex
from typing import override
from unittest import TestCase

from pydantic import TypeAdapter
from pydantic_core import to_json
import typer

from spotify_web_player_api.catalogue.service import CatalogueService
from spotify_web_player_api.cli import command_line
from spotify_web_player_api.library.service import LibraryService
from spotify_web_player_api.player.service import PlayerService

SERVICES = (CatalogueService, LibraryService, PlayerService)
STEPS_OF_OTHER_METHODS = {"fetch_resource", "send_to_device"}
EXAMPLE = re.compile(
    r"^### `(?P<method>\w+\.\w+)\([^`]*\)`\n\nReturns `(?P<returned>[^`]+)`"
    r"(?:(?!^###? ).)*?^```sh\n(?P<command>[^\n]+)\n```\n\n^```json\n(?P<answer>.*?)\n```$",
    re.DOTALL | re.MULTILINE,
)


class ResponsesTest(TestCase):
    """Holds docs/responses.md against the models, the services and the command line."""

    @override
    def setUp(self) -> None:
        page = (Path(__file__).parents[1] / "docs/responses.md").read_text()
        self.examples = list(EXAMPLE.finditer(page))
        self.methods = {
            f"{service.__name__}.{name}": method
            for service in SERVICES
            for name, method in vars(service).items()
            if inspect.iscoroutinefunction(method)
            and name not in STEPS_OF_OTHER_METHODS
            and get_annotations(method)["return"] is not None
        }

    def test_every_method_that_returns_something_has_one_example(self) -> None:
        self.assertCountEqual([example["method"] for example in self.examples], self.methods)

    def test_every_answer_is_what_the_command_line_prints_for_its_model(self) -> None:
        for example in self.examples:
            with self.subTest(method=example["method"]):
                method = self.methods[example["method"]]
                self.assertEqual(example["returned"], get_annotations(method, format=Format.STRING)["return"])
                answer = TypeAdapter(get_annotations(method)["return"]).validate_json(example["answer"])
                self.assertEqual(to_json(answer, by_alias=False, indent=2).decode(), example["answer"])

    def test_every_command_exists_and_calls_its_method(self) -> None:
        commands = typer.main.get_group(command_line).commands
        for example in self.examples:
            with self.subTest(command=example["command"]):
                service, _, method = example["method"].partition(".")
                program = "uv run spotify-web-player-api "
                if service != "CatalogueService":
                    program += "--session-cookie-file ~/.spotify-cookie "
                self.assertTrue(example["command"].startswith(program))
                name, *arguments = shlex.split(example["command"].removeprefix(program))
                commands[name].make_context(name, arguments)
                if (callback := commands[name].callback) is None:
                    self.fail("The command runs nothing")
                self.assertIn(f"{service}(spotify_client=client).{method}(", inspect.getsource(callback))
