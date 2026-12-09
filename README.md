# spotify-web-player-api

An async Python 3.15 client for Spotify's web player API, as frozen pydantic models. Search, tracks, albums, artists,
public playlists and track credits need no login, developer app or API key. One browser cookie adds your library,
playlist editing and remote control of your Spotify devices.

Derived from [Aran404/SpotAPI](https://github.com/Aran404/SpotAPI) at commit `a227b2d` and rewritten on the rules
of [python-backend-template](https://github.com/7331/python-backend-template) and of Portal's backend. Licensed
GPL-3.0-only, like its source. `BACKEND-API.md` holds the rules the code follows, and `AGENTS.md` the rules for
agents and pull requests.

## Use it in an app

```toml
dependencies = ["spotify-web-player-api"]

[tool.uv.sources]
spotify-web-player-api = { git = "https://github.com/7331/spotify-web-player-api", subdirectory = "backend" }
```

```python
import asyncio

from pydantic import SecretStr
from spotify_web_player_api import open_spotify_services


async def find_track_uri() -> str:
    async with open_spotify_services() as spotify:
        results = await spotify.catalogue.search("Daft Punk", limit=5)
        track = await spotify.catalogue.get_track(results.tracks[0].uri)
        print(track.name, [artist.name for artist in track.artists], track.album.name)
        return track.uri


async def play_in_new_playlist(track_uri: str, session_cookie: SecretStr) -> None:
    async with open_spotify_services(session_cookie=session_cookie) as spotify:
        playlist_uri = await spotify.playlists.create_playlist("Road trip")
        await spotify.playlists.add_tracks(playlist_uri, track_references=[track_uri])
        await spotify.player.play(playlist_uri)


track_uri = asyncio.run(find_track_uri())
```

Open the services once per process and share them. `open_spotify_services` takes three keyword arguments, all
optional: `session_cookie`, `language` (sent as the `accept-language` header, `"en"` by default) and
`timeout_seconds` (30 by default). Every method that reads a `reference` takes a share link, a `spotify:` URI or a
bare 22-character identifier.

`spotify.catalogue` needs no login:

| Method | Returns |
| --- | --- |
| `search(query, limit=10)` | `SearchResults` with `tracks`, `albums`, `artists`, `playlists` |
| `get_track(reference)` | `TrackDetails` |
| `list_track_credits(reference)` | `list[TrackContributor]` |
| `get_album(reference)` | `AlbumDetails` |
| `list_album_tracks(reference)` | `list[AlbumTrack]`, every page |
| `get_artist(reference)` | `ArtistDetails` with top tracks and popular releases |
| `get_playlist(reference)` | `PlaylistDetails`; with a session cookie also your private playlists |
| `list_playlist_items(reference, maximum_count=None)` | `list[PlaylistItem]`, every page; `item.track` is `None` for an episode or a removed track |

The rest needs `session_cookie`: the value of the `sp_dc` cookie of a signed-in open.spotify.com tab. Nothing else
from the browser is needed. It is a login: keep it in your app's secrets, never in code.

| Method | Does |
| --- | --- |
| `library.get_profile()` | `UserReference`: the account's URI, username and name |
| `library.list_playlists()` | `list[LibraryPlaylist]`, yours and the ones you follow; `can_edit_items` tells them apart |
| `library.list_liked_tracks(maximum_count=None)` | `list[LikedTrackEntry]`, newest first |
| `library.has_liked_track(reference)` | `bool` |
| `library.add_liked_tracks(references)`, `remove_liked_tracks(references)` | like and unlike |
| `playlists.create_playlist(name)` | creates a private playlist in your library, returns its URI |
| `playlists.update_playlist(reference, name=None, description=None)` | renames, sets the description |
| `playlists.add_tracks(reference, track_references=[...])` | appends tracks |
| `playlists.remove_items(reference, uids=[...])` | removes items by the `uid` from `list_playlist_items` |
| `playlists.delete_playlist(reference)` | removes the playlist from your library |
| `player.list_devices()` | `list[ConnectDevice]`: the Spotify apps and speakers that are online |
| `player.find_playback()` | `Playback` (device and state), or `None` when nothing is playing |
| `player.play(reference, device_id=None)` | plays a track, album, artist or playlist on a device |
| `player.pause()`, `resume()`, `skip_to_next()`, `skip_to_previous()` | each takes `device_id=None` |
| `player.seek(position_milliseconds)`, `set_volume(volume_percent)` | each takes `device_id=None` |

A change to a playlist or the library is applied when the call returns, but Spotify's reads can lag it by a few
seconds: a playlist made a moment ago can still read as not found, a rename as the old name. Read back with a short
wait, not at once.

The player is a remote control. It tells one of your Spotify devices what to play; it does not fetch audio, which is
DRM-protected. Without `device_id` a command goes to the device that is playing, or to the only device online. A
command returns once Spotify accepted it, not once the device obeyed: a browser tab nobody has clicked in accepts
`play` and stays silent.

Errors:

- `InvalidSpotifyReferenceError`: the reference is not a link, URI or identifier of the kind the method reads.
- `SpotifyApiNotFoundError`: Spotify has nothing at that URI.
- `SpotifyApiLoginError`: the call needs a session cookie, or Spotify no longer accepts the one it got.
- `NoPlayerDeviceError`: no device is playing and more or fewer than one is online, or the named device is offline.
- `SpotifyApiConnectionError`: Spotify's player websocket could not be opened.
- `SpotifyApiRateLimitedError`: a 429, with `retry_after_seconds` when Spotify names one. Nothing retries it for you.
- `SpotifyApiStatusError`: Spotify answered with another error status. Nothing retries a 5xx for you.
- `SpotifyApiResponseError`: the body no longer matches the models, or a list stopped paging before its total. The
  first means Spotify changed something and this package needs a fix; the second is worth one retry.
- `SpotifyApiWebPlayerError`: the client can no longer read the web player page or its script. Spotify changed
  something and this package needs a fix.
- All of them are `SpotifyApiError`, so one `except SpotifyApiError` catches the library. A network failure leaves
  as httpx's own `httpx.TransportError`.

## What it keeps

Nothing on disk, no environment variables, no background task, no module state. The open services hold one HTTP/2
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
cd backend
uv run spotify-web-player-api search "daft punk" --limit 3
uv run spotify-web-player-api track https://open.spotify.com/track/0DiWol3AO6WpXZgp0goxAV
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie my-playlists
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie play 37i9dQZF1DXcBWIGoYBM5M
```

- Public: `search`, `track`, `track-credits`, `album`, `album-tracks`, `artist`, `playlist`, `playlist-items`.
- Library: `profile`, `my-playlists`, `liked-tracks`, `is-liked`, `like`, `unlike`.
- Playlists: `playlist-create`, `playlist-update`, `playlist-add`, `playlist-remove`, `playlist-delete`.
- Player: `devices`, `playback`, `play`, `pause`, `resume`, `next`, `previous`, `seek`, `volume`.

`--session-cookie-file` names a file holding the `sp_dc` value; the cookie is never a command argument. Each command
prints JSON on stdout (`null` for a command with no answer), or one red line on stderr with exit code 1.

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

