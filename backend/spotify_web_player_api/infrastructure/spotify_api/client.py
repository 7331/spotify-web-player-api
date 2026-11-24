from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Self
from urllib.parse import quote
import uuid

import httpx
from pydantic import SecretStr

from spotify_web_player_api.infrastructure.spotify_api.auth import WebPlayerAuthenticator, build_authorization_headers
from spotify_web_player_api.infrastructure.spotify_api.enums import PlaylistOperationKind, SpotifyApiOperation
from spotify_web_player_api.infrastructure.spotify_api.errors import SpotifyApiResponseError, SpotifyApiWebPlayerError
from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    AddToLibraryData,
    AddToLibraryVariables,
    AddToPlaylistData,
    AddToPlaylistVariables,
    AlbumDetails,
    AlbumTrackEntry,
    AreEntitiesInLibraryData,
    ArtistDetails,
    ArtistOverviewVariables,
    EmptyVariables,
    EntitiesVariables,
    FetchLibraryTracksData,
    FetchPlaylistContentsData,
    FetchPlaylistMetadataData,
    GetAlbumData,
    GetTrackData,
    LibraryData,
    LibraryEntry,
    LibraryVariables,
    LikedTrackEntry,
    Page,
    PageVariables,
    PathfinderExtensionsRequest,
    PathfinderQueryRequest,
    PathfinderResponse,
    PersistedQueryRequest,
    PlaylistAttributesUpdateRequest,
    PlaylistAttributeValuesRequest,
    PlaylistChangesRequest,
    PlaylistChangesResponse,
    PlaylistCreationRequest,
    PlaylistCreationResponse,
    PlaylistDeltaRequest,
    PlaylistDetails,
    PlaylistItem,
    PlaylistNewAttributesRequest,
    PlaylistOperationRequest,
    ProfileAttributesData,
    QueryAlbumTracksData,
    QueryArtistOverviewData,
    QueryTrackCreditsData,
    RemoveFromLibraryData,
    RemoveFromLibraryVariables,
    RemoveFromPlaylistData,
    RemoveFromPlaylistVariables,
    ResourcePageVariables,
    ResourceVariables,
    RootlistAdditionRequest,
    RootlistItemAttributesRequest,
    RootlistItemRequest,
    RootlistRemovalRequest,
    SearchDesktopData,
    SearchDesktopVariables,
    SpotifyApiRequest,
    SpotifyApiResponse,
    TrackCredits,
    TrackCreditsVariables,
    TrackDetails,
    UserReference,
    parse_response,
)
from spotify_web_player_api.infrastructure.spotify_api.types import WebPlayerSession

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
CONNECT_RETRY_COUNT = 2
PLAYLIST_SERVICE_URL = "https://spclient.wg.spotify.com/playlist/v2"


class SpotifyApiClient:
    def __init__(self, *, http: httpx.AsyncClient, authenticator: WebPlayerAuthenticator) -> None:
        self.http = http
        self.authenticator = authenticator

    @classmethod
    @asynccontextmanager
    async def open(
        cls, *, session_cookie: SecretStr | None, language: str, timeout_seconds: float
    ) -> AsyncGenerator[Self]:
        async with httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(http2=True, retries=CONNECT_RETRY_COUNT),
            headers={"user-agent": USER_AGENT, "accept-language": language},
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=True,
        ) as http:
            yield cls(http=http, authenticator=WebPlayerAuthenticator(http=http, session_cookie=session_cookie))

    async def send_query_request(
        self, operation: SpotifyApiOperation, *, variables: SpotifyApiRequest, session: WebPlayerSession
    ) -> httpx.Response:
        query_hash = session.build.query_hashes.get(operation)
        if query_hash is None:
            raise SpotifyApiWebPlayerError("The web player no longer ships this operation")
        return await self.http.post(
            "https://api-partner.spotify.com/pathfinder/v2/query",
            content=PathfinderQueryRequest(
                variables=variables,
                operation_name=operation,
                extensions=PathfinderExtensionsRequest(persisted_query=PersistedQueryRequest(sha256_hash=query_hash)),
            ).model_dump_json(),
            headers=build_authorization_headers(session),
        )

    async def send_query[DataT: SpotifyApiResponse](
        self,
        operation: SpotifyApiOperation,
        *,
        variables: SpotifyApiRequest,
        response_model: type[PathfinderResponse[DataT]],
    ) -> DataT:
        response = await self.authenticator.send_authorized(
            lambda session: self.send_query_request(operation, variables=variables, session=session),
            operation=operation,
            needs_login=operation.needs_login,
        )
        data = parse_response(response, model=response_model).data
        if data is None:
            raise SpotifyApiResponseError("Spotify answered the query without data")
        return data

    async def search_desktop(self, search_term: str, *, offset: int, limit: int) -> SearchDesktopData:
        return await self.send_query(
            SpotifyApiOperation.SEARCH_DESKTOP,
            variables=SearchDesktopVariables(
                search_term=search_term, offset=offset, limit=limit, number_of_top_results=limit
            ),
            response_model=PathfinderResponse[SearchDesktopData],
        )

    async def get_track(self, uri: str) -> TrackDetails:
        data = await self.send_query(
            SpotifyApiOperation.GET_TRACK,
            variables=ResourceVariables(uri=uri, limit=1),
            response_model=PathfinderResponse[GetTrackData],
        )
        return data.track.get_found()

    async def get_album(self, uri: str) -> AlbumDetails:
        data = await self.send_query(
            SpotifyApiOperation.GET_ALBUM,
            variables=ResourceVariables(uri=uri, limit=1),
            response_model=PathfinderResponse[GetAlbumData],
        )
        return data.album.get_found()

    async def query_album_tracks(self, uri: str, *, offset: int, limit: int) -> Page[AlbumTrackEntry]:
        data = await self.send_query(
            SpotifyApiOperation.QUERY_ALBUM_TRACKS,
            variables=ResourcePageVariables(uri=uri, offset=offset, limit=limit),
            response_model=PathfinderResponse[QueryAlbumTracksData],
        )
        return data.album.get_found().tracks

    async def query_artist_overview(self, uri: str) -> ArtistDetails:
        data = await self.send_query(
            SpotifyApiOperation.QUERY_ARTIST_OVERVIEW,
            variables=ArtistOverviewVariables(uri=uri),
            response_model=PathfinderResponse[QueryArtistOverviewData],
        )
        return data.artist.get_found()

    async def fetch_playlist_metadata(self, uri: str) -> PlaylistDetails:
        data = await self.send_query(
            SpotifyApiOperation.FETCH_PLAYLIST_METADATA,
            variables=ResourceVariables(uri=uri, limit=1),
            response_model=PathfinderResponse[FetchPlaylistMetadataData],
        )
        return data.playlist.get_found()

    async def fetch_playlist_contents(self, uri: str, *, offset: int, limit: int) -> Page[PlaylistItem]:
        data = await self.send_query(
            SpotifyApiOperation.FETCH_PLAYLIST_CONTENTS,
            variables=ResourceVariables(uri=uri, offset=offset, limit=limit),
            response_model=PathfinderResponse[FetchPlaylistContentsData],
        )
        return data.playlist.get_found().items

    async def query_track_credits(self, track_uri: str) -> TrackCredits:
        data = await self.send_query(
            SpotifyApiOperation.QUERY_TRACK_CREDITS,
            variables=TrackCreditsVariables(track_uri=track_uri),
            response_model=PathfinderResponse[QueryTrackCreditsData],
        )
        return data.track.get_found()

    async def fetch_profile_attributes(self) -> UserReference:
        data = await self.send_query(
            SpotifyApiOperation.PROFILE_ATTRIBUTES,
            variables=EmptyVariables(),
            response_model=PathfinderResponse[ProfileAttributesData],
        )
        return data.profile

    async def fetch_library_playlists(self, *, offset: int, limit: int) -> Page[LibraryEntry]:
        data = await self.send_query(
            SpotifyApiOperation.LIBRARY,
            variables=LibraryVariables(offset=offset, limit=limit, filters=("Playlists",)),
            response_model=PathfinderResponse[LibraryData],
        )
        return data.entries

    async def fetch_library_tracks(self, *, offset: int, limit: int) -> Page[LikedTrackEntry]:
        data = await self.send_query(
            SpotifyApiOperation.FETCH_LIBRARY_TRACKS,
            variables=PageVariables(offset=offset, limit=limit),
            response_model=PathfinderResponse[FetchLibraryTracksData],
        )
        return data.tracks

    async def check_entities_in_library(self, uris: Sequence[str]) -> list[bool]:
        data = await self.send_query(
            SpotifyApiOperation.ARE_ENTITIES_IN_LIBRARY,
            variables=EntitiesVariables(uris=tuple(uris)),
            response_model=PathfinderResponse[AreEntitiesInLibraryData],
        )
        return [lookup.is_saved for lookup in data.lookups]

    async def add_to_library(self, uris: Sequence[str]) -> None:
        await self.send_query(
            SpotifyApiOperation.ADD_TO_LIBRARY,
            variables=AddToLibraryVariables(library_item_uris=tuple(uris), interaction_id=str(uuid.uuid4())),
            response_model=PathfinderResponse[AddToLibraryData],
        )

    async def remove_from_library(self, uris: Sequence[str]) -> None:
        await self.send_query(
            SpotifyApiOperation.REMOVE_FROM_LIBRARY,
            variables=RemoveFromLibraryVariables(library_item_uris=tuple(uris)),
            response_model=PathfinderResponse[RemoveFromLibraryData],
        )

    async def add_to_playlist(self, playlist_uri: str, *, item_uris: Sequence[str]) -> None:
        await self.send_query(
            SpotifyApiOperation.ADD_TO_PLAYLIST,
            variables=AddToPlaylistVariables(playlist_item_uris=tuple(item_uris), playlist_uri=playlist_uri),
            response_model=PathfinderResponse[AddToPlaylistData],
        )

    async def remove_from_playlist(self, playlist_uri: str, *, uids: Sequence[str]) -> None:
        await self.send_query(
            SpotifyApiOperation.REMOVE_FROM_PLAYLIST,
            variables=RemoveFromPlaylistVariables(uids=tuple(uids), playlist_uri=playlist_uri),
            response_model=PathfinderResponse[RemoveFromPlaylistData],
        )

    async def send_playlist_request[ResponseT: SpotifyApiResponse](
        self, path: str, *, body: SpotifyApiRequest, response_model: type[ResponseT]
    ) -> ResponseT:
        response = await self.authenticator.send_authorized(
            lambda session: self.http.post(
                f"{PLAYLIST_SERVICE_URL}{path}",
                content=body.model_dump_json(exclude_none=True),
                headers=build_authorization_headers(session),
            ),
            operation=None,
            needs_login=True,
        )
        return parse_response(response, model=response_model)

    async def create_playlist(self, name: str) -> str:
        created = await self.send_playlist_request(
            "/playlist",
            body=PlaylistCreationRequest(
                operations=(
                    PlaylistOperationRequest(
                        kind=PlaylistOperationKind.UPDATE_LIST_ATTRIBUTES,
                        update_list_attributes=PlaylistAttributesUpdateRequest(
                            new_attributes=PlaylistNewAttributesRequest(
                                values=PlaylistAttributeValuesRequest(name=name)
                            )
                        ),
                    ),
                )
            ),
            response_model=PlaylistCreationResponse,
        )
        return created.uri

    async def update_playlist_attributes(self, playlist_id: str, *, name: str | None, description: str | None) -> None:
        await self.send_playlist_request(
            f"/playlist/{quote(playlist_id, safe='')}/changes",
            body=PlaylistChangesRequest(
                deltas=(
                    PlaylistDeltaRequest(
                        operations=(
                            PlaylistOperationRequest(
                                kind=PlaylistOperationKind.UPDATE_LIST_ATTRIBUTES,
                                update_list_attributes=PlaylistAttributesUpdateRequest(
                                    new_attributes=PlaylistNewAttributesRequest(
                                        values=PlaylistAttributeValuesRequest(name=name, description=description)
                                    )
                                ),
                            ),
                        )
                    ),
                )
            ),
            response_model=PlaylistChangesResponse,
        )

    async def send_rootlist_change(self, operation: PlaylistOperationRequest, *, username: str) -> None:
        await self.send_playlist_request(
            f"/user/{quote(username, safe='')}/rootlist/changes",
            body=PlaylistChangesRequest(deltas=(PlaylistDeltaRequest(operations=(operation,)),)),
            response_model=PlaylistChangesResponse,
        )

    async def add_playlist_to_rootlist(self, playlist_uri: str, *, username: str) -> None:
        await self.send_rootlist_change(
            PlaylistOperationRequest(
                kind=PlaylistOperationKind.ADD,
                addition=RootlistAdditionRequest(
                    items=(
                        RootlistItemRequest(
                            uri=playlist_uri,
                            attributes=RootlistItemAttributesRequest(
                                timestamp=str(int(datetime.now(UTC).timestamp() * 1000))
                            ),
                        ),
                    )
                ),
            ),
            username=username,
        )

    async def remove_playlist_from_rootlist(self, playlist_uri: str, *, username: str) -> None:
        await self.send_rootlist_change(
            PlaylistOperationRequest(
                kind=PlaylistOperationKind.REMOVE,
                removal=RootlistRemovalRequest(items=(RootlistItemRequest(uri=playlist_uri),)),
            ),
            username=username,
        )
