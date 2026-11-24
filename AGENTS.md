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
- Leave auto-merge off for a change to how the client gets its token (`infrastructure/spotify_api/auth.py`). The
  owner reads those before they merge.
- Run `uvx prek run --stage pre-push --all-files` before you push. The e2e flows run by hand when the change needs
  one.

## A new repository

Once, after the first push: create the labels the issue forms name, allow only squash merges with auto-merge and
branch deletion, turn on Dependabot alerts and security updates, then apply `.github/rulesets/main.json` as a
ruleset. The ruleset goes last because it refuses a direct push to `main`.

## Deliberate differences from the template

This is a client library other apps import, not a service. `BACKEND-API.md` describes it as it is; this list is what
a `copier update` will try to bring back.

- The importable package is `spotify_web_player_api`, not the template's `app`: a library installed into another
  project cannot own the name `app`. Every gate script, hook and contract names that package.
- No FastAPI app, uvicorn, Docker image, compose file, deploy folder, OpenAPI document, middleware, error envelope or
  health route, and none of their hooks, CI jobs or Dependabot entries.
- No `configuration.py`, pydantic-settings or environment variable. The two values a caller may change (language and
  timeout) are keyword arguments of `CatalogueService.open`. An app that wants them from its environment reads them
  in its own `configuration.py`.
- No logging and no structlog: the library raises typed errors and the calling app logs them. `logging` is on the
  banned-api list.
- No `lifespan/` package. `SpotifyApiClient.open` owns the one `httpx.AsyncClient`, and `CatalogueService.open` wraps
  it. The package returns when a second domain has to share the client.
- No stamina. The httpx transport retries a failed connect twice. A 429 raises `SpotifyApiRateLimitedError` with
  `retry_after_seconds` and the caller decides; a 401 or a 412 rebuilds the session once and resends once.
- No shared token-refresh task (owner, 2026-11-24: "super stateless"). The token is renewed inside the call that
  finds it within 60 seconds of expiry, under the authenticator's one lock, so parallel callers never renew twice.
- The response models flatten Spotify's nested GraphQL with `AliasPath`, one model per operation result, instead of
  mirroring every wire level. Wire names live only in the aliases.
- Signed-in features (library, private playlists, player control) are not built (owner, 2026-11-24: "no need for
  auth'd shit rn"). They would be new sibling domains under `spotify/` and a cookie on the authenticator.
- semgrep: the rules about typed logs, `Resources`, `app.state` and ASGI middlewares are removed with the code they
  guarded. `fetch`, `query` and `search` joined `ALLOWED_VERBS`: the client's methods carry Spotify's operation names.
- The e2e flows call live Spotify through the library. There is no compose stack to start.
- `BACKEND-API.md` is rewritten for a library. A `copier update` conflicts in it; keep this repository's text and
  carry over only a rule that applies to a client.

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
- A playlist item's data is a `Track` in every item seen so far. Any other `__typename` (an episode, a removed
  track) parses as `PlaylistOtherItem` and its `track` is `None`; a `Track` that no longer matches the model fails
  loudly.

## Following the source project

Spotify changes this API without notice, and [Aran404/SpotAPI](https://github.com/Aran404/SpotAPI) usually fixes it
first. Nothing merges from there: this repository shares no history with it. To read its fix,
`git remote add upstream https://github.com/Aran404/SpotAPI && git fetch upstream`, then
`git log -p upstream/main -- spotapi/session.py spotapi/_protocol spotapi/query.py`, and port the change by hand into
`infrastructure/spotify_api/auth.py` or `client.py`.
