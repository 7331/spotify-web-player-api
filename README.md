# spotify-web-player-api

An async Python 3.15 client for Spotify's web player API: search, tracks, albums, artists, public playlists and track
credits as frozen pydantic models. Public data needs no login, developer app or API key.

Derived from [Aran404/SpotAPI](https://github.com/Aran404/SpotAPI) at commit `a227b2d` and rewritten on
[python-backend-template](https://github.com/7331/python-backend-template). Licensed GPL-3.0-only, like its source.
`BACKEND-API.md` holds the rules the code follows, and `AGENTS.md` the rules for agents and pull requests.

## Use it in an app

```toml
dependencies = ["spotify-web-player-api"]

[tool.uv.sources]
spotify-web-player-api = { git = "https://github.com/7331/spotify-web-player-api", subdirectory = "backend" }
```

```python
from spotify_web_player_api import CatalogueService

async with CatalogueService.open() as catalogue:
    results = await catalogue.search("Daft Punk", limit=5)
    track = await catalogue.get_track(results.tracks[0].uri)
    print(track.name, [artist.name for artist in track.artists], track.album.name)
```

Open one service per process and share it. Every method takes a share link, a `spotify:` URI or a bare 22-character
identifier.

| Method | Returns |
| --- | --- |
| `search(query, limit=10)` | `SearchResults` with `tracks`, `albums`, `artists`, `playlists` |
| `get_track(reference)` | `TrackDetails` |
| `list_track_credits(reference)` | `list[TrackContributor]` |
| `get_album(reference)` | `AlbumDetails` |
| `list_album_tracks(reference)` | `list[AlbumTrack]`, every page |
| `get_artist(reference)` | `ArtistDetails` with top tracks and popular releases |
| `get_playlist(reference)` | `PlaylistDetails` |
| `list_playlist_items(reference, maximum_count=None)` | `list[PlaylistItem]`, every page; `item.track` is `None` for an episode or a removed track |

Errors:

- `InvalidSpotifyReferenceError`: the reference is not a link, URI or identifier of the kind the method reads.
- `SpotifyApiNotFoundError`: Spotify has nothing at that URI.
- `SpotifyApiRateLimitedError`: a 429, with `retry_after_seconds` when Spotify names one. Nothing retries it for you.
- `SpotifyApiStatusError`, `SpotifyApiResponseError`, `SpotifyApiWebPlayerError`: Spotify answered with another error
  status, with a body the models no longer match, or with a web player page the client can no longer read. The last
  two mean Spotify changed something and this package needs a fix.
- All of them are `SpotifyApiError` or `CatalogueError`. A network failure leaves as httpx's own `httpx.TransportError`.

## What it keeps

Nothing on disk, no environment variables, no background task, no module state. An open service holds one HTTP/2
connection pool and, in memory, the web player's current build (its version, the persisted query hashes and the secret
its one-time passwords come from) and one anonymous token. The first call of a process costs about two seconds: the
web player page, its main script, and two token requests. An operation whose hash is not in the main script (search,
artists and credits are not) downloads the player's other script chunks once, about one more second. The token lasts
about an hour and is renewed inside the first call that finds it within a minute of expiry.

## Command line

```sh
cd backend
uv run spotify-web-player-api search "daft punk" --limit 3
uv run spotify-web-player-api track https://open.spotify.com/track/0DiWol3AO6WpXZgp0goxAV
uv run spotify-web-player-api playlist-items 37i9dQZF1DXcBWIGoYBM5M --maximum-count 10
```

Commands: `search`, `track`, `track-credits`, `album`, `album-tracks`, `artist`, `playlist`, `playlist-items`. Each
prints JSON on stdout, or one red line on stderr with exit code 1.

## Terms

This is the web player's private API, not Spotify's documented Web API. Spotify does not authorize this use: the
token endpoint's own answer says it is not permitted under the Spotify Developer Terms. Spotify can change or block
it at any time.

## Checks

```sh
uvx prek run --stage pre-push --all-files
```

CI runs the same command, on `ubuntu-latest` unless the repository variable `CI_RUNNER` names other runner labels as
JSON. The e2e flows in `e2e/` run by hand against live Spotify when a change needs one.

## Update from the template

```sh
uvx copier update --trust
```

The tree must be clean. It never overwrites this file or `AGENTS.md`. Each
[release](https://github.com/7331/python-backend-template/releases) lists the steps an update needs by hand.
`AGENTS.md` lists what this client dropped from the template, so an update that brings one of those files back is
deleted again in the same change.
