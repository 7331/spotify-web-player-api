from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, AliasPath, Field

from spotify_web_player_api.models import AlbumReference, ArtistReference, Image, OtherItem, SpotifyModel, UserReference


class SearchTrack(SpotifyModel):
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))
    album: AlbumReference = Field(validation_alias="albumOfTrack")


class SearchAlbum(SpotifyModel):
    uri: str
    name: str
    album_type: str = Field(validation_alias="type")
    release_year: int | None = Field(default=None, validation_alias=AliasPath("date", "year"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("coverArt", "sources"))


class SearchArtist(SpotifyModel):
    uri: str
    name: str = Field(validation_alias=AliasPath("profile", "name"))
    is_verified: bool = Field(validation_alias=AliasPath("onPlatformReputationTrait", "verification", "isVerified"))
    avatar_images: list[Image] = Field(default=[], validation_alias=AliasPath("visuals", "avatarImage", "sources"))


class SearchPlaylist(SpotifyModel):
    uri: str
    name: str
    description: str
    owner: UserReference = Field(validation_alias=AliasPath("ownerV2", "data"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("images", "items", 0, "sources"))


class SearchEntry[ResultT](SpotifyModel):
    result: ResultT | None = Field(default=None, validation_alias=AliasChoices("data", AliasPath("item", "data")))


class SearchReply(SpotifyModel):
    tracks: list[SearchEntry[SearchTrack]] = Field(validation_alias=AliasPath("tracksV2", "items"))
    albums: list[SearchEntry[SearchAlbum]] = Field(validation_alias=AliasPath("albumsV2", "items"))
    artists: list[SearchEntry[SearchArtist]] = Field(validation_alias=AliasPath("artists", "items"))
    playlists: list[SearchEntry[SearchPlaylist]] = Field(validation_alias=AliasPath("playlists", "items"))


class SearchResults(SpotifyModel):
    tracks: list[SearchTrack]
    albums: list[SearchAlbum]
    artists: list[SearchArtist]
    playlists: list[SearchPlaylist]


class TrackAlbum(SpotifyModel):
    uri: str
    name: str
    album_type: str = Field(validation_alias="type")
    released_at: datetime | None = Field(default=None, validation_alias=AliasPath("date", "isoString"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("coverArt", "sources"))


class TrackDetails(SpotifyModel):
    typename: Literal["Track"] = Field(validation_alias="__typename")
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    track_number: int
    play_count: int | None = Field(default=None, validation_alias="playcount")
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    first_artists: list[ArtistReference] = Field(validation_alias=AliasPath("firstArtist", "items"))
    other_artists: list[ArtistReference] = Field(validation_alias=AliasPath("otherArtists", "items"))
    album: TrackAlbum = Field(validation_alias="albumOfTrack")


class AlbumTrack(SpotifyModel):
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    track_number: int
    disc_number: int
    play_count: int | None = Field(default=None, validation_alias="playcount")
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))


class AlbumTrackEntry(SpotifyModel):
    track: AlbumTrack


class AlbumDetails(SpotifyModel):
    typename: Literal["Album"] = Field(validation_alias="__typename")
    uri: str
    name: str
    album_type: str = Field(validation_alias="type")
    label: str | None = None
    released_at: datetime | None = Field(default=None, validation_alias=AliasPath("date", "isoString"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("coverArt", "sources"))
    track_count: int = Field(validation_alias=AliasPath("tracksV2", "totalCount"))


class ArtistTopTrack(SpotifyModel):
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    play_count: int | None = Field(default=None, validation_alias="playcount")
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))
    album_uri: str = Field(validation_alias=AliasPath("albumOfTrack", "uri"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("albumOfTrack", "coverArt", "sources"))


class ArtistTopTrackEntry(SpotifyModel):
    track: ArtistTopTrack


class ArtistRelease(SpotifyModel):
    uri: str
    name: str
    album_type: str = Field(validation_alias="type")
    label: str | None = None
    release_year: int | None = Field(default=None, validation_alias=AliasPath("date", "year"))
    track_count: int = Field(validation_alias=AliasPath("tracks", "totalCount"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("coverArt", "sources"))


class ArtistDetails(SpotifyModel):
    typename: Literal["Artist"] = Field(validation_alias="__typename")
    uri: str
    name: str = Field(validation_alias=AliasPath("profile", "name"))
    biography: str | None = Field(default=None, validation_alias=AliasPath("profile", "biography", "text"))
    is_verified: bool = Field(validation_alias=AliasPath("onPlatformReputationTrait", "verification", "isVerified"))
    follower_count: int = Field(validation_alias=AliasPath("stats", "followers"))
    monthly_listener_count: int | None = Field(default=None, validation_alias=AliasPath("stats", "monthlyListeners"))
    world_rank: int | None = Field(default=None, validation_alias=AliasPath("stats", "worldRank"))
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    avatar_images: list[Image] = Field(default=[], validation_alias=AliasPath("visuals", "avatarImage", "sources"))
    top_tracks: list[ArtistTopTrackEntry] = Field(validation_alias=AliasPath("discography", "topTracks", "items"))
    popular_releases: list[ArtistRelease] = Field(
        validation_alias=AliasPath("discography", "popularReleasesAlbums", "items")
    )


class PlaylistDetails(SpotifyModel):
    typename: Literal["Playlist"] = Field(validation_alias="__typename")
    uri: str
    name: str
    description: str
    follower_count: int = Field(validation_alias="followers")
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    owner: UserReference = Field(validation_alias=AliasPath("ownerV2", "data"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("images", "items", 0, "sources"))
    item_count: int = Field(validation_alias=AliasPath("content", "totalCount"))


class PlaylistTrack(SpotifyModel):
    typename: Literal["Track"] = Field(validation_alias="__typename")
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("trackDuration", "totalMilliseconds"))
    track_number: int
    disc_number: int
    play_count: int | None = Field(default=None, validation_alias="playcount")
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))
    album: AlbumReference = Field(validation_alias="albumOfTrack")


class PlaylistItem(SpotifyModel):
    uid: str
    added_at: datetime | None = Field(default=None, validation_alias=AliasPath("addedAt", "isoString"))
    content: PlaylistTrack | OtherItem = Field(union_mode="left_to_right", validation_alias=AliasPath("itemV2", "data"))


class TrackContributor(SpotifyModel):
    name: str
    role: str
    role_group: str = Field(validation_alias=AliasPath("roleGroup", "name"))
    uri: str | None = None
