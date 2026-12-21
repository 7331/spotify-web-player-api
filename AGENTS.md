# spotify-web-player-api

Read `BACKEND-API.md` before writing or reviewing code here. It is the shape the code follows. `README.md` says how
to use the library and run its checks.

## Pull requests

- Every change reaches `main` through a pull request. The `main` ruleset refuses a direct push.
- The title is `type(scope): sentence`, with a type from `feat fix refactor style chore docs test perf ci build
  revert` and at most one lowercase scope. It becomes the squash commit's subject. The `Conventional title` check
  and the commit-msg hook read the one pattern in `.github/workflows/pr-title.yml`.
- Fill in the pull request template. Each issue gets its own line, `Fixes #N` or `Part of #N`, and the check
  refuses a number that is not an issue of this repository.
- Arm auto-merge when you open the pull request: `gh pr merge --auto --squash`. GitHub squashes it once `Check` and
  `Conventional title` pass on a branch that is up to date with `main`. Never merge by hand, and never push past a
  red check.
- Leave auto-merge off for a change to how the client gets its token (`infrastructure/spotify_api/authentication.py`). The
  owner reads those before they merge.
- Run `uvx prek run --stage pre-push --all-files` before you push. The e2e flows run by hand when the change needs
  one.

## A new repository

Once, after the first push: create the labels the issue forms name, allow only squash merges with auto-merge and
branch deletion, turn on Dependabot alerts and security updates, then apply `.github/rulesets/main.json` as a
ruleset. The ruleset goes last because it refuses a direct push to `main`.

## Deliberate differences from the template and from Portal

This is a client library other apps import, not a service. It started from the template and does not follow it by
tool: a rule the template or Portal's backend gains is carried over by hand when it applies to a client. Portal's
rules were last carried over on 2026-12-09, from `backend/AGENTS.md` and the gates of `7331/portal` at `05fe864`.
`BACKEND-API.md` describes the library as it is; this list is what it dropped or changed.

- Portal's package shape applies: `schemas.py`, `service.py`, `cli.py` and one `<folder>.md` per package, no
  `errors.py`, `enums.py` or `types.py`, logic on the service and client classes, `self.http_client`, `Final`
  constants. Portal folds an external API into one module. `spotify_api` stays a package of four modules because
  it is about 1,500 lines; a second, small API would be one module beside it.
- Nothing of Portal's Redis, Postgres, object storage, job queue, realtime, route gates or feature flags applies:
  the library stores nothing, so there is no key builder, no `store.py` and no `<Domain>Configuration`.
- Portal's clients parse `response.json()` and log with structlog. This client parses the response bytes with
  `model_validate_json` in one place, `parse_response`, and logs nothing.
- Portal keeps its structural rules as pytest files under `tests/architecture`. Here they are scripts under
  `backend/tools/` that the hooks run, because the library has no test suite.
- Portal runs Python 3.14 with ruff's target one version behind, for semgrep's parser. The library is on 3.15 with
  semgrep 1.183.0, whose run fails on any file it cannot parse.
- Portal's README length hook is not carried over: `README.md` is the library's usage documentation.

- The importable package is `spotify_web_player_api`, not the template's `app`: a library installed into another
  project cannot own the name `app`. Every gate script, hook and contract names that package.
- No FastAPI app, uvicorn, Docker image, compose file, deploy folder, OpenAPI document, middleware, error envelope or
  health route, and none of their hooks, CI jobs or Dependabot entries.
- No `configuration.py`, pydantic-settings or environment variable. The two values a caller may change (language and
  timeout) are keyword arguments of `open_spotify_services`. An app that wants them from its environment reads them
  in its own `configuration.py`.
- No logging and no structlog: the library raises typed errors and the calling app logs them. `logging` is on the
  banned-api list.
- `lifespan/` holds only `SpotifyServices`, `open_spotify_services` and the CLI's `render_use_case`: no `Resources`,
  no process roles, no request dependencies. `SpotifyApiClient.open` owns the one `httpx.AsyncClient`.
- No stamina. The httpx transport retries a failed connect twice. A 429 raises `SpotifyApiRateLimitedError` with
  `retry_after_seconds` and the caller decides; a 401 or a 412 rebuilds the session once and resends once.
- No shared token-refresh task (owner, 2026-11-24: "super stateless"). The token is renewed inside the call that
  finds it within 60 seconds of expiry, under the authenticator's one lock, so parallel callers never renew twice.
- The response models flatten Spotify's nested GraphQL with `AliasPath`, one model per operation result, instead of
  mirroring every wire level. Wire names live only in the aliases.
- A login is one `sp_dc` cookie passed to `open_spotify_services` (owner, 2026-11-24: "minimal cookie"). There is no
  password login, no cookie storage and no browser import, which the source project has.
- The player is a remote control of the account's devices. Fetching audio is not built and will not be: full tracks
  are DRM-protected.
- A player call opens and closes its own websocket, so nothing runs between calls. The cost is about half a second
  per call, and no push events: playback state is read, never streamed.
- semgrep: the rules about typed logs, `Resources`, `app.state` and ASGI middlewares are removed with the code they
  guarded. `fetch`, `query`, `search`, `play`, `pause`, `resume` and `seek` joined `ALLOWED_VERBS`: the clients' methods carry
  Spotify's operation and command names.
- The e2e flows call live Spotify through the library. There is no compose stack to start.
- `BACKEND-API.md` is rewritten for a library.
- typer and uvloop are the optional `cli` extra, not dependencies: an app that imports the library does not install
  a command-line framework or an event loop it did not choose. The `dev` group installs the extra.

## What was verified against Spotify

Live on 2026-11-24, with httpx over HTTP/2 and a desktop Chrome user agent. No browser TLS imitation was needed.

- The anonymous flow is four requests: the page `open.spotify.com` (its `appServerConfig` script tag holds the client
  version), the main script `web-player.<hash>.js` (the one-time password secrets with their versions, 83 query
  hashes and the chunk maps), `GET /api/token` with a one-time password from the newest secret, and
  `POST clienttoken.spotify.com/v1/clienttoken`. The token lasts about 55 minutes.
- `searchDesktop`, `queryArtistOverview` and `queryTrackCreditsGroupedModal` are not in the main script. Their hashes
  sit in other chunks (a named route chunk, a dialog chunk and a numbered one), so the client downloads all 166 chunks
  once, eight at a time, when an operation is missing.
- A stale query hash answers 412 `"Invalid query hash"`. A bad access token answers 401. A wrong one-time password
  answers 400 on the token endpoint.
- A URI that does not exist answers 200 with `__typename: "NotFound"` in place of the resource.
- `getTrack` also answered without the `client-token` header. The client still sends it, as the web player does.
- Signed in (a free account): the `sp_dc` cookie alone, sent as a `cookie` header on `GET /api/token`, answers
  `isAnonymous: false`. `profileAttributes`, `libraryV3`, `fetchLibraryTracks`, `areEntitiesInLibrary`, `addToLibrary`,
  `removeFromLibrary`, `addToPlaylist` and `removeFromPlaylist` answer with that token, and a mutation confirms with a
  `__typename` the response model pins. Creating, renaming and deleting a playlist through `playlist/v2` answer a
  `revision`. The fixed hosts `spclient.wg.spotify.com` and `dealer.spotify.com` work; no `apresolve` lookup is needed.
- The anonymous token endpoint hands the same token to the same address until it expires, so a renewal inside the
  last minute returns the old token and the next call asks again.
- Reads lag writes: a rename or a removal from the library was applied, yet `fetchPlaylistMetadata` and `libraryV3`
  answered the old state in some runs, for more than 15 seconds at worst, and a playlist read right after its
  creation answered `NotFound` once and a `Playlist` without its `content` once. So `create_playlist` returns the URI
  and reads nothing back. A single clean run shows every change within half a second.
- After about a dozen full e2e runs in an hour, anonymous `getAlbum` answered 500 twice. Whether that was the volume
  or Spotify's own trouble is unknown. Nothing retries a 5xx; the caller sees `SpotifyApiStatusError`. `e2e/eventually.py` waits for it.
- Player: the device list and an idle cluster were read live. `play` and a transfer to an idle browser tab answered
  200 with an `ack_id` and the tab stayed silent. No run has yet seen a device playing, so `ConnectPlayerState`'s
  fields and the effect of `play`, `pause`, `resume`, `skip`, `seek` and volume are taken from the source project and
  unproven here. `e2e/player_flow.py` proves them once a device is playing.
- A playlist item's data is a `Track` in every item seen so far. Any other `__typename` (an episode, a removed
  track) parses as `OtherItem` and its `track` is `None`; a `Track` that no longer matches the model fails
  loudly.

## Following the source project

Spotify changes this API without notice, and [Aran404/SpotAPI](https://github.com/Aran404/SpotAPI) usually fixes it
first. Nothing merges from there: this repository shares no history with it. To read its fix,
`git remote add upstream https://github.com/Aran404/SpotAPI && git fetch upstream`, then
`git log -p upstream/main -- spotapi/session.py spotapi/_protocol spotapi/query.py`, and port the change by hand into
`infrastructure/spotify_api/authentication.py` or `client.py`.
