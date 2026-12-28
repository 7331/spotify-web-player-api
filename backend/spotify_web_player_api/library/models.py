from datetime import datetime
from typing import Literal

from pydantic import AliasPath, Field

from spotify_web_player_api.models import AlbumReference, ArtistReference, Image, OtherItem, SpotifyModel, UserReference


class LibraryPlaylist(SpotifyModel):
    typename: Literal["Playlist"] = Field(validation_alias="__typename")
    uri: str
    name: str
    description: str
    owner: UserReference = Field(validation_alias=AliasPath("ownerV2", "data"))
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("images", "items", 0, "sources"))
    can_edit_items: bool = Field(validation_alias=AliasPath("currentUserCapabilities", "canEditItems"))


class LibraryEntry(SpotifyModel):
    added_at: datetime = Field(validation_alias=AliasPath("addedAt", "isoString"))
    content: LibraryPlaylist | OtherItem = Field(union_mode="left_to_right", validation_alias=AliasPath("item", "data"))


class LikedTrack(SpotifyModel):
    typename: Literal["Track"] = Field(validation_alias="__typename")
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    track_number: int
    disc_number: int
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: list[ArtistReference] = Field(validation_alias=AliasPath("artists", "items"))
    album: AlbumReference = Field(validation_alias="albumOfTrack")


class LikedTrackEntry(SpotifyModel):
    uri: str = Field(validation_alias=AliasPath("track", "_uri"))
    added_at: datetime = Field(validation_alias=AliasPath("addedAt", "isoString"))
    content: LikedTrack | OtherItem = Field(union_mode="left_to_right", validation_alias=AliasPath("track", "data"))
