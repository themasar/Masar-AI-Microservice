import asyncio
import re
from itertools import batched
from typing import Any
import logging

from googleapiclient.errors import HttpError
from googleapiclient.discovery import build
from googleapiclient.errors import Error as GoogleApiError
from googleapiclient.http import HttpRequest, build_http
from httplib2 import HttpLib2Error

from core.material_schema import PlaylistDetails, SearchResult, VideoDetails
from core.roadmap_schema import QueryLanguage

SEARCH_RESULTS_PER_QUERY = 5
MAXIMUM_ITEMS_PER_PAGE = 50
UNAVAILABLE_PLAYLIST_REASONS = {"playlistNotFound", "playlistItemsNotAccessible"}

API_KEY_PARAMETER = re.compile(r"([?&]key=)[^&\s\"]+")
logger = logging.getLogger(__name__)


class YouTubeGatewayError(Exception):
    pass


class PlaylistUnavailableError(YouTubeGatewayError):
    pass


class YouTubeGateway:
    def __init__(self, client: Any) -> None:
        self._client = client

    @classmethod
    def from_api_key(cls, api_key: str) -> "YouTubeGateway":
        return cls(build("youtube", "v3", developerKey=api_key))

    async def search(self, text: str, language: QueryLanguage) -> list[SearchResult]:
        return await self._search(text, language, "video,playlist")

    async def search_playlists(
        self, text: str, language: QueryLanguage
    ) -> list[SearchResult]:
        return await self._search(text, language, "playlist")

    async def _search(
        self, text: str, language: QueryLanguage, result_types: str
    ) -> list[SearchResult]:
        request = self._client.search().list(
            part="snippet",
            q=text,
            type=result_types,
            relevanceLanguage=language,
            maxResults=SEARCH_RESULTS_PER_QUERY,
        )
        response = await self._execute(request)
        return [_to_search_result(item) for item in response["items"]]

    async def fetch_videos(self, video_ids: list[str]) -> list[VideoDetails]:
        videos = []
        for id_batch in batched(video_ids, MAXIMUM_ITEMS_PER_PAGE):
            request = self._client.videos().list(
                part="snippet,contentDetails,statistics",
                id=",".join(id_batch),
            )
            response = await self._execute(request)
            videos.extend(_to_video_details(item) for item in response["items"])
        return videos

    async def fetch_playlists(self, playlist_ids: list[str]) -> list[PlaylistDetails]:
        playlists = []
        for id_batch in batched(playlist_ids, MAXIMUM_ITEMS_PER_PAGE):
            request = self._client.playlists().list(
                part="snippet",
                id=",".join(id_batch),
                maxResults=MAXIMUM_ITEMS_PER_PAGE,
            )
            response = await self._execute(request)
            batch = [
                await self._fetch_available_playlist(item) for item in response["items"]
            ]
            playlists.extend(playlist for playlist in batch if playlist is not None)
        return playlists

    async def _fetch_available_playlist(self, item: dict) -> PlaylistDetails | None:
        try:
            video_ids = await self._fetch_playlist_video_ids(item["id"])
        except PlaylistUnavailableError as unavailable_error:
            logger.warning("Skipping playlist %s: %s", item["id"], unavailable_error)
            return None
        return _to_playlist_details(item, video_ids)

    async def _fetch_playlist_video_ids(self, playlist_id: str) -> list[str]:
        playlist_items = self._client.playlistItems()
        request = playlist_items.list(
            part="contentDetails",
            playlistId=playlist_id,
            maxResults=MAXIMUM_ITEMS_PER_PAGE,
        )
        video_ids = []
        while request is not None:
            response = await self._execute(request)
            video_ids.extend(
                item["contentDetails"]["videoId"] for item in response["items"]
            )
            request = playlist_items.list_next(request, response)
        return video_ids

    async def _execute(self, request: HttpRequest) -> dict:
        try:
            return await asyncio.to_thread(request.execute, http=build_http())
        except (GoogleApiError, HttpLib2Error, OSError) as request_error:
            raise _to_gateway_error(request_error) from request_error

    async def fetch_subscriber_counts(self, channel_ids: list[str]) -> dict[str, int]:
        subscriber_counts = {}
        for id_batch in batched(channel_ids, MAXIMUM_ITEMS_PER_PAGE):
            request = self._client.channels().list(
                part="statistics",
                id=",".join(id_batch),
                maxResults=MAXIMUM_ITEMS_PER_PAGE,
            )
            response = await self._execute(request)
            subscriber_counts.update(
                {
                    item["id"]: int(item["statistics"]["subscriberCount"])
                    for item in response.get("items", [])
                    if not item["statistics"].get("hiddenSubscriberCount")
                }
            )
        return subscriber_counts


def _to_gateway_error(request_error: Exception) -> YouTubeGatewayError:
    message = API_KEY_PARAMETER.sub(r"\1REDACTED", str(request_error))
    if _is_unavailable_playlist(request_error):
        return PlaylistUnavailableError(message)
    return YouTubeGatewayError(message)


def _is_unavailable_playlist(request_error: Exception) -> bool:
    if not isinstance(request_error, HttpError):
        return False
    return any(
        detail.get("reason") in UNAVAILABLE_PLAYLIST_REASONS
        for detail in request_error.error_details
        if isinstance(detail, dict)
    )


def _to_search_result(item: dict) -> SearchResult:
    identifier = item["id"]
    if identifier["kind"] == "youtube#playlist":
        return SearchResult(kind="playlist", youtube_id=identifier["playlistId"])
    return SearchResult(kind="video", youtube_id=identifier["videoId"])


def _to_video_details(item: dict) -> VideoDetails:
    snippet = item["snippet"]
    return VideoDetails(
        youtube_id=item["id"],
        title=snippet["title"],
        channel=snippet["channelTitle"],
        description=snippet.get("description", ""),
        duration=item["contentDetails"].get("duration", "PT0S"),
        language=_to_base_language(snippet.get("defaultAudioLanguage")),
        tags=snippet.get("tags", []),
        view_count=item["statistics"].get("viewCount"),
        channel_id=snippet.get("channelId"),
        published_at=snippet.get("publishedAt"),
        like_count=item["statistics"].get("likeCount"),
    )


def _to_base_language(language_code: str | None) -> str | None:
    if language_code is None or language_code == "und":
        return None
    return language_code.split("-")[0].lower()


def _to_playlist_details(item: dict, video_ids: list[str]) -> PlaylistDetails:
    snippet = item["snippet"]
    return PlaylistDetails(
        youtube_id=item["id"],
        title=snippet["title"],
        channel=snippet["channelTitle"],
        description=snippet.get("description", ""),
        video_ids=video_ids,
    )
