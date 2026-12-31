# spotify-web-player-api

An async Python 3.15 client for Spotify's web player API, with pydantic models. Search, tracks, albums, artists,
public playlists and track credits need no login, developer app or API key. One browser cookie adds your library,
playlist editing and remote control of your Spotify devices.

Derived from [Aran404/SpotAPI](https://github.com/Aran404/SpotAPI) at commit `a227b2d`. Licensed GPL-3.0-only, like its
source.

- [docs/responses.md](docs/responses.md): an example of what every method returns.
- [ARCHITECTURE.md](ARCHITECTURE.md): how the code is put together, with diagrams.

## Use it in an app

```toml
dependencies = ["spotify-web-player-api"]

[tool.uv.sources]
spotify-web-player-api = { git = "https://github.com/7331/spotify-web-player-api" }
```

The package used to sit in a `backend/` folder. If your app still has `subdirectory = "backend"` in that line, delete
it when you update to a newer commit. The import names are the same.

```python
import asyncio
from pathlib import Path

from pydantic import SecretStr
from spotify_web_player_api.catalogue.service import CatalogueService
from spotify_web_player_api.client import SpotifyClient, open_httpx_client
from spotify_web_player_api.library.service import LibraryService
from spotify_web_player_api.player.service import PlayerService


async def find_track_uri() -> str:
    async with open_httpx_client() as httpx_client:
        catalogue = CatalogueService(spotify_client=SpotifyClient(httpx_client=httpx_client))
        results = await catalogue.search("Daft Punk", limit=5)
        track = await catalogue.fetch_track(results.tracks[0].uri)
        print(track.name, [artist.name for artist in track.first_artists + track.other_artists], track.album.name)
        return track.uri


async def play_in_new_playlist(track_uri: str, session_cookie: SecretStr) -> None:
    async with open_httpx_client() as httpx_client:
        spotify_client = SpotifyClient(httpx_client=httpx_client, session_cookie=session_cookie)
        library = LibraryService(spotify_client=spotify_client)
        playlist_uri = await library.create_playlist("Road trip")
        await library.add_playlist_tracks(playlist_uri, track_references=[track_uri])
        await PlayerService(spotify_client=spotify_client).play(playlist_uri)


track_uri = asyncio.run(find_track_uri())

# This part needs your session cookie. It adds a playlist to your account and starts it on one of your devices.
session_cookie = SecretStr(Path("~/.spotify-cookie").expanduser().read_text().strip())
asyncio.run(play_in_new_playlist(track_uri, session_cookie=session_cookie))
```

Leave out the last part to only search. What the session cookie is comes after the first table.

Open one client per process and give it to the services you need. `open_httpx_client` takes `language` (`"en"` by
default) and `timeout_seconds` (30 by default). Every method that reads a `reference` takes a share link, a `spotify:`
URI or a bare 22-character identifier.

`CatalogueService` needs no login:

| Method | Returns |
| --- | --- |
| `search(query, limit=10)` | `SearchResults` with `tracks`, `albums`, `artists`, `playlists` |
| `fetch_track(reference)` | `TrackDetails` |
| `fetch_track_credits(reference)` | `list[TrackContributor]` |
| `fetch_album(reference)` | `AlbumDetails` |
| `fetch_album_tracks(reference)` | `list[AlbumTrack]`, every page |
| `fetch_artist(reference)` | `ArtistDetails` with top tracks and popular releases |
| `fetch_playlist(reference)` | `PlaylistDetails`; with a session cookie also your private playlists |
| `fetch_playlist_items(reference, maximum_count=None)` | `list[PlaylistItem]`, every page; `item.content` is a `PlaylistTrack`, or an `OtherItem` for an episode or a removed track |

The rest needs a `SpotifyClient` with a `session_cookie`: the value of the `sp_dc` cookie of a signed-in open.spotify.com tab. Nothing else
from the browser is needed. It is a login: keep it in your app's secrets, never in code.

| Method | Does |
| --- | --- |
| `LibraryService.fetch_profile()` | `UserReference`: the account's URI, username and name |
| `fetch_playlists()` | `list[LibraryPlaylist]`, yours and the ones you follow; `can_edit_items` tells them apart |
| `fetch_liked_tracks(maximum_count=None)` | `list[LikedTrackEntry]`, newest first; `entry.content` is a `LikedTrack` or an `OtherItem` |
| `has_liked_track(reference)` | `bool` |
| `add_liked_tracks(references)`, `remove_liked_tracks(references)` | like and unlike |
| `create_playlist(name)` | creates a private playlist in your library, returns its URI |
| `update_playlist(reference, name=None, description=None)` | renames, sets the description |
| `add_playlist_tracks(reference, track_references=[...])` | appends tracks |
| `remove_playlist_items(reference, uids=[...])` | removes items by the `uid` from `fetch_playlist_items` |
| `delete_playlist(reference)` | removes the playlist from your library |
| `PlayerService.fetch_devices()` | `list[ConnectDevice]`: the Spotify apps and speakers that are online; `volume` runs from 0 to 65535 |
| `fetch_playback()` | `Playback` (device and state), or `None` when nothing is playing |
| `play(reference, device_id=None)` | plays a track, album, artist or playlist on a device; a bare identifier counts as a track |
| `pause()`, `resume()`, `skip_to_next()`, `skip_to_previous()` | each takes `device_id=None` |
| `seek(position_milliseconds)`, `set_volume(volume_percent)` | each takes `device_id=None` |

A change to a playlist or the library is applied when the call returns, but Spotify's reads can lag it by a few
seconds: a playlist made a moment ago can still read as not found, a rename as the old name. Read back with a short
wait, not at once.

The player is a remote control. It tells one of your Spotify devices what to play; it does not fetch audio, which is
DRM-protected. Without `device_id` a command goes to the device that is playing, or to the only device online. A
command returns once Spotify accepted it, not once the device obeyed: a browser tab nobody has clicked in accepts
`play` and stays silent.

An unreported device volume, playback position or duration is `None` (`null` in CLI output). An explicit zero stays zero.
Search accepts a nonblank query and a limit of 1 to 50. For playlists and liked tracks, `maximum_count`
must be positive. Omit it to read the entire list.

Errors are the ones Python, HTTPX, Pydantic and websockets already have:

- `httpx.HTTPStatusError`: Spotify answered with an error. `error.response.status_code` says which, and on a 429
  `error.response.headers.get("retry-after")` says how many seconds to wait, when Spotify names one. The error holds the
  address, the status and that header, and leaves out the body and the tokens.
- `httpx.TransportError`: the network failed. Try again yourself, nothing here does.
- `LookupError`: Spotify has nothing with that URI, or no device fits your player command.
- `PermissionError`: the call needs a session cookie, or Spotify no longer accepts the one it got. It is an `OSError`, so
  catch it before one.
- `pydantic.ValidationError`: Spotify's answer changed its shape and this package needs a fix. It is a `ValueError`.
- `ValueError` covers an invalid reference, a nonpositive item limit, an empty playlist update, an invalid seek
  position or volume, and malformed list entries. A session cookie containing a space or line break also raises it.
- `RuntimeError`: a list ended before its total, which is worth one retry, Spotify answered a query without data, or the
  web player page or script changed and this package needs a fix.
- `websockets.exceptions.WebSocketException`, `OSError` or `TimeoutError`: the player connection failed.

This package logs nothing, but HTTPX and websockets log on their own: HTTPX writes the one-time password at `INFO`, and
websockets writes the access token at `DEBUG`. Keep the `httpx` and `websockets` loggers at `WARNING`.

## What it keeps

Nothing on disk, no environment variables, no background task, no module state. An open client holds one HTTP/2
connection pool and, in memory, the web player's current build (its version, the persisted query hashes and the secret
its one-time passwords come from), one token and, when you gave one, the session cookie. The first call of a process
costs about two seconds: the web player page, its main script, and two token requests. An operation whose hash is not
in the main script (search, artists and credits are not) downloads the player's other script chunks once, about one
more second. The token lasts about an hour and is renewed inside the first call that finds it within a minute of
expiry. A player call opens a websocket, reads the devices, sends its command and closes it again.

## Command line

The library needs only httpx, pydantic and websockets. The command line is the `cli` extra
(`spotify-web-player-api[cli]`), which adds typer and uvloop; this repository's own environment installs it.

```sh
uv run spotify-web-player-api search "daft punk" --limit 3
uv run spotify-web-player-api track https://open.spotify.com/track/0DiWol3AO6WpXZgp0goxAV
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie my-playlists
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie play spotify:playlist:37i9dQZF1DXcBWIGoYBM5M
```

- Public: `search`, `track`, `track-credits`, `album`, `album-tracks`, `artist`, `playlist`, `playlist-items`.
- Library: `profile`, `my-playlists`, `liked-tracks`, `is-liked`, `like`, `unlike`.
- Playlists: `playlist-create`, `playlist-update`, `playlist-add`, `playlist-remove`, `playlist-delete`.
- Player: `devices`, `playback`, `play`, `pause`, `resume`, `next`, `previous`, `seek`, `volume`.

`--session-cookie-file` names a file holding the `sp_dc` value; the cookie is never a command argument. Each command
prints JSON on stdout (`null` for a command with no answer), or the error in red on stderr with exit code 1.

## Terms

This is the web player's private API, not Spotify's documented Web API. Spotify does not authorize this use: the
token endpoint's own answer says it is not permitted under the Spotify Developer Terms. Spotify can change or block
it at any time, and an account used through it can be flagged. Prefer an account you can lose.

## Checks

```sh
uvx prek run --stage pre-push --all-files
```

CI runs the same command, on `ubuntu-latest` unless the repository variable `CI_RUNNER` names other runner labels as
JSON. The e2e flows in `e2e/` run by hand against live Spotify when a change needs one.

