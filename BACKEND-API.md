# Backend API

`backend/` is an async Python 3.15 client library for Spotify's web player API, on httpx and Pydantic, with a typer command line. Other apps import it. Nothing listens, nothing is deployed and nothing is stored.

```
backend/
  pyproject.toml               dependencies, tool settings, import contracts
  tests/                       offline tests of the client, and proof that every banned API and strict type rule fires
  spotify_web_player_api/
    client.py                  open_httpx_client, and SpotifyClient: links to URIs, queries, paging, the resend
    authentication.py          WebPlayerAuthenticator: the web player's version, query hashes, tokens and session
    models.py enums.py         the base model, and what more than one domain reads
    command.py cli.py          the typer entry point, and SpotifyCommand, which runs one command
    catalogue/                 public data: search, tracks, albums, artists, playlists, credits
    library/                   signed in: the profile, your playlists, liked tracks
    playlists/                 signed in: create, edit and delete playlists
    player/                    signed in: devices, playback state, remote control
e2e/                           flows against live Spotify, run by hand
```

A domain folder holds `service.py`, `models.py` when the domain has models of its own, and `cli.py`. Domains don't import each other. What two of them need sits on `SpotifyClient` or in the root `models.py`. Every `__init__.py` is empty, so an app imports from the module that defines a name. import-linter holds these boundaries.

## Using the parts

The app opens the HTTPX client, builds one `SpotifyClient` on it and gives that to the services it needs. The services share its session. `LibraryService`, `PlaylistService` and `PlayerService` raise `PermissionError` when they are built without a session cookie, so no request leaves.

## Adding an endpoint

1. Add the method to the domain's service. Reads start with `fetch_`. The reference is the one positional argument, everything after it is keyword-only.
2. Turn the reference into a URI with `resolve_uri`. Everything after that line works with URIs.
3. For a query the web player ships, call `send_query` with Spotify's operation name, the variables as a dict, the path to the part of the reply you want and its type. For a list, call `fetch_pages`.
4. For any other address, call `send` with a dict and read the reply.
5. Give the reply a model only when a caller gets it. A single value is read with its path and a `TypeAdapter`. Wire names appear only in aliases, and models ignore fields they don't name, because Spotify adds fields weekly.
6. Add the command to the domain's `cli.py`.

A change to the library or a playlist checks the `__typename`, `revision` or `ack_id` Spotify confirms it with. A reply without it raises.

## Session

- `WebPlayerAuthenticator` holds one session in memory: the web player's version, its query hashes, the secret its one-time passwords come from, one access token and one client token. A lock makes calls that arrive together share one sign-in.
- The token is renewed inside the first call that finds it within 60 seconds of expiry, with the web player version already loaded. When Spotify answers that with an error, a 429 included, the web player is loaded again and the sign-in is tried once more.
- A 401 (token) or a 412 (query hash) drops the session, signs in again and sends once more. Spotify did nothing with the first request, so sending a change again is safe.
- Nothing else is sent twice: no failed connection, no 429, no 5xx.
- A query hash that isn't in the main script is looked up once, by reading the player's other script files eight at a time.
- A player call opens its own websocket, joins as a hidden device, reads the devices, sends its command and leaves.

## Errors and secrets

There are no error classes here. HTTPX, Pydantic, websockets and Python raise their own, and `README.md` lists which one means what. The library writes no logs.

The cookie goes to the token address and nowhere else. HTTPX keeps the whole request on its errors, with the token in it, so `authentication.py` puts a bare copy there: the address without its query, no headers and no body. Send every request through `SpotifyClient.send` or `WebPlayerAuthenticator.send`, and check a status with `WebPlayerAuthenticator.raise_for_status`, never with the response's own method. The token replies are read field by field with `.get()`, because Pydantic's error for a missing field carries the whole reply.

## Checks

`.pre-commit-config.yaml` is the list, and each hook's `name` says what it checks. At commit: ruff on the changed files and a secret scan. At push and in CI: everything, with `uvx prek run --stage pre-push --all-files`.

- ruff runs with `select = ["ALL"]`. `banned-api` in `backend/pyproject.toml` says what to use instead.
- ty is pinned because it is pre-1.0. vulture skips `models.py`, because an app reads those fields and this repository doesn't.
- `tests/test_client.py` answers with made-up replies through `httpx.MockTransport`, so it needs no network and no account.
- `tests/test_lint_rules.py` runs ruff and ty on bad code. A misspelled rule switches itself off without a word, and nothing else notices.
- `exclude-newer = "7 days"` keeps fresh releases out of the lock. When a security fix is younger than that, add an `exclude-newer-package` entry, run `uv lock --upgrade-package <name>`, and delete the entry a week later.

The flows in `e2e/` are due after a change to a journey, a model or the sign-in. They run by hand, because they depend on Spotify answering.
