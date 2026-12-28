from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, AliasPath, Field

from spotify_web_player_api.models import (
    AlbumReference,
    ArtistReference,
    Image,
    NumberedTrack,
    OtherItem,
    PlaylistReference,
    SpotifyModel,
    Track,
)


class SearchTrack(Track):
    uri: str
    album: AlbumReference = Field(validation_alias="albumOfTrack")


class AlbumSummary(AlbumReference):
    album_type: str = Field(validation_alias="type")
    release_year: int | None = Field(default=None, validation_alias=AliasPath("date", "year"))


class SearchAlbum(AlbumSummary):
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))


class SearchArtist(ArtistReference):
    is_verified: bool = Field(validation_alias=AliasPath("onPlatformReputationTrait", "verification", "isVerified"))
    avatar_images: list[Image] = Field(default=[], validation_alias=AliasPath("visuals", "avatarImage", "sources"))


class SearchEntry[ResultT](SpotifyModel):
    result: ResultT | None = Field(validation_alias=AliasChoices("data", AliasPath("item", "data")))


class SearchReply(SpotifyModel):
    tracks: list[SearchEntry[SearchTrack]] = Field(validation_alias=AliasPath("tracksV2", "items"))
    albums: list[SearchEntry[SearchAlbum]] = Field(validation_alias=AliasPath("albumsV2", "items"))
    artists: list[SearchEntry[SearchArtist]] = Field(validation_alias=AliasPath("artists", "items"))
    playlists: list[SearchEntry[PlaylistReference]] = Field(validation_alias=AliasPath("playlists", "items"))


class SearchResults(SpotifyModel):
    tracks: list[SearchTrack]
    albums: list[SearchAlbum]
    artists: list[SearchArtist]
    playlists: list[PlaylistReference]


class TrackAlbum(AlbumReference):
    album_type: str = Field(validation_alias="type")
    released_at: datetime | None = Field(default=None, validation_alias=AliasPath("date", "isoString"))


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


class AlbumTrack(NumberedTrack):
    uri: str
    play_count: int | None = Field(default=None, validation_alias="playcount")


class TrackEntry[TrackT: Track](SpotifyModel):
    track: TrackT


class AlbumDetails(TrackAlbum):
    typename: Literal["Album"] = Field(validation_alias="__typename")
    label: str | None = None
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))
    track_count: int = Field(validation_alias=AliasPath("tracksV2", "totalCount"))


class ArtistTopTrack(Track):
    uri: str
    play_count: int | None = Field(default=None, validation_alias="playcount")
    album_uri: str = Field(validation_alias=AliasPath("albumOfTrack", "uri"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("albumOfTrack", "coverArt", "sources"))


class ArtistRelease(AlbumSummary):
    label: str | None = None
    track_count: int = Field(validation_alias=AliasPath("tracks", "totalCount"))


class ArtistDetails(SearchArtist):
    typename: Literal["Artist"] = Field(validation_alias="__typename")
    biography: str | None = Field(default=None, validation_alias=AliasPath("profile", "biography", "text"))
    follower_count: int = Field(validation_alias=AliasPath("stats", "followers"))
    monthly_listener_count: int | None = Field(default=None, validation_alias=AliasPath("stats", "monthlyListeners"))
    world_rank: int | None = Field(default=None, validation_alias=AliasPath("stats", "worldRank"))
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    top_tracks: list[TrackEntry[ArtistTopTrack]] = Field(
        validation_alias=AliasPath("discography", "topTracks", "items")
    )
    popular_releases: list[ArtistRelease] = Field(
        validation_alias=AliasPath("discography", "popularReleasesAlbums", "items")
    )


class PlaylistDetails(PlaylistReference):
    typename: Literal["Playlist"] = Field(validation_alias="__typename")
    follower_count: int = Field(validation_alias="followers")
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    item_count: int = Field(validation_alias=AliasPath("content", "totalCount"))


class PlaylistTrack(AlbumTrack):
    typename: Literal["Track"] = Field(validation_alias="__typename")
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
