import asyncio
from unittest.mock import MagicMock
import json
import pytest

from googleapiclient.errors import HttpError
from httplib2 import Response
from core.material_schema import Material
from youtube.gateway import YouTubeGateway, YouTubeGatewayError


def build_client_returning_language(language_code):
    snippet = {"title": "title", "channelTitle": "channel"}
    if language_code is not None:
        snippet["defaultAudioLanguage"] = language_code
    video = {
        "id": "abc123",
        "snippet": snippet,
        "contentDetails": {"duration": "PT5M"},
        "statistics": {},
    }
    client = MagicMock()
    client.videos().list().execute.return_value = {"items": [video]}
    return client


@pytest.mark.parametrize(
    "language_code, expected_language",
    [
        ("en-US", "en"),
        ("en-IN", "en"),
        ("ar-EG", "ar"),
        ("ar", "ar"),
        ("und", None),
        (None, None),
    ],
)
def test_video_language_has_no_region(language_code, expected_language):
    gateway = YouTubeGateway(build_client_returning_language(language_code))

    videos = asyncio.run(gateway.fetch_videos(["abc123"]))

    assert videos[0].language == expected_language


@pytest.mark.parametrize(
    "title, expected_hint",
    [
        ("شرح JWT من الأساسيات", True),
        ("[Arabic - بالعربي] JWT Authentication", True),
        ("JWT Authentication Tutorial", False),
        ("JWT 101 🔐", False),
    ],
)
def test_reports_whether_the_title_has_arabic_letters(title, expected_hint):
    material = Material(
        kind="video",
        youtube_id="abc123",
        title=title,
        channel="channel",
        duration_seconds=300,
        video_count=1,
    )

    assert material.model_dump()["title_has_arabic"] is expected_hint
    assert material.language is None


def build_http_error(status, reason):
    body = {"error": {"message": reason, "errors": [{"reason": reason}]}}
    return HttpError(Response({"status": status}), json.dumps(body).encode())


def build_client_failing_to_list_playlist(status, reason):
    playlist = {"id": "PLbroken", "snippet": {"title": "t", "channelTitle": "c"}}
    client = MagicMock()
    client.playlists().list().execute.return_value = {"items": [playlist]}
    client.playlistItems().list().execute.side_effect = build_http_error(status, reason)
    return client


@pytest.mark.parametrize(
    "status, reason",
    [(404, "playlistNotFound"), (403, "playlistItemsNotAccessible")],
)
def test_skips_an_unavailable_playlist(status, reason):
    client = build_client_failing_to_list_playlist(status, reason)

    playlists = asyncio.run(YouTubeGateway(client).fetch_playlists(["PLbroken"]))

    assert playlists == []


def test_an_exhausted_quota_still_fails():
    client = build_client_failing_to_list_playlist(403, "quotaExceeded")

    with pytest.raises(YouTubeGatewayError):
        asyncio.run(YouTubeGateway(client).fetch_playlists(["PLbroken"]))
