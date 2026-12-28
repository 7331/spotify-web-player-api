from datetime import datetime

from pydantic import AliasPath, BaseModel, ConfigDict, Field, SecretStr
from pydantic.alias_generators import to_camel


class SpotifyModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, validate_by_name=True, extra="ignore")


class WebPlayerBuild(SpotifyModel):
    client_version: str
    one_time_password_secret: SecretStr
    one_time_password_version: int
    query_hashes: dict[str, str]
    chunk_urls: list[str]


class WebPlayerSession(SpotifyModel):
    build: WebPlayerBuild
    access_token: SecretStr
    client_token: SecretStr
    expires_at: datetime


class Page[ItemT](SpotifyModel):
    items: list[ItemT]
    total_count: int


class Image(SpotifyModel):
    url: str
    width: int | None = None
    height: int | None = None


class ArtistReference(SpotifyModel):
    uri: str
    name: str = Field(validation_alias=AliasPath("profile", "name"))


class UserReference(SpotifyModel):
    uri: str
    name: str | None = None
    username: str


class AlbumReference(SpotifyModel):
    uri: str
    name: str
    cover_images: list[Image] = Field(default=[], validation_alias=AliasPath("coverArt", "sources"))


class OtherItem(SpotifyModel):
    typename: str = Field(validation_alias="__typename")
