# Example responses

What each method gives you, as the command line prints it. In Python you get the model named above the example, with
the same field names: `track.album.name`. Every name, number and identifier here is made up.

`tests/test_responses.py` compares each example with its model, so a changed field fails the tests until this page
is changed too.

The commands run in this repository. `~/.spotify-cookie` is a file with your `sp_dc` cookie, see the
[README](../README.md#command-line).

## Catalogue: no login

### `CatalogueService.search(query, limit=10)`

Returns `SearchResults`. `limit` counts for each of the four lists.

```sh
uv run spotify-web-player-api search "the examples" --limit 1
```

```json
{
  "tracks": [
    {
      "name": "Example Song",
      "duration_milliseconds": 215000,
      "content_rating": "NONE",
      "is_playable": true,
      "artists": [
        {
          "uri": "spotify:artist:ExampleArtist000000001",
          "name": "The Examples"
        }
      ],
      "uri": "spotify:track:ExampleTrack0000000001",
      "album": {
        "uri": "spotify:album:ExampleAlbum0000000001",
        "name": "Example Album",
        "cover_images": [
          {
            "url": "https://i.scdn.co/image/example-cover",
            "width": 300,
            "height": 300
          }
        ]
      }
    }
  ],
  "albums": [
    {
      "uri": "spotify:album:ExampleAlbum0000000001",
      "name": "Example Album",
      "cover_images": [
        {
          "url": "https://i.scdn.co/image/example-cover",
          "width": 300,
          "height": 300
        }
      ],
      "album_type": "ALBUM",
      "release_year": 2026,
      "is_playable": true,
      "artists": [
        {
          "uri": "spotify:artist:ExampleArtist000000001",
          "name": "The Examples"
        }
      ]
    }
  ],
  "artists": [
    {
      "uri": "spotify:artist:ExampleArtist000000001",
      "name": "The Examples",
      "is_verified": true,
      "avatar_images": [
        {
          "url": "https://i.scdn.co/image/example-avatar",
          "width": 300,
          "height": 300
        }
      ]
    }
  ],
  "playlists": [
    {
      "uri": "spotify:playlist:ExamplePlaylist0000001",
      "name": "Road trip",
      "description": "Songs for the car",
      "owner": {
        "uri": "spotify:user:example-user",
        "name": "Example User",
        "username": "example-user"
      },
      "cover_images": [
        {
          "url": "https://i.scdn.co/image/example-playlist",
          "width": 300,
          "height": 300
        }
      ]
    }
  ]
}
```

### `CatalogueService.fetch_track(reference)`

Returns `TrackDetails`.

```sh
uv run spotify-web-player-api track spotify:track:ExampleTrack0000000001
```

```json
{
  "typename": "Track",
  "uri": "spotify:track:ExampleTrack0000000001",
  "name": "Example Song",
  "duration_milliseconds": 215000,
  "track_number": 3,
  "play_count": 1234567,
  "content_rating": "NONE",
  "is_playable": true,
  "share_url": "https://open.spotify.com/track/ExampleTrack0000000001",
  "first_artists": [
    {
      "uri": "spotify:artist:ExampleArtist000000001",
      "name": "The Examples"
    }
  ],
  "other_artists": [],
  "album": {
    "uri": "spotify:album:ExampleAlbum0000000001",
    "name": "Example Album",
    "cover_images": [
      {
        "url": "https://i.scdn.co/image/example-cover",
        "width": 300,
        "height": 300
      }
    ],
    "album_type": "ALBUM",
    "released_at": "2026-01-02T00:00:00Z"
  }
}
```

### `CatalogueService.fetch_track_credits(reference)`

Returns `list[TrackContributor]`. `uri` is `null` for a contributor without a Spotify page.

```sh
uv run spotify-web-player-api track-credits spotify:track:ExampleTrack0000000001
```

```json
[
  {
    "name": "The Examples",
    "role": "Main Artist",
    "role_group": "Artist",
    "uri": "spotify:artist:ExampleArtist000000001"
  },
  {
    "name": "Sam Sample",
    "role": "Producer",
    "role_group": "Production",
    "uri": null
  }
]
```

### `CatalogueService.fetch_album(reference)`

Returns `AlbumDetails`. The tracks come from `fetch_album_tracks`.

```sh
uv run spotify-web-player-api album spotify:album:ExampleAlbum0000000001
```

```json
{
  "uri": "spotify:album:ExampleAlbum0000000001",
  "name": "Example Album",
  "cover_images": [
    {
      "url": "https://i.scdn.co/image/example-cover",
      "width": 300,
      "height": 300
    }
  ],
  "album_type": "ALBUM",
  "released_at": "2026-01-02T00:00:00Z",
  "typename": "Album",
  "label": "Example Records",
  "is_playable": true,
  "share_url": "https://open.spotify.com/album/ExampleAlbum0000000001",
  "artists": [
    {
      "uri": "spotify:artist:ExampleArtist000000001",
      "name": "The Examples"
    }
  ],
  "track_count": 12
}
```

### `CatalogueService.fetch_album_tracks(reference)`

Returns `list[AlbumTrack]`.

```sh
uv run spotify-web-player-api album-tracks spotify:album:ExampleAlbum0000000001
```

```json
[
  {
    "name": "Example Song",
    "duration_milliseconds": 215000,
    "content_rating": "NONE",
    "is_playable": true,
    "artists": [
      {
        "uri": "spotify:artist:ExampleArtist000000001",
        "name": "The Examples"
      }
    ],
    "track_number": 3,
    "disc_number": 1,
    "uri": "spotify:track:ExampleTrack0000000001",
    "play_count": 1234567
  }
]
```

### `CatalogueService.fetch_artist(reference)`

Returns `ArtistDetails`. Each top track sits in its own `track` field.

```sh
uv run spotify-web-player-api artist spotify:artist:ExampleArtist000000001
```

```json
{
  "uri": "spotify:artist:ExampleArtist000000001",
  "name": "The Examples",
  "is_verified": true,
  "avatar_images": [
    {
      "url": "https://i.scdn.co/image/example-avatar",
      "width": 300,
      "height": 300
    }
  ],
  "typename": "Artist",
  "biography": "A made-up band.",
  "follower_count": 52000,
  "monthly_listener_count": 310000,
  "world_rank": null,
  "share_url": "https://open.spotify.com/artist/ExampleArtist000000001",
  "top_tracks": [
    {
      "track": {
        "name": "Example Song",
        "duration_milliseconds": 215000,
        "content_rating": "NONE",
        "is_playable": true,
        "artists": [
          {
            "uri": "spotify:artist:ExampleArtist000000001",
            "name": "The Examples"
          }
        ],
        "uri": "spotify:track:ExampleTrack0000000001",
        "play_count": 1234567,
        "album_uri": "spotify:album:ExampleAlbum0000000001",
        "cover_images": [
          {
            "url": "https://i.scdn.co/image/example-cover",
            "width": 300,
            "height": 300
          }
        ]
      }
    }
  ],
  "popular_releases": [
    {
      "uri": "spotify:album:ExampleAlbum0000000001",
      "name": "Example Album",
      "cover_images": [
        {
          "url": "https://i.scdn.co/image/example-cover",
          "width": 300,
          "height": 300
        }
      ],
      "album_type": "ALBUM",
      "release_year": 2026,
      "label": "Example Records",
      "track_count": 12
    }
  ]
}
```

### `CatalogueService.fetch_playlist(reference)`

Returns `PlaylistDetails`. The tracks come from `fetch_playlist_items`.

```sh
uv run spotify-web-player-api playlist spotify:playlist:ExamplePlaylist0000001
```

```json
{
  "uri": "spotify:playlist:ExamplePlaylist0000001",
  "name": "Road trip",
  "description": "Songs for the car",
  "owner": {
    "uri": "spotify:user:example-user",
    "name": "Example User",
    "username": "example-user"
  },
  "cover_images": [
    {
      "url": "https://i.scdn.co/image/example-playlist",
      "width": 300,
      "height": 300
    }
  ],
  "typename": "Playlist",
  "follower_count": 18,
  "share_url": "https://open.spotify.com/playlist/ExamplePlaylist0000001",
  "item_count": 2
}
```

### `CatalogueService.fetch_playlist_items(reference, maximum_count=None)`

Returns `list[PlaylistItem]`.
The second item is an episode, so its `content` is an `OtherItem`: only the `typename`. Pass `uid` to
`remove_playlist_items`.

```sh
uv run spotify-web-player-api playlist-items spotify:playlist:ExamplePlaylist0000001 --maximum-count 2
```

```json
[
  {
    "uid": "example-item-1",
    "added_at": "2026-01-02T03:04:05Z",
    "content": {
      "name": "Example Song",
      "duration_milliseconds": 215000,
      "content_rating": "NONE",
      "is_playable": true,
      "artists": [
        {
          "uri": "spotify:artist:ExampleArtist000000001",
          "name": "The Examples"
        }
      ],
      "track_number": 3,
      "disc_number": 1,
      "uri": "spotify:track:ExampleTrack0000000001",
      "play_count": 1234567,
      "typename": "Track",
      "album": {
        "uri": "spotify:album:ExampleAlbum0000000001",
        "name": "Example Album",
        "cover_images": [
          {
            "url": "https://i.scdn.co/image/example-cover",
            "width": 300,
            "height": 300
          }
        ]
      }
    }
  },
  {
    "uid": "example-item-2",
    "added_at": "2026-01-02T03:04:05Z",
    "content": {
      "typename": "Episode"
    }
  }
]
```

## Library: with a session cookie

### `LibraryService.fetch_profile()`

Returns `UserReference`.

```sh
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie profile
```

```json
{
  "uri": "spotify:user:example-user",
  "name": "Example User",
  "username": "example-user"
}
```

### `LibraryService.fetch_playlists()`

Returns `list[LibraryPlaylist]`.

```sh
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie my-playlists
```

```json
[
  {
    "uri": "spotify:playlist:ExamplePlaylist0000001",
    "name": "Road trip",
    "description": "Songs for the car",
    "owner": {
      "uri": "spotify:user:example-user",
      "name": "Example User",
      "username": "example-user"
    },
    "cover_images": [
      {
        "url": "https://i.scdn.co/image/example-playlist",
        "width": 300,
        "height": 300
      }
    ],
    "typename": "Playlist",
    "can_edit_items": true
  }
]
```

### `LibraryService.fetch_liked_tracks(maximum_count=None)`

Returns `list[LikedTrackEntry]`.
The track's URI is on the entry, not in `content`. A track Spotify no longer has gives an `OtherItem` as `content`.

```sh
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie liked-tracks --maximum-count 1
```

```json
[
  {
    "uri": "spotify:track:ExampleTrack0000000001",
    "added_at": "2026-01-02T03:04:05Z",
    "content": {
      "name": "Example Song",
      "duration_milliseconds": 215000,
      "content_rating": "NONE",
      "is_playable": true,
      "artists": [
        {
          "uri": "spotify:artist:ExampleArtist000000001",
          "name": "The Examples"
        }
      ],
      "track_number": 3,
      "disc_number": 1,
      "typename": "Track",
      "album": {
        "uri": "spotify:album:ExampleAlbum0000000001",
        "name": "Example Album",
        "cover_images": [
          {
            "url": "https://i.scdn.co/image/example-cover",
            "width": 300,
            "height": 300
          }
        ]
      }
    }
  }
]
```

### `LibraryService.has_liked_track(reference)`

Returns `bool`.

```sh
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie is-liked spotify:track:ExampleTrack0000000001
```

```json
true
```

### `LibraryService.create_playlist(name)`

Returns `str`. The new playlist's URI. This changes your account.

```sh
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie playlist-create "Road trip"
```

```json
"spotify:playlist:ExamplePlaylist0000001"
```

## Player: with a session cookie

### `PlayerService.fetch_devices()`

Returns `list[ConnectDevice]`.
`volume` runs from 0 to 65535, and is `null` when the device doesn't report one.

```sh
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie devices
```

```json
[
  {
    "device_id": "example-device",
    "name": "Desk speaker",
    "device_type": "speaker",
    "can_play": true,
    "volume": 32768
  }
]
```

### `PlayerService.fetch_playback()`

Returns `Playback | None`.
`null` when nothing is playing. `context_uri` is the album, artist or playlist the track plays from.

```sh
uv run spotify-web-player-api --session-cookie-file ~/.spotify-cookie playback
```

```json
{
  "device": {
    "device_id": "example-device",
    "name": "Desk speaker",
    "device_type": "speaker",
    "can_play": true,
    "volume": 32768
  },
  "state": {
    "track_uri": "spotify:track:ExampleTrack0000000001",
    "context_uri": "spotify:playlist:ExamplePlaylist0000001",
    "is_playing": true,
    "is_paused": false,
    "position_milliseconds": 42000,
    "duration_milliseconds": 215000
  }
}
```

## Methods that return nothing

`update_playlist`, `delete_playlist`, `add_playlist_tracks`, `remove_playlist_items`, `add_liked_tracks`,
`remove_liked_tracks`, `play`, `pause`, `resume`, `skip_to_next`, `skip_to_previous`, `seek` and `set_volume` return
`None`, and their commands print `null`. When something goes wrong they raise, see the errors in the
[README](../README.md#use-it-in-an-app).
