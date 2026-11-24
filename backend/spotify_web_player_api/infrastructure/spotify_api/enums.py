from enum import StrEnum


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


SIGNED_IN_OPERATIONS = frozenset(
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
