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
