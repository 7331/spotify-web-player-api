from datetime import datetime
from enum import StrEnum
import secrets
from typing import Annotated, Final, Literal, Never, Self

import httpx
from pydantic import AliasPath, BaseModel, ConfigDict, Field, SecretStr, SerializeAsAny, ValidationError
from pydantic.alias_generators import to_camel

MAXIMUM_DEVICE_VOLUME: Final[int] = 65535


class SpotifyApiError(Exception):
    pass


class SpotifyApiStatusError(SpotifyApiError):
    def __init__(self, message: str, *, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


class SpotifyApiRateLimitedError(SpotifyApiStatusError):
    def __init__(self, message: str, *, status_code: int, retry_after_seconds: float | None) -> None:
        super().__init__(message, status_code=status_code)
        self.retry_after_seconds = retry_after_seconds


class SpotifyApiResponseError(SpotifyApiError):
    pass


class SpotifyApiNotFoundError(SpotifyApiError):
    pass


class SpotifyApiWebPlayerError(SpotifyApiError):
    pass


class SpotifyApiLoginError(SpotifyApiError):
    pass


class SpotifyApiConnectionError(SpotifyApiError):
    pass


class SpotifyApiOperation(StrEnum):
    SEARCH_DESKTOP = "searchDesktop"
    GET_TRACK = "getTrack"
    GET_ALBUM = "getAlbum"
    QUERY_ALBUM_TRACKS = "queryAlbumTracks"
    QUERY_ARTIST_OVERVIEW = "queryArtistOverview"
    FETCH_PLAYLIST_METADATA = "fetchPlaylistMetadata"
    FETCH_PLAYLIST_CONTENTS = "fetchPlaylistContents"
    QUERY_TRACK_CREDITS = "queryTrackCreditsGroupedModal"
    PROFILE_ATTRIBUTES = "profileAttributes"
    LIBRARY = "libraryV3"
    FETCH_LIBRARY_TRACKS = "fetchLibraryTracks"
    ARE_ENTITIES_IN_LIBRARY = "areEntitiesInLibrary"
    ADD_TO_LIBRARY = "addToLibrary"
    REMOVE_FROM_LIBRARY = "removeFromLibrary"
    ADD_TO_PLAYLIST = "addToPlaylist"
    REMOVE_FROM_PLAYLIST = "removeFromPlaylist"

    @property
    def needs_login(self) -> bool:
        return self in SIGNED_IN_OPERATIONS


SIGNED_IN_OPERATIONS: Final[frozenset[SpotifyApiOperation]] = frozenset(
    {
        SpotifyApiOperation.PROFILE_ATTRIBUTES,
        SpotifyApiOperation.LIBRARY,
        SpotifyApiOperation.FETCH_LIBRARY_TRACKS,
        SpotifyApiOperation.ARE_ENTITIES_IN_LIBRARY,
        SpotifyApiOperation.ADD_TO_LIBRARY,
        SpotifyApiOperation.REMOVE_FROM_LIBRARY,
        SpotifyApiOperation.ADD_TO_PLAYLIST,
        SpotifyApiOperation.REMOVE_FROM_PLAYLIST,
    }
)


class PlaylistOperationKind(StrEnum):
    UPDATE_LIST_ATTRIBUTES = "UPDATE_LIST_ATTRIBUTES"
    ADD = "ADD"
    REMOVE = "REM"


class PlayerCommandEndpoint(StrEnum):
    PLAY = "play"
    PAUSE = "pause"
    RESUME = "resume"
    SKIP_NEXT = "skip_next"
    SKIP_PREVIOUS = "skip_prev"
    SEEK_TO = "seek_to"


class SpotifyApiRequest(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", alias_generator=to_camel, validate_by_name=True, serialize_by_alias=True
    )


class SpotifyApiResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", alias_generator=to_camel)


def require_successful_response(response: httpx.Response) -> None:
    if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
        retry_after = response.headers.get("retry-after", "")
        raise SpotifyApiRateLimitedError(
            "Spotify is rate limiting this address",
            status_code=response.status_code,
            retry_after_seconds=float(retry_after) if retry_after.isdecimal() else None,
        )
    if response.is_error:
        raise SpotifyApiStatusError(f"Spotify answered {response.status_code}", status_code=response.status_code)


def parse_response[ResponseT: SpotifyApiResponse](response: httpx.Response, *, model: type[ResponseT]) -> ResponseT:
    require_successful_response(response)
    try:
        return model.model_validate_json(response.content)
    except ValidationError as error:
        raise SpotifyApiResponseError("Spotify's answer no longer matches the expected shape") from error


class ApplicationServerConfigurationResponse(SpotifyApiResponse):
    client_version: str


class AccessTokenResponse(SpotifyApiResponse):
    access_token: SecretStr
    client_id: str
    expires_at: datetime = Field(validation_alias="accessTokenExpirationTimestampMs")
    is_anonymous: bool


class ClientTokenDeviceRequest(SpotifyApiRequest):
    model_config = ConfigDict(alias_generator=None)

    device_brand: str = "unknown"
    device_model: str = "unknown"
    os: str = "linux"
    os_version: str = "unknown"
    device_id: str
    device_type: str = "computer"


class ClientTokenDataRequest(SpotifyApiRequest):
    model_config = ConfigDict(alias_generator=None)

    client_version: str
    client_id: str
    js_sdk_data: ClientTokenDeviceRequest


class ClientTokenRequest(SpotifyApiRequest):
    model_config = ConfigDict(alias_generator=None)

    client_data: ClientTokenDataRequest


class GrantedTokenResponse(SpotifyApiResponse):
    token: SecretStr


class ClientTokenResponse(SpotifyApiResponse):
    granted_token: GrantedTokenResponse = Field(validation_alias="granted_token")


class PersistedQueryRequest(SpotifyApiRequest):
    version: int = 1
    sha256_hash: str


class PathfinderExtensionsRequest(SpotifyApiRequest):
    persisted_query: PersistedQueryRequest


class PathfinderQueryRequest(SpotifyApiRequest):
    variables: SerializeAsAny[SpotifyApiRequest]
    operation_name: str
    extensions: PathfinderExtensionsRequest


class SearchDesktopVariables(SpotifyApiRequest):
    search_term: str
    offset: int
    limit: int
    number_of_top_results: int
    include_audiobooks: bool = False
    include_artist_has_concerts_field: bool = False
    include_pre_releases: bool = False
    include_album_pre_releases: bool = False
    include_authors: bool = False
    include_episode_content_ratings_v2: bool = False
    section_filters: tuple[str, ...] = ("GENERIC",)


class ResourceVariables(SpotifyApiRequest):
    uri: str
    locale: str = ""
    offset: int = 0
    limit: int
    enable_watch_feed_entrypoint: bool = False
    include_episode_content_ratings_v2: bool = True


class ResourcePageVariables(SpotifyApiRequest):
    uri: str
    offset: int
    limit: int


class ArtistOverviewVariables(SpotifyApiRequest):
    uri: str
    locale: str = ""
    pre_release_v2: bool = False
    include_music_video_previews: bool = False


class TrackCreditsVariables(SpotifyApiRequest):
    track_uri: str


class PathfinderErrorResponse(SpotifyApiResponse):
    message: str


class PathfinderResponse[DataT](SpotifyApiResponse):
    data: DataT | None = None
    errors: tuple[PathfinderErrorResponse, ...] = ()


class Page[ItemT](SpotifyApiResponse):
    items: tuple[ItemT, ...]
    total_count: int


class DataEnvelope[DataT](SpotifyApiResponse):
    data: DataT | None = None


class ItemEnvelope[DataT](SpotifyApiResponse):
    item: DataEnvelope[DataT]


class FoundResource(SpotifyApiResponse):
    def get_found(self) -> Self:
        return self


class MissingResource(SpotifyApiResponse):
    typename: Literal["NotFound"] = Field(validation_alias="__typename")

    def get_found(self) -> Never:
        raise SpotifyApiNotFoundError("Spotify has no resource with this URI")


class Image(SpotifyApiResponse):
    url: str
    width: int | None = None
    height: int | None = None


class ArtistReference(SpotifyApiResponse):
    uri: str
    name: str = Field(validation_alias=AliasPath("profile", "name"))


class UserReference(SpotifyApiResponse):
    uri: str
    name: str | None = None
    username: str


class AlbumReference(SpotifyApiResponse):
    uri: str
    name: str
    cover_images: tuple[Image, ...] = Field(default=(), validation_alias=AliasPath("coverArt", "sources"))


class SearchTrack(SpotifyApiResponse):
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("artists", "items"))
    album: AlbumReference = Field(validation_alias="albumOfTrack")


class SearchAlbum(SpotifyApiResponse):
    uri: str
    name: str
    album_type: str = Field(validation_alias="type")
    release_year: int | None = Field(default=None, validation_alias=AliasPath("date", "year"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("artists", "items"))
    cover_images: tuple[Image, ...] = Field(default=(), validation_alias=AliasPath("coverArt", "sources"))


class SearchArtist(SpotifyApiResponse):
    uri: str
    name: str = Field(validation_alias=AliasPath("profile", "name"))
    is_verified: bool = Field(validation_alias=AliasPath("onPlatformReputationTrait", "verification", "isVerified"))
    avatar_images: tuple[Image, ...] = Field(
        default=(), validation_alias=AliasPath("visuals", "avatarImage", "sources")
    )


class SearchPlaylist(SpotifyApiResponse):
    uri: str
    name: str
    description: str
    owner: UserReference = Field(validation_alias=AliasPath("ownerV2", "data"))
    cover_images: tuple[Image, ...] = Field(default=(), validation_alias=AliasPath("images", "items", 0, "sources"))


class SearchDesktopData(SpotifyApiResponse):
    tracks: Page[ItemEnvelope[SearchTrack]] = Field(validation_alias=AliasPath("searchV2", "tracksV2"))
    albums: Page[DataEnvelope[SearchAlbum]] = Field(validation_alias=AliasPath("searchV2", "albumsV2"))
    artists: Page[DataEnvelope[SearchArtist]] = Field(validation_alias=AliasPath("searchV2", "artists"))
    playlists: Page[DataEnvelope[SearchPlaylist]] = Field(validation_alias=AliasPath("searchV2", "playlists"))


class TrackAlbum(SpotifyApiResponse):
    uri: str
    name: str
    album_type: str = Field(validation_alias="type")
    released_at: datetime | None = Field(default=None, validation_alias=AliasPath("date", "isoString"))
    cover_images: tuple[Image, ...] = Field(default=(), validation_alias=AliasPath("coverArt", "sources"))


class TrackDetails(FoundResource):
    typename: Literal["Track"] = Field(validation_alias="__typename")
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    track_number: int
    play_count: int | None = Field(default=None, validation_alias="playcount")
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    first_artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("firstArtist", "items"))
    other_artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("otherArtists", "items"))
    album: TrackAlbum = Field(validation_alias="albumOfTrack")

    @property
    def artists(self) -> tuple[ArtistReference, ...]:
        return self.first_artists + self.other_artists


class GetTrackData(SpotifyApiResponse):
    track: Annotated[TrackDetails | MissingResource, Field(discriminator="typename")] = Field(
        validation_alias="trackUnion"
    )


class AlbumTrack(SpotifyApiResponse):
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    track_number: int
    disc_number: int
    play_count: int | None = Field(default=None, validation_alias="playcount")
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("artists", "items"))


class AlbumTrackEntry(SpotifyApiResponse):
    track: AlbumTrack


class AlbumDetails(FoundResource):
    typename: Literal["Album"] = Field(validation_alias="__typename")
    uri: str
    name: str
    album_type: str = Field(validation_alias="type")
    label: str | None = None
    released_at: datetime | None = Field(default=None, validation_alias=AliasPath("date", "isoString"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("artists", "items"))
    cover_images: tuple[Image, ...] = Field(default=(), validation_alias=AliasPath("coverArt", "sources"))
    track_count: int = Field(validation_alias=AliasPath("tracksV2", "totalCount"))


class GetAlbumData(SpotifyApiResponse):
    album: Annotated[AlbumDetails | MissingResource, Field(discriminator="typename")] = Field(
        validation_alias="albumUnion"
    )


class AlbumTracks(FoundResource):
    typename: Literal["Album"] = Field(validation_alias="__typename")
    tracks: Page[AlbumTrackEntry] = Field(validation_alias="tracksV2")


class QueryAlbumTracksData(SpotifyApiResponse):
    album: Annotated[AlbumTracks | MissingResource, Field(discriminator="typename")] = Field(
        validation_alias="albumUnion"
    )


class ArtistTopTrack(SpotifyApiResponse):
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    play_count: int | None = Field(default=None, validation_alias="playcount")
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("artists", "items"))
    album_uri: str = Field(validation_alias=AliasPath("albumOfTrack", "uri"))
    cover_images: tuple[Image, ...] = Field(
        default=(), validation_alias=AliasPath("albumOfTrack", "coverArt", "sources")
    )


class ArtistTopTrackEntry(SpotifyApiResponse):
    track: ArtistTopTrack


class ArtistRelease(SpotifyApiResponse):
    uri: str
    name: str
    album_type: str = Field(validation_alias="type")
    label: str | None = None
    release_year: int | None = Field(default=None, validation_alias=AliasPath("date", "year"))
    track_count: int = Field(validation_alias=AliasPath("tracks", "totalCount"))
    cover_images: tuple[Image, ...] = Field(default=(), validation_alias=AliasPath("coverArt", "sources"))


class ArtistDetails(FoundResource):
    typename: Literal["Artist"] = Field(validation_alias="__typename")
    uri: str
    name: str = Field(validation_alias=AliasPath("profile", "name"))
    biography: str | None = Field(default=None, validation_alias=AliasPath("profile", "biography", "text"))
    is_verified: bool = Field(validation_alias=AliasPath("onPlatformReputationTrait", "verification", "isVerified"))
    follower_count: int = Field(validation_alias=AliasPath("stats", "followers"))
    monthly_listener_count: int | None = Field(default=None, validation_alias=AliasPath("stats", "monthlyListeners"))
    world_rank: int | None = Field(default=None, validation_alias=AliasPath("stats", "worldRank"))
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    avatar_images: tuple[Image, ...] = Field(
        default=(), validation_alias=AliasPath("visuals", "avatarImage", "sources")
    )
    top_tracks: tuple[ArtistTopTrackEntry, ...] = Field(validation_alias=AliasPath("discography", "topTracks", "items"))
    popular_releases: tuple[ArtistRelease, ...] = Field(
        validation_alias=AliasPath("discography", "popularReleasesAlbums", "items")
    )


class QueryArtistOverviewData(SpotifyApiResponse):
    artist: Annotated[ArtistDetails | MissingResource, Field(discriminator="typename")] = Field(
        validation_alias="artistUnion"
    )


class PlaylistDetails(FoundResource):
    typename: Literal["Playlist"] = Field(validation_alias="__typename")
    uri: str
    name: str
    description: str
    follower_count: int = Field(validation_alias="followers")
    share_url: str = Field(validation_alias=AliasPath("sharingInfo", "shareUrl"))
    owner: UserReference = Field(validation_alias=AliasPath("ownerV2", "data"))
    cover_images: tuple[Image, ...] = Field(default=(), validation_alias=AliasPath("images", "items", 0, "sources"))
    item_count: int = Field(validation_alias=AliasPath("content", "totalCount"))


class FetchPlaylistMetadataData(SpotifyApiResponse):
    playlist: Annotated[PlaylistDetails | MissingResource, Field(discriminator="typename")] = Field(
        validation_alias="playlistV2"
    )


class PlaylistTrack(SpotifyApiResponse):
    typename: Literal["Track"] = Field(validation_alias="__typename")
    uri: str
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("trackDuration", "totalMilliseconds"))
    track_number: int
    disc_number: int
    play_count: int | None = Field(default=None, validation_alias="playcount")
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("artists", "items"))
    album: AlbumReference = Field(validation_alias="albumOfTrack")

    def find_item(self) -> PlaylistTrack | None:
        return self


class OtherItem[ItemT](SpotifyApiResponse):
    model_config = ConfigDict(regex_engine="python-re")

    typename: str = Field(validation_alias="__typename", pattern=r"^(?!(Track|Playlist)$)")

    def find_item(self) -> ItemT | None:
        return None


class PlaylistItem(SpotifyApiResponse):
    uid: str
    added_at: datetime | None = Field(default=None, validation_alias=AliasPath("addedAt", "isoString"))
    content: Annotated[PlaylistTrack | OtherItem[PlaylistTrack], Field(union_mode="left_to_right")] = Field(
        validation_alias=AliasPath("itemV2", "data")
    )

    @property
    def track(self) -> PlaylistTrack | None:
        return self.content.find_item()


class PlaylistContents(FoundResource):
    typename: Literal["Playlist"] = Field(validation_alias="__typename")
    items: Page[PlaylistItem] = Field(validation_alias="content")


class FetchPlaylistContentsData(SpotifyApiResponse):
    playlist: Annotated[PlaylistContents | MissingResource, Field(discriminator="typename")] = Field(
        validation_alias="playlistV2"
    )


class TrackContributor(SpotifyApiResponse):
    name: str
    role: str
    role_group: str = Field(validation_alias=AliasPath("roleGroup", "name"))
    uri: str | None = None


class TrackCredits(FoundResource):
    typename: Literal["Track"] = Field(validation_alias="__typename")
    contributors: tuple[TrackContributor, ...] = Field(
        validation_alias=AliasPath("creditsTrait", "contributors", "items")
    )


class QueryTrackCreditsData(SpotifyApiResponse):
    track: Annotated[TrackCredits | MissingResource, Field(discriminator="typename")] = Field(
        validation_alias="trackUnion"
    )


class EmptyVariables(SpotifyApiRequest):
    pass


class PageVariables(SpotifyApiRequest):
    offset: int
    limit: int


class LibraryVariables(SpotifyApiRequest):
    offset: int
    limit: int
    filters: tuple[str, ...]
    order: str | None = None
    text_filter: str = ""
    features: tuple[str, ...] = ()
    folder_uri: str | None = None
    flatten: bool = True
    expanded_folders: tuple[str, ...] = ()
    include_folders_when_flattening: bool = False


class EntitiesVariables(SpotifyApiRequest):
    uris: tuple[str, ...]


class AddToLibraryVariables(SpotifyApiRequest):
    library_item_uris: tuple[str, ...]
    interaction_id: str


class RemoveFromLibraryVariables(SpotifyApiRequest):
    library_item_uris: tuple[str, ...]


class PlaylistPositionVariables(SpotifyApiRequest):
    move_type: str = "BOTTOM_OF_PLAYLIST"
    from_uid: str | None = None


class AddToPlaylistVariables(SpotifyApiRequest):
    playlist_item_uris: tuple[str, ...]
    playlist_uri: str
    new_position: PlaylistPositionVariables = PlaylistPositionVariables()


class RemoveFromPlaylistVariables(SpotifyApiRequest):
    uids: tuple[str, ...]
    playlist_uri: str


class ProfileAttributesData(SpotifyApiResponse):
    profile: UserReference = Field(validation_alias=AliasPath("me", "profile"))


class LibraryPlaylist(SpotifyApiResponse):
    typename: Literal["Playlist"] = Field(validation_alias="__typename")
    uri: str
    name: str
    description: str
    owner: UserReference = Field(validation_alias=AliasPath("ownerV2", "data"))
    cover_images: tuple[Image, ...] = Field(default=(), validation_alias=AliasPath("images", "items", 0, "sources"))
    can_edit_items: bool = Field(validation_alias=AliasPath("currentUserCapabilities", "canEditItems"))

    def find_item(self) -> LibraryPlaylist | None:
        return self


class LibraryEntry(SpotifyApiResponse):
    added_at: datetime = Field(validation_alias=AliasPath("addedAt", "isoString"))
    content: Annotated[LibraryPlaylist | OtherItem[LibraryPlaylist], Field(union_mode="left_to_right")] = Field(
        validation_alias=AliasPath("item", "data")
    )

    @property
    def playlist(self) -> LibraryPlaylist | None:
        return self.content.find_item()


class LibraryData(SpotifyApiResponse):
    entries: Page[LibraryEntry] = Field(validation_alias=AliasPath("me", "libraryV3"))


class LikedTrack(SpotifyApiResponse):
    typename: Literal["Track"] = Field(validation_alias="__typename")
    name: str
    duration_milliseconds: int = Field(validation_alias=AliasPath("duration", "totalMilliseconds"))
    track_number: int
    disc_number: int
    content_rating: str = Field(validation_alias=AliasPath("contentRating", "label"))
    is_playable: bool = Field(validation_alias=AliasPath("playability", "playable"))
    artists: tuple[ArtistReference, ...] = Field(validation_alias=AliasPath("artists", "items"))
    album: AlbumReference = Field(validation_alias="albumOfTrack")

    def find_item(self) -> LikedTrack | None:
        return self


class LikedTrackEntry(SpotifyApiResponse):
    uri: str = Field(validation_alias=AliasPath("track", "_uri"))
    added_at: datetime = Field(validation_alias=AliasPath("addedAt", "isoString"))
    content: Annotated[LikedTrack | OtherItem[LikedTrack], Field(union_mode="left_to_right")] = Field(
        validation_alias=AliasPath("track", "data")
    )

    @property
    def track(self) -> LikedTrack | None:
        return self.content.find_item()


class FetchLibraryTracksData(SpotifyApiResponse):
    tracks: Page[LikedTrackEntry] = Field(validation_alias=AliasPath("me", "library", "tracks"))


class LibraryLookup(SpotifyApiResponse):
    is_saved: bool = Field(validation_alias=AliasPath("data", "saved"))


class AreEntitiesInLibraryData(SpotifyApiResponse):
    lookups: tuple[LibraryLookup, ...] = Field(validation_alias="lookup")


class AddToLibraryData(SpotifyApiResponse):
    confirmation: Literal["AddLibraryItemsResponse"] = Field(
        validation_alias=AliasPath("addLibraryItems", "__typename")
    )


class RemoveFromLibraryData(SpotifyApiResponse):
    confirmation: Literal["RemoveLibraryItemsResponse"] = Field(
        validation_alias=AliasPath("removeLibraryItems", "__typename")
    )


class AddToPlaylistData(SpotifyApiResponse):
    confirmation: Literal["AddItemsToPlaylistPayload"] = Field(
        validation_alias=AliasPath("addItemsToPlaylist", "__typename")
    )


class RemoveFromPlaylistData(SpotifyApiResponse):
    confirmation: Literal["RemoveItemsFromPlaylistPayload"] = Field(
        validation_alias=AliasPath("removeItemsFromPlaylist", "__typename")
    )


class PlaylistAttributeValuesRequest(SpotifyApiRequest):
    name: str | None = None
    description: str | None = None


class RootlistItemRequest(SpotifyApiRequest):
    uri: str
    attributes: dict[str, str] | None = None


class RootlistAdditionRequest(SpotifyApiRequest):
    items: tuple[RootlistItemRequest, ...]
    add_first: bool = True


class RootlistRemovalRequest(SpotifyApiRequest):
    items: tuple[RootlistItemRequest, ...]
    items_as_key: bool = True


class PlaylistOperationRequest(SpotifyApiRequest):
    kind: PlaylistOperationKind
    update_list_attributes: dict[str, dict[str, PlaylistAttributeValuesRequest]] | None = None
    addition: RootlistAdditionRequest | None = Field(default=None, alias="add")
    removal: RootlistRemovalRequest | None = Field(default=None, alias="rem")


class PlaylistCreationRequest(SpotifyApiRequest):
    operations: tuple[PlaylistOperationRequest, ...] = Field(alias="ops")


class PlaylistDeltaRequest(SpotifyApiRequest):
    operations: tuple[PlaylistOperationRequest, ...] = Field(alias="ops")
    information: dict[str, dict[str, str]] = Field(default={"source": {"client": "WEBPLAYER"}}, alias="info")


class PlaylistChangesRequest(SpotifyApiRequest):
    deltas: tuple[PlaylistDeltaRequest, ...]


class PlaylistCreationResponse(SpotifyApiResponse):
    uri: str


class PlaylistChangesResponse(SpotifyApiResponse):
    revision: str


class ConnectRequest(SpotifyApiRequest):
    model_config = ConfigDict(alias_generator=None)


class ConnectResponse(SpotifyApiResponse):
    model_config = ConfigDict(alias_generator=None)


class PlayerCommandLoggingRequest(ConnectRequest):
    page_instance_ids: tuple[str, ...] = ()
    interaction_ids: tuple[str, ...] = ()
    command_id: str = Field(default_factory=lambda: secrets.token_hex(16))


class PlayerCommandRequest(ConnectRequest):
    endpoint: PlayerCommandEndpoint
    logging_parameters: PlayerCommandLoggingRequest = Field(
        default_factory=PlayerCommandLoggingRequest, alias="logging_params"
    )


class PlayerContextRequest(ConnectRequest):
    uri: str
    url: str
    metadata: dict[str, str] = {}


class PlayCommandRequest(PlayerCommandRequest):
    context: PlayerContextRequest
    play_origin: dict[str, str] = {"feature_identifier": "harmony", "referrer_identifier": "your_library"}
    options: dict[str, bool | int] = {"initially_paused": False, "seek_to": 0}


class SeekCommandRequest(PlayerCommandRequest):
    value: int
    position: int
    relative: str = "beginning"


class PlayerCommandEnvelopeRequest(ConnectRequest):
    command: SerializeAsAny[PlayerCommandRequest]


class VolumeRequest(ConnectRequest):
    volume: int


class PlayerCommandResponse(ConnectResponse):
    acknowledgement_id: str = Field(validation_alias="ack_id")


class DealerConnectionMessage(ConnectResponse):
    connection_id: str = Field(validation_alias=AliasPath("headers", "Spotify-Connection-Id"))


class ConnectDevice(ConnectResponse):
    device_id: str
    name: str
    device_type: str
    can_play: bool = False
    volume: int = 0

    @property
    def volume_percent(self) -> int:
        return round(self.volume * 100 / MAXIMUM_DEVICE_VOLUME)


class ConnectPlayerState(ConnectResponse):
    track_uri: str | None = Field(default=None, validation_alias=AliasPath("track", "uri"))
    context_uri: str | None = None
    is_playing: bool = False
    is_paused: bool = False
    position_milliseconds: int = Field(default=0, validation_alias="position_as_of_timestamp")
    duration_milliseconds: int = Field(default=0, validation_alias="duration")


class ConnectCluster(ConnectResponse):
    devices: dict[str, ConnectDevice] = {}
    active_device_id: str | None = None
    player_state: ConnectPlayerState | None = None
