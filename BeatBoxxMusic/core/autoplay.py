"""Playlist-based autoplay support for BeatBoxxMusic."""

from BeatBoxxMusic import db, queue, spotify, yt
from BeatBoxxMusic.core import jiosaavn

AUTOPLAY_LIMIT = 20
JIOSAAVN_AUTOPLAY_FALLBACK = (
    "https://www.jiosaavn.com/featured/trending-today/I3kvhipIy73uCJW60TJk1Q__"
)


async def fill(chat_id: int, seed, user: str) -> int:
    """Queue up to 20 tracks from the current playlist in source order."""
    if not await db.get_autoplay(chat_id) or getattr(seed, "is_live", False):
        return 0
    # A background fill may already have queued upcoming autoplay tracks. Do
    # not duplicate that batch, but allow the final autoplay item to refill
    # from the same collection when it is the only item left.
    queued = queue.get_queue(chat_id)
    if any(getattr(item, "is_autoplay", False) for item in queued[1:]):
        return 0

    playlist_url = getattr(seed, "playlist_url", None)
    playlist_type = getattr(seed, "playlist_type", None)
    playlist_index = getattr(seed, "playlist_index", 0) or 0
    seed_id = getattr(seed, "id", "") or ""

    # If the requested stream came from a JioSaavn playlist, continue from the
    # exact playlist URL and offset. Do not replace an ordered playlist with a
    # title search or a trending fallback.
    if (
        getattr(seed, "source", "") == "jiosaavn"
        and playlist_url
        and playlist_type in {"playlist", "album"}
    ):
        tracks = await jiosaavn.playlist(
            playlist_url,
            user,
            AUTOPLAY_LIMIT + 1,
            offset=playlist_index,
        )
        source_url = playlist_url

    # A standalone JioSaavn result without an exact album/playlist collection
    # has no safe ordered continuation. Never search by title or use Trending:
    # that would silently inject an unrelated/random track.
    elif getattr(seed, "source", "") == "jiosaavn" or seed_id.startswith("saavn:"):
        return 0
    # If the requested stream came from Spotify, continue from that exact
    # collection and preserve its order. This is the primary autoplay source.
    elif playlist_url and playlist_type in {"playlist", "album", "artist"}:
        tracks = await spotify.playlist(
            AUTOPLAY_LIMIT,
            user,
            playlist_url,
            offset=playlist_index,
        )
        source_url = playlist_url
    else:
        if not (len(seed_id) == 11 and seed_id.isascii()):
            query = " ".join(
                filter(None, [getattr(seed, "title", ""), getattr(seed, "channel_name", "")])
            )
            resolved = await yt.search(query, 0, music=True) if query else None
            seed_id = getattr(resolved, "id", "") if resolved else ""

        if len(seed_id) != 11:
            return 0

        source_url = f"https://www.youtube.com/watch?v={seed_id}&list=RD{seed_id}"
        tracks = await yt.playlist(AUTOPLAY_LIMIT + 1, user, source_url)
        # YouTube can block RD/Mix tabs with HTTP 403. Fall back to the existing
        # search provider so autoplay does not leave the queue empty.
        if not tracks:
            query = " ".join(
                filter(None, [getattr(seed, "title", ""), getattr(seed, "channel_name", "")])
            )
            candidates = await yt.search_many(query, AUTOPLAY_LIMIT + 1) if query else []
            tracks = []
            for candidate in candidates:
                link = candidate.get("link") or candidate.get("url") or candidate.get("id")
                if not link:
                    continue
                resolved = await yt.search(link, 0, music=True)
                if resolved:
                    tracks.append(resolved)
                if len(tracks) >= AUTOPLAY_LIMIT + 1:
                    break
    added = 0
    seen = {getattr(item, "id", None) for item in queue.get_queue(chat_id)}

    for track in tracks:
        if added >= AUTOPLAY_LIMIT:
            break
        if not getattr(track, "id", None) or track.id in seen or track.id == seed_id:
            continue
        track.user = user
        # JioSaavn results already contain a direct stream URL. YouTube and
        # Spotify results are resolved later by the normal downloader.
        if getattr(track, "source", "") != "jiosaavn":
            track.file_path = None
        track.playlist_name = "Autoplay"
        track.playlist_url = source_url
        track.playlist_type = "playlist"
        track.playlist_index = playlist_index + added + 1
        track.is_autoplay = True
        track.autoplay_index = playlist_index + added + 1
        track.autoplay_limit = AUTOPLAY_LIMIT
        queue.add(chat_id, track)
        seen.add(track.id)
        added += 1

    return added


async def start(chat_id: int, seed, user: str) -> None:
    """Best-effort background fill so starting the requested track stays fast."""
    try:
        added = await fill(chat_id, seed, user)
        if added:
            from BeatBoxxMusic import logger
            logger.info("🔁 Autoplay queued %s playlist tracks for %s", added, chat_id)
    except Exception:
        from BeatBoxxMusic import logger
        logger.exception("Autoplay playlist fill failed for %s", chat_id)
