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
