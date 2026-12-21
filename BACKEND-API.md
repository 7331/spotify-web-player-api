# Backend API

`backend/` is an async Python 3.15 client library for Spotify's web player API, on httpx and Pydantic, with a typer CLI and uv. Other apps import it. It is not a service: nothing listens, nothing is deployed, and nothing is stored. Each business domain is one package. Each external system has one thin layer. The rules are Portal's backend rules as they stood on 2026-12-09, and `AGENTS.md` lists what this repository dropped or changed because it is a library.

Sources for the layout: [fastapi-best-practices](https://github.com/zhanymkanov/fastapi-best-practices), [Polar](https://github.com/polarsource/polar/tree/main/server/polar), and Cosmic Python's [service layer](https://www.cosmicpython.com/book/chapter_04_service_layer.html).

## Directory tree

```
.
  BACKEND-API.md                 this file
  LICENSE                        GPL-3.0, the licence of the project this one derives from
  .pre-commit-config.yaml        every gate, run by prek
  .github/                       CI, the title check, Dependabot, issue forms, the `main` ruleset
  backend/
    pyproject.toml               dependencies, tool settings, import-linter contracts
    semgrep/                     structural and naming rules ruff can't express, tests/ with a violation of each
    ty_fixture/                  a violation of each ty rule set to error
    vulture_whitelist.py         names only reached at runtime
    tools/                       the gate scripts
    spotify_web_player_api/
      __init__.py                the public API: open_spotify_services, the models it returns, the errors it raises
      __main__.py cli.py         `python -m spotify_web_player_api`: the typer entry point
      lifespan/                  SpotifyServices and open_spotify_services: the one place that opens the connection
      spotify/
        catalogue/               public data: search, tracks, albums, artists, playlists, credits
        library/                 signed in: the profile, your playlists, liked tracks
        playlists/               signed in: create, edit and delete playlists
        player/                  signed in: devices, playback state, remote control
      infrastructure/
        spotify_api/             the web player's token flow, its persisted GraphQL queries, its playlist and player services
  e2e/                           end-to-end flows against live Spotify, run by hand
```

Packages under `infrastructure/` and `spotify/` are flat siblings, never nested. No module sits beside the domain packages. Under `infrastructure/`, an external API small enough for one file is one module (`infrastructure/<name>.py`: its models, its errors and its client together), and a big one is a package, as `spotify_api` is. A big domain splits into sibling packages. A domain's `cli.py` sits beside its `service.py`, so one feature lives in one folder.

Every package under `spotify/` and `infrastructure/`, and `lifespan/`, holds one `<folder>.md`: one or two plain paragraphs that say what the package owns and the rules someone would break without them. No bullet lists and no headings. No other Markdown lives inside the importable package. `tools/check_file_kinds.py` holds the layout, the file kinds and the notes.

## Import direction

```
cli  →  lifespan  →  spotify/<domain>  →  infrastructure/spotify_api
```

import-linter holds it: an entry point may import the wiring, the wiring the domains, a domain the connection package, never the other way. Domains under `spotify/` import each other without cycles; `library`, `playlists` and `player` use `catalogue`'s reference resolving and paging. The one edge the contract ignores is a domain's `cli.py` importing `lifespan/command.py`, which opens the services for a command. A second contract keeps every `cli.py` off the clients and the authenticator: a command reaches Spotify only through a service.

A calling app imports from `spotify_web_player_api` only. A name that is missing there is added to `__init__.py`, not imported from a deeper module.

## State

The library keeps nothing on disk and reads no environment variable. It has no module-level state. The open `SpotifyServices` hold, in memory:

- one `httpx.AsyncClient` (HTTP/2, one connection pool);
- one `WebPlayerSession`: the web player build (its version, the persisted query hashes, the secret its one-time passwords come from) and one access token with its client token;
- the session cookie, when the caller gave one. It is sent to the token endpoint only.

Closing them drops all three. Two opened sets share nothing. A player call opens its own websocket and closes it before it returns.

## A domain package

```
spotify_web_player_api/spotify/<domain>/
  <domain>.md        what the domain owns, in one or two plain paragraphs
  schemas.py         what the service returns that is not already a wire model (frozen models), and its closed value sets
  service.py         <Domain>Service: use cases, the only thing other code calls, and the errors it raises
  cli.py             CLI commands for this domain
```

A file exists only when something runs, opens or raises through it, and an empty module is refused. There is no `errors.py`, `enums.py` or `types.py`, and no catch-all `adapters.py`, `utils.py` or `helpers.py`: an enum sits in `schemas.py`, and an error class sits beside the class that raises it. A file is named after what it implements: `<kind>.py` or `<feature>_<kind>.py`, which `tools/check_file_kinds.py` holds every domain and infrastructure package to.

- The service holds the use cases and is the domain's public API. A big service splits by use case into `<feature>_service.py` files in the same domain, never into a new layer.
- Logic lives on the class that owns it, not in loose module functions: a helper that needs no instance is a `@staticmethod` or `@classmethod` of its service or client (`CatalogueService.resolve_resource_uri`), and a factory is a classmethod named `open`. A trivial one-liner is written inline, not wrapped in a method it is the only caller of. A function several classes share stays a module function in the module that owns its subject (`parse_response` in `schemas.py`).
- The service gets what it needs through its constructor, by keyword. It never reads module globals, so it runs the same in an app, a worker loop and a CLI command. `open_spotify_services` in `lifespan/composition.py` opens the connection once and builds every service on it.
- A service returns typed models. A fixed-length tuple or a dict return is a missing model (`tools/check_service_returns.py`, which holds the clients to it too).
- The service owns domain decisions: what counts as a reference to a track, how a list is paged. CLI commands parse input, call one service method and print the result or the error.
- The service takes a share link, a `spotify:` URI or a bare identifier, and resolves it once, at its edge. Below the service everything is a URI.

### Starting a new domain

A new feature area is a new sibling domain, not new methods on an existing service.

1. Pick its place in the import-linter `layers` contract. It may import only what sits below it.
2. Create `spotify_web_player_api/spotify/<domain>/service.py` and `<domain>.md`.
3. Add the service to `SpotifyServices` and build it in `open_spotify_services`.
4. Add `cli.py` when a command needs it, and add its typer app in `spotify_web_player_api/cli.py`.
5. Add `schemas.py` only when the service returns a shape no wire model already is.
6. Export the service, its models and its errors from `spotify_web_player_api/__init__.py`.

## The connection package

```
spotify_web_player_api/infrastructure/spotify_api/
  spotify_api.md     what the package owns, in two plain paragraphs
  authentication.py  WebPlayerAuthenticator: the web player build, the token flow, and the session it holds
  client.py          SpotifyApiClient: one method per persisted query and playlist change, typed arguments, returns models
  connect_client.py  SpotifyConnectClient: the player's websocket, device list and commands
  schemas.py         request and response bodies as Pydantic models, parse_response, SpotifyApiError and its cases,
                     and SpotifyApiOperation: the persisted queries this client sends, and which need a login
```

- httpx is the one HTTP client. `SpotifyApiClient.open` opens one `httpx.AsyncClient` with default headers and an explicit `httpx.Timeout`, and every class that holds it calls it `self.http_client`. The player's websocket is the one thing httpx cannot do; `websockets` opens it.
- A value only one module builds and reads sits in that module: `WebPlayerBuild`, `WebPlayerCredentials` and `WebPlayerSession` beside the authenticator, `ConnectConnection` beside the connect client.
- The client method is the contract. It is named after Spotify's operation (`search_desktop` sends `searchDesktop`), maps statuses to exceptions and returns a model. Callers never see `httpx.Response` or raw dicts.
- A response model flattens Spotify's nested GraphQL with `AliasPath`, so a caller reads `track.album.name`, not `track.albumOfTrack.name`. Wire names appear only in aliases. Response models ignore fields they do not name: Spotify adds fields weekly.
- A resource that may be missing is a union discriminated on `__typename`. The missing member raises `SpotifyApiNotFoundError` from `get_found()`, so no caller checks a type.
- Credentials live in the authenticator, never in a caller. One lock guards the session, so parallel callers open or renew it once. The token is renewed inside the first call that finds it within 60 seconds of expiry.
- A login is one cookie, `sp_dc`, sent with the token request. It turns the same request into a signed-in token; nothing else changes. An operation that needs a login says so on `SpotifyApiOperation.needs_login`, and raises `SpotifyApiLoginError` before any request when there is no cookie. A cookie Spotify answers with an anonymous token raises the same error.
- Playlist creation, renaming and deletion are not GraphQL: they post change lists to `spclient.wg.spotify.com/playlist/v2`. Deleting a playlist removes it from the account's root list, as the web player does.
- A player call opens `wss://dealer.spotify.com`, reads the connection identifier from its first message, registers a hidden observer device with it, and gets the cluster (devices, active device, player state) back. Commands post to `connect-state/v1` from that controller to the target device. The observer is deleted and the websocket closed when the call ends.
- Recovery is bounded, in `WebPlayerAuthenticator.send_authorized`: a 401 (token refused) or a 412 (query hash refused) drops the session, opens a new one and resends once. A change that was refused with a 401 was not applied, so resending it is safe. A new session first tries the build it already holds and reloads the web player only when the token endpoint refuses it (`open_session`).
- A query hash that is not in the main script is looked up once, by downloading the player's other script chunks, eight at a time.
- Retries: `httpx.AsyncHTTPTransport(retries=2)` retries a failed connect ([transports](https://www.python-httpx.org/advanced/transports/)). Nothing else is retried. A 429 raises `SpotifyApiRateLimitedError` with `retry_after_seconds`, and the calling app decides whether to wait.
- Tokens and the one-time password secret are `SecretStr`. They never appear in an error message.

## Errors

The library writes no logs. It raises, and the calling app logs.

- Every error is a `SpotifyApiError`: one root, so one `except` catches the library. The cases Spotify causes sit in `infrastructure/spotify_api/schemas.py`; a refusal a domain decides (`InvalidSpotifyReferenceError`, `NoPlayerDeviceError`) is a subclass defined beside the service that raises it. A network failure leaves as httpx's own `httpx.TransportError`.
- An error message is a fixed sentence. It never copies exception text or a response body. A value a caller needs travels as an attribute (`status_code`, `retry_after_seconds`).
- `SpotifyApiResponseError` and `SpotifyApiWebPlayerError` mean Spotify changed its answers or its web player, and this package needs a fix. `AGENTS.md` says where to look.

## CLI

One entry point, `python -m spotify_web_player_api` (and `spotify-web-player-api` in `[project.scripts]`), built on typer. A domain's commands live in its `cli.py` and are added in `spotify_web_player_api/cli.py`. A command function is named `run_<command>_command`, after the typer command it serves (`run_album_tracks_command` for `album-tracks`). A command calls `render_use_case` from `lifespan/command.py`, which opens the services, calls one method and prints the result as JSON on stdout. A known error prints one line on stderr and exits 1. The root option `--session-cookie-file` names a file holding the cookie: a secret is never a command argument.

## Python and async

Python 3.15 everywhere: `.python-version`, `requires-python`, ruff's `target-version` and ty, bumped together in one change.

Every I/O path is `async`. Ruff's `ASYNC` rules catch blocking calls inside `async def`. "Banned" in this document means ruff's banned-api list (`[tool.ruff.lint.flake8-tidy-imports.banned-api]` in `backend/pyproject.toml`) refuses it.

- Parallel calls go through `asyncio.TaskGroup`, which cancels the others when one fails. `asyncio.gather` is banned.
- Deadlines wrap the whole operation in `async with asyncio.timeout(...)`. `asyncio.wait_for` is banned.
- JSON goes through Pydantic's `model_validate_json`, `model_dump_json` and `TypeAdapter`. The standard library `json` is banned.
- The library never starts an event loop: the calling app owns it. The CLI is the one async entry point and starts with `uvloop.run(...)`. `asyncio.run`, `asyncio.set_event_loop_policy` and `uvloop.install` are banned.
- The library has no blocking work. `asyncio.to_thread` is banned and semgrep refuses `run_in_executor(None, ...)`.
- `os.environ` and `os.getenv` are banned: a value a caller may change is a keyword argument of `open`.

## Conventions

- Exceptions propagate. Catch only a known error you can name. A raised error never copies exception text.
- A parameter is optional only when the domain has no value for it.
- Models we build go through keyword constructors, which ty checks. `model_validate_json` reads only data from outside (Spotify's answers), so nothing uses `from_attributes`. JSON is never parsed with `isinstance` checks.
- No `model_copy(update=...)`, because neither ty nor Pydantic checks the update dict. No call-site `include=` or `exclude=` on output. A different shape is a different model.
- No type dispatch on our own classes. The behaviour lives on the class as a method or property, or Pydantic's discriminator picks the class ([Replace Conditional with Polymorphism](https://refactoring.com/catalog/replaceConditionalWithPolymorphism.html)). `assert` is banned (ruff `S101`).
- Grouped values are frozen Pydantic models (`ConfigDict(frozen=True)`). Dataclasses and NamedTuple bundles are banned. Inherit only for is-a types. Values that merely travel together are composed.
- No underscore-private methods. A Protocol is `@runtime_checkable` only when an `isinstance` consumer needs it.
- No `if TYPE_CHECKING:` blocks (banned): fix the module boundary and import at runtime. No `match` in the package: behaviour that varies by kind lives on the class or the enum.
- A module constant is annotated `Final`, with its type when the value does not say it: `PAGE_SIZE: Final[int] = 100`. A typer app is `Final` too.
- A `schemas.py` class holds fields, validators, and methods and properties over its own fields. It reads no clock (`tools/check_clock_reads.py`): the client or service reads the clock and passes the instant in.
- Undo on failure is `try: <body> except BaseException: <undo>; raise`, inline. Not a flag read in `finally`, and not `except Exception`, which skips the undo when the task is cancelled.
- Everything is UTC: timezone-aware `datetime`.
- No comments or docstrings, in Python and YAML (`tools/check_comments.py`). A name, a type or a smaller function says it. The three one-line exceptions are the reason on a linter suppression, the link to the upstream bug a workaround exists for, and the `@license` provenance line a third-party licence requires on an adapted file.
- No hand-made decorators (`functools.wraps` is banned). The only decorators are the libraries' documented API: typer's `command`, `property`, `classmethod`, `asynccontextmanager`, Pydantic validators.
- A change that introduces a pattern moves every caller in the same change.
- Fail fast. Code that needs a value raises a typed error at the first line that can tell it is missing or wrong. No silent fallback: no `return []`, `return None` or skipped response that makes a broken answer from Spotify look like an empty one. `find_` is the one shape that returns `None`, and it says so in its name; a `get_` or `require_` that catches an error and answers nothing is refused by semgrep.
- No redundant checks and no guessing. Nothing tests what the type, the model or the next line already guarantees, and nothing counts a list before unpacking it: a pattern or a model asks for the exact shape and raises when it is not there.
- A value assigned only to be tested is a walrus: `if (loader := CHUNK_LOADER.search(script)) is None: raise ...`. Skip it when the line stops fitting.
- A request body with no varying value is a constant, not a model (`HIDDEN_OBSERVER_BODY`). A fixed nested part of a body that does vary is a typed `dict` default on the one model, not a chain of one-field models.

## Naming

Code reads like a sentence at the call site: `await catalogue.list_playlist_items(reference, maximum_count=50)`.

- A function takes at most one positional subject besides `self`. Everything after it is keyword-only (ruff `PLR0917` with `max-positional-args = 1`). Typer commands are the exception: typer reads positional parameters as the command's arguments.
- Names are long form, whole words: `configuration`, not `cfg`, `error`, not `e`, and `authentication`, not `auth` (`semgrep/naming-rules.yaml`).
- A name doesn't repeat the type: `tracks`, not `track_list`.
- Functions are verb plus object and say what they return. `get_` returns one thing or raises, `find_` returns one thing or `None`, `list_` returns a list and `count_` an int. `tools/check_function_names.py` holds those four to their return types, and refuses a first word that is not in its `ALLOWED_VERBS`. A new verb joins that list in the same change, and a verb no function starts with any more leaves it. A name never runs its verb straight into `for` or `by`: the object comes between them (`delete_items_for_playlist`, not `delete_for_playlist`); `wait_for_`, `listen_for_` and `raise_for_` are the exception. `fetch_`, `query_` and `search_` are there because a client method carries Spotify's operation name, and `play_`, `pause_`, `resume_` and `seek_` because the player's methods are its commands.
- Wire models put the thing first and the role last. A request body ends in `Request` or `Variables`. A response ends in `Response` or `Data`, or names its part (`TrackDetails`, `Image`), never `View`.
- Units go in the name when the type doesn't carry them: `timeout_seconds`, `duration_milliseconds`, `released_at`.
- Constants are `UPPER_SNAKE_CASE`.
- Closed sets are enums, never a `Literal` with two or more string values. A single-value `Literal` tags a member of a discriminated union.

## Using the libraries fully

Before writing a helper, check whether the library already does it.

- Pydantic: `AliasPath` and `alias_generator=to_camel` for wire names, `SecretStr`, `ConfigDict(frozen=True)`, `TypeAdapter` for plain types, `model_validate_json` and `model_dump_json` at the boundaries, discriminated unions instead of type checks.
- httpx: default headers, `httpx.Timeout`, `httpx.codes`, transport retries.
- typer: `Annotated` arguments and options with their bounds in the type.
- Standard library: `enum.StrEnum`, `datetime.UTC`, `asyncio.TaskGroup`, `hmac.digest`.

## Gates

The gates are the checks a change passes before it merges: format, lint, types, structure, dead code, dependencies, secrets and known vulnerabilities. `.pre-commit-config.yaml` is the list. Each hook's `name` says what it checks, so this document does not repeat it. [prek](https://github.com/j178/prek) runs them, with the tools locked in `backend/uv.lock` and `e2e/uv.lock` or pinned in the hook or its script.

They run in two stages:

- At commit, on the changed files: `ruff check --fix`, `ruff format`, a secret scan of the staged diff and the merge-conflict check.
- At push, on everything: every other hook. `uvx prek run --stage pre-push --all-files` runs this stage by hand, and `.github/workflows/ci.yml` runs the same command on every pull request and on `main` and reports one check, `Check`. Plain `uvx prek run --all-files` runs the commit stage only.

A hook limited to `stages: [pre-commit]` never runs in CI, so a new hook keeps the default stages. The commit-msg hook holds a commit subject to the one pattern in `.github/workflows/pr-title.yml`, which the `Conventional title` check also reads.

What the config does not say:

- `uv.lock` is committed, and the hooks install with `--locked`. `prerelease = "explicit"`. `exclude-newer = "7 days"` keeps releases younger than a week out of the lock, so a bad upload has time to be caught ([uv resolution](https://docs.astral.sh/uv/concepts/resolution/)).
- ruff runs with `select = ["ALL"]`, so dead code fails through `F401`, `F841` and `ARG`. The `ignore` list in `backend/pyproject.toml` is every rule that is off, each with its reason. Besides the bans named elsewhere here, banned-api refuses `typing.cast`, `typing.Any`, `typing.TYPE_CHECKING`, `logging`, `requests`, `aiohttp`, `unittest.mock.patch`, `respx` and `pytest_httpx`.
- No complexity gate (owner, 2026-11-06). At most one positional argument (`PLR0917`) and at most eight arguments (`PLR0913`) stay on; a typer command is exempt from both.
- ty is pinned exactly because it is pre-1.0, with `respect-type-ignore-comments = false`, and an ignore comment that suppresses nothing is an error.
- Every semgrep rule has a violation in `semgrep/tests/known_bad.py`, every banned-api entry has one in `semgrep/tests/banned_api_bad.py`, and every ty rule set to `error` has one in `ty_fixture/known_bad.py`. The hooks fail when a rule or an entry finds nothing there, so a new one adds its violation in the same change. The gate scripts carry their known-bad cases themselves and fail when they stop finding them. semgrep's version is the one line in `semgrep/version.txt`.
- No Markdown file holds a Unicode dash or ellipsis, or one of the blocked stock phrases the hook lists.
- The semgrep hook also fails on a parse error, because semgrep otherwise skips a file it can't parse without a word.
- The dead-code check counts a field of a `SpotifyApiRequest` or `SpotifyApiResponse` subclass as used, because serialization or a calling app reads it, and skips typer commands by decorator. Anything else that is only reached by name at runtime goes in `backend/vulture_whitelist.py`. Delete a whitelist line once the name is used.
- `uv audit` checks every locked backend dependency against [OSV](https://osv.dev/) and needs the network. When a fix is younger than the 7-day `exclude-newer` cooldown, add an `exclude-newer-package` entry for that package in `backend/pyproject.toml`, run `uv lock --upgrade-package <name>`, and delete the entry once the cooldown has passed.

## Verification

No unit tests. Verification is running the real system: the gates above day to day, a command through the CLI, and the flows in `e2e/`, which call live Spotify through `open_spotify_services`. A flow is one journey through the public API. It is due after a change to its journey's behaviour, to a response model or to the token flow. Flows run by hand, never as a CI or hook gate, because they depend on Spotify answering. `e2e/README.md` holds the rules for writing one.

When work is split into steps, every step passes the gates. A step that changes behaviour runs the flows it touches, once. After the last step the same flows run once more, from the base of the work, so steps that pass alone are also checked together. When a flow fails, run it on the base before blaming the step: red there too means Spotify changed, not the step.
