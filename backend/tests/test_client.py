import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
import traceback
from typing import override
from unittest import IsolatedAsyncioTestCase

import httpx
from pydantic import SecretStr
from pydantic_core import from_json, to_json

from spotify_web_player_api.catalogue.service import CatalogueService
from spotify_web_player_api.client import SpotifyClient
from spotify_web_player_api.enums import SpotifyResourceKind

IDENTIFIER = "0" * 22
COOKIE = "made-up-cookie"
SCRIPTS = "/cdn/build/web-player"
PAGE = (
    '<script id="appServerConfig" type="text/plain">eyJjbGllbnRWZXJzaW9uIjoiMS4yIn0=</script>'
    f'<script src="https://open.spotifycdn.com{SCRIPTS}/web-player.0a.js"></script>'
)
MAIN_SCRIPT = (
    '[{secret:"newer",version:2},{secret:"older",version:1}];"fetchPlaylistContents","query","main-hash";'
    'r.u=e=>""+(({7:"credits"})[e]||e)+"."+({7:"aa",8:"bb"})[e]+".js"'
)


class ClientTest(IsolatedAsyncioTestCase):
    """Made-up Spotify replies, so no test needs the network or an account."""

    async def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        await asyncio.sleep(0)
        replies = self.replies[request.url.path]
        status, reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if status == 0:
            raise httpx.ConnectError("No connection", request=request)
        content = reply.encode() if type(reply) is str else to_json(reply)
        headers = {} if status == 200 else {"retry-after": "7", "set-cookie": COOKIE}
        return httpx.Response(status, content=content, headers=headers)

    @override
    async def asyncSetUp(self) -> None:
        self.requests: list[httpx.Request] = []
        self.replies: dict[str, list[tuple[int, object]]] = {
            "/": [(200, PAGE)],
            f"{SCRIPTS}/web-player.0a.js": [(200, MAIN_SCRIPT)],
            f"{SCRIPTS}/credits.aa.js": [(200, '"queryTrackCreditsGroupedModal","query","chunk-hash"')],
            f"{SCRIPTS}/8.bb.js": [(200, "")],
            "/api/token": [self.build_token("made-up-access")],
            "/v1/clienttoken": [(200, {"granted_token": {"token": "made-up-client"}})],
            "/pathfinder/v2/query": [self.build_page(["a"], total_count=1)],
        }
        self.httpx_client = httpx.AsyncClient(transport=httpx.MockTransport(self.answer))
        self.addAsyncCleanup(self.httpx_client.aclose)
        self.catalogue = self.build_catalogue()

    def build_catalogue(self, *, session_cookie: str | None = None) -> CatalogueService:
        cookie = None if session_cookie is None else SecretStr(session_cookie)
        return CatalogueService(spotify_client=SpotifyClient(httpx_client=self.httpx_client, session_cookie=cookie))

    def build_token(
        self, access_token: str, *, seconds_left: int = 3600, is_anonymous: bool = True
    ) -> tuple[int, object]:
        expires_at = datetime.now(UTC) + timedelta(seconds=seconds_left)
        return 200, {
            "accessToken": access_token,
            "clientId": "made-up-id",
            "isAnonymous": is_anonymous,
            "accessTokenExpirationTimestampMs": int(expires_at.timestamp() * 1000),
        }

    def build_page(self, uids: Sequence[str], *, total_count: int, typename: str = "Episode") -> tuple[int, object]:
        items = [{"uid": uid, "itemV2": {"data": {"__typename": typename}}} for uid in uids]
        return 200, {"data": {"playlistV2": {"content": {"items": items, "totalCount": total_count}}}}

    def list_requests(self, path: str) -> list[httpx.Request]:
        return [request for request in self.requests if request.url.path == path]

    def read_authorizations(self) -> list[str]:
        return [request.headers["authorization"] for request in self.list_requests("/pathfinder/v2/query")]

    async def test_calls_that_start_together_share_one_sign_in(self) -> None:
        async with asyncio.TaskGroup() as calls:
            for _ in range(3):
                calls.create_task(self.catalogue.fetch_playlist_items(IDENTIFIER))
        [token_request] = self.list_requests("/api/token")
        self.assertEqual(token_request.url.params["totpVer"], "2")
        self.assertRegex(token_request.url.params["totp"], r"^\d{6}$")
        self.assertNotIn("cookie", token_request.headers)
        self.assertEqual(self.read_authorizations(), ["Bearer made-up-access"] * 3)
        self.assertIn(b"main-hash", self.requests[-1].content)

    async def test_a_session_about_to_expire_is_renewed_with_the_same_player(self) -> None:
        self.replies["/api/token"] = [self.build_token("first", seconds_left=30), self.build_token("second")]
        for _ in range(3):
            await self.catalogue.fetch_playlist_items(IDENTIFIER)
        self.assertEqual(self.read_authorizations(), ["Bearer first", "Bearer second", "Bearer second"])
        self.assertEqual(len(self.list_requests("/")), 1)

    async def test_the_player_is_loaded_again_when_its_password_stops_working(self) -> None:
        self.replies["/api/token"] = [
            self.build_token("first", seconds_left=30),
            (400, {}),
            self.build_token("second"),
        ]
        for _ in range(2):
            await self.catalogue.fetch_playlist_items(IDENTIFIER)
        self.assertEqual(self.read_authorizations(), ["Bearer first", "Bearer second"])
        self.assertEqual(len(self.list_requests("/")), 2)

    async def test_a_dropped_session_is_replaced_and_the_call_sent_once_more(self) -> None:
        for status in (401, 412):
            with self.subTest(status=status):
                self.requests.clear()
                self.catalogue = self.build_catalogue()
                self.replies["/api/token"] = [self.build_token("first"), self.build_token("second")]
                self.replies["/pathfinder/v2/query"] = [(status, {}), self.build_page(["a"], total_count=1)]
                await self.catalogue.fetch_playlist_items(IDENTIFIER)
                self.assertEqual(self.read_authorizations(), ["Bearer first", "Bearer second"])

    async def test_a_call_is_sent_at_most_twice_and_other_errors_only_once(self) -> None:
        for status, expected_count in ((401, 2), (429, 1), (500, 1)):
            with self.subTest(status=status):
                self.requests.clear()
                self.replies["/pathfinder/v2/query"] = [(status, {})]
                with self.assertRaises(httpx.HTTPStatusError):
                    await self.catalogue.fetch_playlist_items(IDENTIFIER)
                self.assertEqual(len(self.read_authorizations()), expected_count)

    async def test_the_cookie_goes_to_the_token_address_only(self) -> None:
        self.replies["/api/token"] = [self.build_token("made-up-access", is_anonymous=False)]
        await self.build_catalogue(session_cookie=COOKIE).fetch_playlist_items(IDENTIFIER)
        with_cookie = [request for request in self.requests if COOKIE in str(request.headers.get("cookie"))]
        self.assertEqual([request.url.path for request in with_cookie], ["/api/token"])

    async def test_a_rejected_cookie_raises_before_anything_else_is_sent(self) -> None:
        with self.assertRaises(PermissionError):
            await self.build_catalogue(session_cookie=COOKIE).fetch_playlist_items(IDENTIFIER)
        self.assertEqual(self.requests[-1].url.path, "/api/token")

    async def test_a_cookie_that_no_header_can_hold_raises_without_showing_it(self) -> None:
        for cookie in (f"{COOKIE}\n", f"{COOKIE} ", f"{COOKIE}é"):
            with self.subTest(cookie=cookie), self.assertRaises(ValueError) as raised:
                self.build_catalogue(session_cookie=cookie)
            self.assertNotIn(COOKIE, repr(raised.exception))

    async def test_a_query_outside_the_main_script_is_looked_up_once(self) -> None:
        self.replies["/pathfinder/v2/query"] = [
            (200, {"data": {"trackUnion": {"creditsTrait": {"contributors": {"items": []}}}}})
        ]
        for _ in range(2):
            self.assertEqual(await self.catalogue.fetch_track_credits(IDENTIFIER), [])
        self.assertIn(b"chunk-hash", self.requests[-1].content)
        with self.assertRaises(RuntimeError):
            await self.catalogue.fetch_artist(IDENTIFIER)
        script_paths = [request.url.path for request in self.requests if request.url.path.startswith(SCRIPTS)]
        self.assertEqual(len(script_paths), len(set(script_paths)))

    async def test_every_page_is_read_and_a_maximum_cuts_the_list(self) -> None:
        pages = [self.build_page(["a", "b"], total_count=3), self.build_page(["c"], total_count=3)]
        for maximum_count, expected_uids, expected_offsets in ((None, ["a", "b", "c"], [0, 2]), (1, ["a"], [0])):
            with self.subTest(maximum_count=maximum_count):
                self.requests.clear()
                self.replies["/pathfinder/v2/query"] = [*pages]
                items = await self.catalogue.fetch_playlist_items(IDENTIFIER, maximum_count=maximum_count)
                self.assertEqual([item.uid for item in items], expected_uids)
                bodies = [from_json(request.content) for request in self.list_requests("/pathfinder/v2/query")]
                self.assertEqual([body["variables"]["offset"] for body in bodies], expected_offsets)

    async def test_nonpositive_maximum_stops_before_reading_any_page(self) -> None:
        for maximum_count in (0, -1):
            with self.subTest(maximum_count=maximum_count):
                with self.assertRaisesRegex(ValueError, "maximum_count"):
                    await self.catalogue.fetch_playlist_items(IDENTIFIER, maximum_count=maximum_count)
                self.assertEqual(self.requests, [])

    async def test_a_negative_page_total_is_not_an_empty_playlist(self) -> None:
        self.replies["/pathfinder/v2/query"] = [self.build_page([], total_count=-1)]
        with self.assertRaisesRegex(ValueError, "total"):
            await self.catalogue.fetch_playlist_items(IDENTIFIER)

    async def test_a_list_that_ends_early_or_holds_an_unreadable_track_raises(self) -> None:
        self.replies["/pathfinder/v2/query"] = [
            self.build_page(["a"], total_count=2),
            self.build_page([], total_count=2),
        ]
        with self.assertRaises(RuntimeError):
            await self.catalogue.fetch_playlist_items(IDENTIFIER)
        self.replies["/pathfinder/v2/query"] = [self.build_page(["a"], total_count=1, typename="Track")]
        with self.assertRaises(ValueError):
            await self.catalogue.fetch_playlist_items(IDENTIFIER)

    async def test_a_missing_resource_raises_lookup_error(self) -> None:
        self.replies["/pathfinder/v2/query"] = [(200, {"data": {"playlistV2": {"__typename": "NotFound"}}})]
        with self.assertRaises(LookupError):
            await self.catalogue.fetch_playlist_items(IDENTIFIER)

    async def test_links_uris_and_identifiers_become_uris(self) -> None:
        kinds = [SpotifyResourceKind.TRACK, SpotifyResourceKind.PLAYLIST]
        for reference, expected_uri in {
            f" {IDENTIFIER}\n": f"spotify:track:{IDENTIFIER}",
            f"spotify:playlist:{IDENTIFIER}": f"spotify:playlist:{IDENTIFIER}",
            f"spotify:user:someone:playlist:{IDENTIFIER}": f"spotify:playlist:{IDENTIFIER}",
            f"https://open.spotify.com/intl-de/track/{IDENTIFIER}?si=abc": f"spotify:track:{IDENTIFIER}",
        }.items():
            with self.subTest(reference=reference):
                self.assertEqual(self.catalogue.spotify_client.resolve_uri(reference, kinds=kinds), expected_uri)
        for reference in (f"spotify:album:{IDENTIFIER}", f"spotify:track:{IDENTIFIER}0", "spotify:track:short", ""):
            with self.subTest(reference=reference), self.assertRaises(ValueError):
                self.catalogue.spotify_client.resolve_uri(reference, kinds=kinds)

    async def test_no_error_shows_a_token_the_cookie_or_the_password(self) -> None:
        token = self.build_token("made-up-access", is_anonymous=False)
        for path, reply in (
            ("/api/token", (429, "made-up-access")),
            ("/api/token", (0, None)),
            ("/v1/clienttoken", (500, "made-up-client")),
            ("/v1/clienttoken", (0, None)),
            ("/v1/clienttoken", (200, {"other": "made-up-client"})),
            ("/pathfinder/v2/query", (429, "made-up-access")),
            ("/pathfinder/v2/query", (0, None)),
        ):
            with self.subTest(path=path, status=reply[0]):
                self.requests.clear()
                self.replies["/api/token"] = [token]
                self.replies["/v1/clienttoken"] = [(200, {"granted_token": {"token": "made-up-client"}})]
                self.replies[path] = [reply]
                with self.assertRaises((httpx.HTTPError, ValueError)) as raised:
                    await self.build_catalogue(session_cookie=COOKIE).fetch_playlist_items(IDENTIFIER)
                error = raised.exception
                shown = [repr(error), *traceback.format_exception(error)]
                match error:
                    case httpx.HTTPStatusError(request=request, response=response):
                        shown += [str(request.url), str(request.headers.raw), str(response.headers.raw), response.text]
                        self.assertEqual(response.headers["retry-after"], "7")
                    case httpx.RequestError(request=request):
                        shown += [str(request.url), str(request.headers.raw)]
                [token_request] = self.list_requests("/api/token")
                for secret in ("made-up-access", "made-up-client", COOKIE, token_request.url.params["totp"]):
                    self.assertNotIn(secret, "\n".join(shown))
