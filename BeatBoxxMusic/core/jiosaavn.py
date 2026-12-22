"""Small JioSaavn adapter used as the bot's primary audio source.

The adapter deliberately returns a direct HTTPS audio URL so PyTgCalls/FFmpeg
can stream it without downloading a second copy.  It is also usable in tests
without importing the Telegram application.
"""

import asyncio
import base64
import logging
import re
from typing import Any
from urllib.parse import urlparse

import aiohttp
from Crypto.Cipher import DES

from BeatBoxxMusic.helpers import Track, utils

logger = logging.getLogger(__name__)

API_URL = "https://www.jiosaavn.com/api.php"
DES_KEY = b"38346591"


def is_playlist(url: str) -> bool:
    """Return True for JioSaavn playlist and album collection links."""
    if not url:
        return False
    path = urlparse(url).path.lower().rstrip("/")
    return (
        "jiosaavn.com" in urlparse(url).netloc.lower()
        and (
            "/featured/" in path
            or "/s/playlist/" in path
            or "/playlist/" in path
            or "/album/" in path
        )
    )


def _playlist_token(url: str) -> str | None:
    path = urlparse(url).path.rstrip("/")
    match = re.search(r"/(?:featured|s/playlist|playlist|album)/[^/]+/([^/]+)$", path, re.I)
    if match:
        return match.group(1)
    return path.rsplit("/", 1)[-1] or None


def _duration(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def decode_media_url(encrypted: str | None, quality: str = "_320") -> str | None:
    """Decode JioSaavn's encrypted_media_url into a quality-specific URL."""
    if not encrypted:
        return None
    try:
        raw = base64.b64decode(encrypted)
        decoded = DES.new(DES_KEY, DES.MODE_ECB).decrypt(raw)
        pad = decoded[-1] if decoded else 0
        if 1 <= pad <= DES.block_size and decoded.endswith(bytes([pad]) * pad):
            decoded = decoded[:-pad]
        value = decoded.rstrip(b"\\x00").decode("utf-8", "ignore")
        return value.replace("_96", quality).replace("http://", "https://", 1)
    except Exception as exc:
        logger.debug("JioSaavn URL decode failed: %s", exc)
        return None


def _result_track(item: dict, message_id: int, query: str) -> Track | None:
    info = item.get("more_info") or {}
    media_url = decode_media_url(info.get("encrypted_media_url"))
    if not media_url:
        return None
    duration_sec = _duration(info.get("duration") or item.get("duration"))
    title = item.get("title") or item.get("song") or query
    artists = info.get("artistMap") or {}
    primary = artists.get("primary_artists") or []
    channel = ", ".join(a.get("name", "") for a in primary if a.get("name"))
    album_url = info.get("album_url")
    return Track(
        id=f"saavn:{item.get('id') or title}",
        channel_name=channel,
        duration=utils.format_duration(duration_sec) if duration_sec else "0:00",
        duration_sec=duration_sec,
        title=title[:25],
        thumbnail=(item.get("image") or "").replace("150x150", "500x500"),
        url=item.get("perma_url") or "https://www.jiosaavn.com",
        file_path=media_url,
        message_id=message_id,
        view_count="",
        playlist_url=album_url,
        playlist_type="album" if album_url else None,
        source="jiosaavn",
    )


async def search(query: str, message_id: int = 0) -> Track | None:
    """Search JioSaavn and return the first playable result."""
    if not query or not query.strip():
        return None
    params = {
        "__call": "search.getResults",
        "_format": "json",
        "_marker": "0",
        "api_version": "4",
        "ctx": "web6dot0",
        "q": query.strip(),
        "p": "0",
        "n": "5",
    }
    timeout = aiohttp.ClientTimeout(total=15)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(API_URL, params=params, headers={"User-Agent": "Mozilla/5.0"}) as response:
                if response.status != 200:
                    return None
                data = await response.json(content_type=None)
        for item in data.get("results") or []:
            track = _result_track(item, message_id, query)
            if track:
                return track
    except Exception as exc:
        logger.info("JioSaavn search failed for %r: %s", query, exc)
    return None


async def search_many(query: str, limit: int = 20) -> list[Track]:
    """Return several playable JioSaavn results for autoplay fallback."""
    if not query or not query.strip():
        return []
    params = {
        "__call": "search.getResults",
        "_format": "json",
        "_marker": "0",
        "api_version": "4",
        "ctx": "web6dot0",
        "q": query.strip(),
        "p": "0",
        "n": min(max(limit, 1), 20),
    }
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(API_URL, params=params, headers={"User-Agent": "Mozilla/5.0"}) as response:
                if response.status != 200:
                    return []
                data = await response.json(content_type=None)
        return [
            track
            for item in (data.get("results") or [])[:limit]
            if (track := _result_track(item, 0, query)) is not None
        ]
    except Exception as exc:
        logger.info("JioSaavn multi-search failed for %r: %s", query, exc)
        return []


async def playlist(url: str, user: str, limit: int = 30, offset: int = 0) -> list[Track]:
    """Fetch an ordered JioSaavn playlist and convert every song to a Track."""
    if not is_playlist(url):
        return []
    token = _playlist_token(url)
    if not token:
        return []

    params = {
        "token": token,
        "type": "album" if "/album/" in urlparse(url).path.lower() else "playlist",
        "n": min(max(limit, 1), 100),
        # JioSaavn's webapi uses one-based pages and returns playlist entries
        # under ``list`` (the legacy endpoint uses ``songs``).
        "p": max(offset // max(limit, 1), 0) + 1,
    }
    timeout = aiohttp.ClientTimeout(total=20)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            data = None
            for call in ("webapi.get", "playlist.getDetails"):
                request_params = dict(params)
                if call == "playlist.getDetails":
                    request_params = {
                        "listid": token,
                        "n": params["n"],
                        "p": params["p"],
                    }
                async with session.get(
                    API_URL,
                    params={
                        "__call": call,
                        "_format": "json",
                        "_marker": "0",
                        "api_version": "4",
                        "ctx": "web6dot0",
                        **request_params,
                    },
                    headers={"User-Agent": "Mozilla/5.0"},
                ) as response:
                    if response.status == 200:
                        candidate = await response.json(content_type=None)
                        if candidate and (candidate.get("songs") or candidate.get("list")):
                            data = candidate
                            break
        songs = (data or {}).get("songs") or (data or {}).get("list") or []
        name = (data or {}).get("title") or (data or {}).get("name") or "JioSaavn Playlist"
        collection_type = "album" if "/album/" in urlparse(url).path.lower() else "playlist"
        tracks: list[Track] = []
        for index, item in enumerate(songs[:limit], start=offset + 1):
            track = _result_track(item, 0, "JioSaavn playlist")
            if not track:
                continue
            track.user = user
            track.playlist_name = name
            track.playlist_url = url
            track.playlist_type = collection_type
            track.playlist_index = index
            track.source = "jiosaavn"
            tracks.append(track)
        return tracks
    except Exception as exc:
        logger.info("JioSaavn playlist failed for %r: %s", url, exc)
        return []


async def resolve(query: str, message_id: int = 0) -> Track | None:
    """Alias kept explicit at call sites to make source preference readable."""
    return await search(query, message_id)
