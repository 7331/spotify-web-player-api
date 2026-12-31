# Architecture

An async Python 3.15 client library for Spotify's web player API, on httpx and Pydantic, with a typer command line. Other apps import it. Nothing listens, nothing is deployed and nothing is stored.

```
pyproject.toml               dependencies, tool settings, import contracts
spotify_web_player_api/      the library, and all that ends up in the wheel
  client.py                  open_httpx_client, and SpotifyClient: links to URIs, queries, paging, the resend
  authentication.py          WebPlayerAuthenticator: the web player's version, query hashes, tokens and session
  models.py enums.py         the base model, and what more than one domain reads
  cli.py                     the command line, every command in one file
  catalogue/                 public data: search, tracks, albums, artists, playlists, credits
  library/                   signed in: the profile, your playlists and changes to them, liked tracks
  player/                    signed in: devices, playback state, remote control
tests/                       offline tests of the library and the docs, and proof that every banned API and strict type rule fires
docs/responses.md            an example of what every method returns
e2e/                         a uv project of its own: run_flows.py runs flows against live Spotify, by hand
```

## Layers

A domain folder holds `service.py` and `models.py`. Domains don't import each other. What two of them need sits on `SpotifyClient` or in the root `models.py`. Every `__init__.py` is empty, so an app imports from the module that defines a name. import-linter holds these boundaries.

```mermaid
flowchart TD
    cli["cli"]
    subgraph domains["domains, independent of each other"]
        catalogue["catalogue"]
        library["library"]
        player["player"]
    end
    client["client"]
    authentication["authentication"]
    shared["models and enums"]
    cli --> domains
    domains --> client
    client --> authentication
    authentication --> shared
```

A module may import from any layer below its own, never from one above. Two more contracts:

- `models.py` and `enums.py`, in the root and in every domain, import no httpx, no websockets, no client, no authentication and no service.
- Nothing outside `cli.py` imports typer, uvloop or `cli.py`.

## Using the parts

The app opens the HTTPX client, builds one `SpotifyClient` on it and gives that to the services it needs. The services share its session. `LibraryService` and `PlayerService` raise `PermissionError` when they are built without a session cookie, so no request leaves.

## Adding an endpoint

1. Add the method to the domain's service. Reads start with `fetch_`. The reference is the one positional argument, everything after it is keyword-only.
2. Turn the reference into a URI with `resolve_uri`. Everything after that line works with URIs.
3. For a query the web player ships, call `send_query` with Spotify's operation name, the variables as a dict, the path to the part of the reply you want and its type. For a list, call `fetch_pages`.
4. For any other address, call `send` with a dict and read the reply.
5. Give the reply a model only when a caller gets it. A single value is read with its path and a `TypeAdapter`. What several models share sits on `Track`, `AlbumReference` or `PlaylistReference` in the root `models.py`. Wire names appear only in aliases, and models ignore fields they don't name, because Spotify adds fields weekly.
6. Add the command to `cli.py`, and an example to `docs/responses.md` when the method returns something. `tests/test_responses.py` fails until it is there.

A change to the library or a playlist checks the `__typename`, `revision` or `ack_id` Spotify confirms it with. A reply without it raises.

## Session

- `WebPlayerAuthenticator` holds one session in memory: the web player's version, its query hashes, the secret its one-time passwords come from, one access token and one client token. A lock makes calls that arrive together share one sign-in.
- The token is renewed inside the first call that finds it within 60 seconds of expiry, with the web player version already loaded. When Spotify answers that with an error, a 429 included, the web player is loaded again and the sign-in is tried once more.
- A 401 (token) or a 412 (query hash) drops the session, signs in again and sends once more. Spotify did nothing with the first request, so sending a change again is safe.
- Nothing else is sent twice: no failed connection, no 429, no 5xx.
- A query hash that isn't in the main script is looked up once, by reading the player's other script files eight at a time.
- A player call opens its own websocket, joins as a hidden device, reads the devices, sends its command and leaves.

### A query, of the catalogue or the library

```mermaid
sequenceDiagram
    participant App
    participant Service as CatalogueService
    participant Client as SpotifyClient
    participant Authenticator as WebPlayerAuthenticator
    participant Spotify
    App->>Service: fetch_track(reference)
    Service->>Client: send_query("getTrack")
    loop at most twice
        Client->>Authenticator: fetch_session("getTrack")
        opt no session, or under 60 seconds left
            opt no web player yet, or its sign-in failed
                Authenticator->>Spotify: web player page and main script
                Spotify-->>Authenticator: version, query hashes, password secret
            end
            Authenticator->>Spotify: one-time password, and the cookie if there is one
            Spotify-->>Authenticator: access token
            Authenticator->>Spotify: client version and client id
            Spotify-->>Authenticator: client token
        end
        opt the query's hash is not known yet
            Authenticator->>Spotify: the other script files, once per web player
            Spotify-->>Authenticator: the remaining query hashes
        end
        Authenticator-->>Client: tokens and query hashes
        Client->>Spotify: the query's hash and variables
        Spotify-->>Client: reply
        break any status but 401 and 412
            Client->>Client: leave the loop
        end
        Client->>Authenticator: forget_session
    end
    alt the last reply is an error
        Client-->>App: httpx.HTTPStatusError
    else
        Client-->>Service: the part of the reply the path points at
        Service-->>App: TrackDetails
    end
```

### A player command

```mermaid
sequenceDiagram
    participant App
    participant Player as PlayerService
    participant Dealer as Spotify websocket
    participant Connect as Spotify HTTP
    App->>Player: pause()
    Note over Player: signs in first, as in a query
    Player->>Dealer: open the websocket with the access token
    Dealer-->>Player: greeting with a connection id
    Player->>Connect: PUT a hidden device with that connection id
    Connect-->>Player: your devices, the active one and what it plays
    Note over Player: picks the named device, else the active one, else the only one that can play
    alt no device fits
        Player->>Connect: DELETE the hidden device
        Player->>Dealer: close
        Player-->>App: LookupError
    else
        Player->>Connect: POST the command to that device
        Connect-->>Player: ack_id
        Player->>Connect: DELETE the hidden device
        Player->>Dealer: close
        Player-->>App: None
    end
```

`fetch_devices` and `fetch_playback` stop after reading the devices. `set_volume` sends a PUT, and Spotify confirms it with the status alone.

## Errors and secrets

There are no error classes here. HTTPX, Pydantic, websockets and Python raise their own, and `README.md` lists which one means what. The library writes no logs.

The cookie goes to the token address and nowhere else. HTTPX keeps the whole request on its errors, with the token in it, so `authentication.py` puts a bare copy there: the address without its query, no headers and no body. Send every request through `SpotifyClient.send` or `WebPlayerAuthenticator.send`, and check a status with `WebPlayerAuthenticator.raise_for_status`, never with the response's own method. The token replies are read field by field with `.get()`, because Pydantic's error for a missing field carries the whole reply.

## Checks

`.pre-commit-config.yaml` is the list, and each hook's `name` says what it checks. At commit: ruff on the changed files and a secret scan. At push and in CI: everything, with `uvx prek run --stage pre-push --all-files`.

- The root ruff run covers `e2e/` too and reads `e2e/pyproject.toml` for it. ty and deptry leave `e2e/` out, because it has its own environment. The hooks run ty there separately.
- ruff runs with `select = ["ALL"]`. `banned-api` in `pyproject.toml` says what to use instead.
- ty is pinned because it is pre-1.0. vulture skips `models.py`, because an app reads those fields and this repository doesn't.
- The tests answer with made-up replies, `tests/test_client.py` and `tests/offline.py` through `httpx.MockTransport`, so they need no network and no account.
- `tests/test_responses.py` holds `docs/responses.md` against the models, the services and the command line.
- `tests/test_lint_rules.py` runs ruff and ty on bad code. A misspelled rule switches itself off without a word, and nothing else notices.
- `exclude-newer = "7 days"` keeps fresh releases out of the lock. When a security fix is younger than that, add an `exclude-newer-package` entry, run `uv lock --upgrade-package <name>`, and delete the entry a week later.

The house style checker is not a hook, because it isn't on the CI machine. Run it by hand where it is installed:

```sh
uv run --python 3.15 python ~/.agents/skills/python-house-style/scripts/check.py . --full
```

The flows in `e2e/` are due after a change to a journey, a model or the sign-in. They run by hand, because they depend on Spotify answering.
