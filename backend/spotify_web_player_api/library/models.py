from datetime import datetime
from typing import Literal

from pydantic import AliasPath, Field

from spotify_web_player_api.models import AlbumReference, OtherItem, PlaylistReference, SpotifyModel, Track


class LibraryPlaylist(PlaylistReference):
    typename: Literal["Playlist"] = Field(validation_alias="__typename")
    can_edit_items: bool = Field(validation_alias=AliasPath("currentUserCapabilities", "canEditItems"))


class LibraryEntry(SpotifyModel):
    added_at: datetime = Field(validation_alias=AliasPath("addedAt", "isoString"))
    content: LibraryPlaylist | OtherItem = Field(union_mode="left_to_right", validation_alias=AliasPath("item", "data"))


class LikedTrack(Track):
    typename: Literal["Track"] = Field(validation_alias="__typename")
    track_number: int
    disc_number: int
    album: AlbumReference = Field(validation_alias="albumOfTrack")


class LikedTrackEntry(SpotifyModel):
    uri: str = Field(validation_alias=AliasPath("track", "_uri"))
    added_at: datetime = Field(validation_alias=AliasPath("addedAt", "isoString"))
    content: LikedTrack | OtherItem = Field(union_mode="left_to_right", validation_alias=AliasPath("track", "data"))
