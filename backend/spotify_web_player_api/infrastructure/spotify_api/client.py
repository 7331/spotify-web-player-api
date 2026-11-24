from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Self

import httpx

from spotify_web_player_api.infrastructure.spotify_api.auth import WebPlayerAuthenticator
from spotify_web_player_api.infrastructure.spotify_api.enums import SpotifyApiOperation
from spotify_web_player_api.infrastructure.spotify_api.errors import SpotifyApiResponseError, SpotifyApiWebPlayerError
from spotify_web_player_api.infrastructure.spotify_api.schemas import (
    AlbumDetails,
    AlbumTrackEntry,
    ArtistDetails,
    ArtistOverviewVariables,
    FetchPlaylistContentsData,
    FetchPlaylistMetadataData,
    GetAlbumData,
    GetTrackData,
    Page,
    PathfinderExtensionsRequest,
    PathfinderQueryRequest,
    PathfinderResponse,
    PersistedQueryRequest,
    PlaylistDetails,
    PlaylistItem,
    QueryAlbumTracksData,
    QueryArtistOverviewData,
    QueryTrackCreditsData,
    ResourcePageVariables,
    ResourceVariables,
    SearchDesktopData,
    SearchDesktopVariables,
    SpotifyApiRequest,
    SpotifyApiResponse,
    TrackCredits,
    TrackCreditsVariables,
    TrackDetails,
    parse_response,
)
from spotify_web_player_api.infrastructure.spotify_api.types import WebPlayerSession

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
CONNECT_RETRY_COUNT = 2
REJECTED_SESSION_STATUS_CODES = frozenset({httpx.codes.UNAUTHORIZED, httpx.codes.PRECONDITION_FAILED})


class SpotifyApiClient:
    def __init__(self, *, http: httpx.AsyncClient, authenticator: WebPlayerAuthenticator) -> None:
        self.http = http
        self.authenticator = authenticator

    @classmethod
    @asynccontextmanager
    async def open(cls, *, language: str, timeout_seconds: float) -> AsyncGenerator[Self]:
        async with httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(http2=True, retries=CONNECT_RETRY_COUNT),
            headers={"user-agent": USER_AGENT, "accept-language": language},
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=True,
        ) as http:
            yield cls(http=http, authenticator=WebPlayerAuthenticator(http=http))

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
            headers={
                "authorization": f"Bearer {session.credentials.access_token.get_secret_value()}",
                "client-token": session.credentials.client_token.get_secret_value(),
                "spotify-app-version": session.build.client_version,
                "app-platform": "WebPlayer",
                "accept": "application/json",
                "content-type": "application/json;charset=UTF-8",
            },
        )

    async def send_query[DataT: SpotifyApiResponse](
        self,
        operation: SpotifyApiOperation,
        *,
        variables: SpotifyApiRequest,
        response_model: type[PathfinderResponse[DataT]],
    ) -> DataT:
        session = await self.authenticator.get_session(operation)
        response = await self.send_query_request(operation, variables=variables, session=session)
        if response.status_code in REJECTED_SESSION_STATUS_CODES:
            await self.authenticator.forget_session(session)
            session = await self.authenticator.get_session(operation)
            response = await self.send_query_request(operation, variables=variables, session=session)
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
