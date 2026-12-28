# spotify-web-player-api

Read `BACKEND-API.md` before writing or reviewing code here. It describes how the code is put together. `README.md` says
how to use the library.

## Pull requests

- Every change reaches `main` through a pull request. The `main` ruleset refuses a direct push.
- The title is `type(scope): sentence`, with a type from `feat fix refactor style chore docs test perf ci build
  revert` and at most one lowercase scope. It becomes the squash commit's subject. The `Conventional title` check
  holds the pattern.
- Fill in the pull request template. Each issue gets its own line, `Fixes #N` or `Part of #N`, and the check
  refuses a number that is not an issue of this repository.
- Arm auto-merge when you open the pull request: `gh pr merge --auto --squash`. GitHub squashes it once `Check` and
  `Conventional title` pass on a branch that is up to date with `main`. Never merge by hand, and never push past a
  red check.
- Leave auto-merge off for a change to how the client gets its token (`authentication.py`). The owner reads those
  before they merge.
- Run `uvx prek run --stage pre-push --all-files` before you push. The e2e flows run by hand when the change needs
  one.

## A new repository

Once, after the first push: create the labels the issue forms name, allow only squash merges with auto-merge and
branch deletion, turn on Dependabot alerts and security updates, then apply `.github/rulesets/main.json` as a
ruleset. The ruleset goes last because it refuses a direct push to `main`.

## What this library is

- A client other apps import. It keeps no files, reads no environment variables, writes no logs and runs nothing in the
  background. The app owns credentials, retries, rate limits, caches and logging.
- No error classes of our own, no wrappers around HTTPX or Pydantic, and no model for a reply that only one line reads.
- A login is one `sp_dc` cookie passed to `SpotifyClient` (owner, 2026-11-24: "minimal cookie"). There is no password
  login, no cookie storage and no browser import.
- The token is renewed inside the call that finds it close to expiry (owner, 2026-11-24: "super stateless"), never by a
  background task.
- The player is a remote control of the account's devices. Fetching audio is not built and will not be: full tracks are
  DRM-protected. Playback state is read, never streamed.
- typer and uvloop are the optional `cli` extra, so an app that imports the library doesn't install them.
- Never print, log or raise a token, the cookie or a one-time password. `BACKEND-API.md` says how errors stay clean.
- Never run a signed-in flow against an account you were not given for it.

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
  or Spotify's own trouble is unknown. Nothing retries a 5xx; the caller sees `httpx.HTTPStatusError`.
- Player: the device list and an idle cluster were read live. `play` and a transfer to an idle browser tab answered
  200 with an `ack_id` and the tab stayed silent. No run has yet seen a device playing, so `ConnectPlayerState`'s
  fields and the effect of `play`, `pause`, `resume`, `skip`, `seek` and volume are taken from the source project and
  unproven here. `run_player_flow` in `e2e/run_flows.py` proves them once a device is playing.
- A playlist item's data is a `Track` in every item seen so far. Any other `__typename` (an episode, a removed
  track) parses as `OtherItem`. A `Track` that no longer matches the model raises.

## Following the source project

Spotify changes this API without notice, and [Aran404/SpotAPI](https://github.com/Aran404/SpotAPI) usually fixes it
first. Nothing merges from there: this repository shares no history with it. To read its fix,
`git remote add upstream https://github.com/Aran404/SpotAPI && git fetch upstream`, then
`git log -p upstream/main -- spotapi/session.py spotapi/_protocol spotapi/query.py`, and port the change by hand into
`authentication.py`, `client.py` or the service that sends the query.
