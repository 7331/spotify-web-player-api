from datetime import datetime

from pydantic import BaseModel, ConfigDict, SecretStr


class WebPlayerBuild(BaseModel):
    model_config = ConfigDict(frozen=True)

    client_version: str
    one_time_password_secret: SecretStr
    one_time_password_version: int
    query_hashes: dict[str, str]
    chunk_urls: tuple[str, ...]


class WebPlayerCredentials(BaseModel):
    model_config = ConfigDict(frozen=True)

    access_token: SecretStr
    client_token: SecretStr
    expires_at: datetime


class WebPlayerSession(BaseModel):
    model_config = ConfigDict(frozen=True)

    build: WebPlayerBuild
    credentials: WebPlayerCredentials
