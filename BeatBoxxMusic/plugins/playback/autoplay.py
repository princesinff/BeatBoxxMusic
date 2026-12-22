# ============================================================================
# autoplay.py - Playlist-based Autoplay Controls
# ============================================================================

from pyrogram import filters, types

from BeatBoxxMusic import app, db, lang, queue
from BeatBoxxMusic.core import autoplay as autoplay_engine
from BeatBoxxMusic.helpers import can_manage_vc


@app.on_message(filters.command(["autoplay", "autplay"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def autoplay_command(_, m: types.Message) -> None:
    try:
        await m.delete()
    except Exception:
        pass

    current = await db.get_autoplay(m.chat.id)
    if len(m.command) < 2:
        return await m.reply_text(
            m.lang["autoplay_status"].format("ᴏɴ" if current else "ᴏꜰꜰ")
        )

    option = m.command[1].lower()
    if option in {"on", "enable", "1", "yes"}:
        await db.set_autoplay(m.chat.id, True)
        current_media = queue.get_current(m.chat.id)
        if current_media:
            import asyncio
            asyncio.create_task(
                autoplay_engine.start(
                    m.chat.id,
                    current_media,
                    getattr(current_media, "user", m.from_user.mention),
                )
            )
        text = m.lang["autoplay_on"]
    elif option in {"off", "disable", "0", "no"}:
        await db.set_autoplay(m.chat.id, False)
        text = m.lang["autoplay_off"]
    else:
        text = m.lang["autoplay_usage"]

    await m.reply_text(text)
