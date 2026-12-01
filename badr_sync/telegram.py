"""Telegram access: login, folder resolution, gentle reading, downloads."""
from __future__ import annotations

import asyncio
import getpass
import os
from datetime import datetime
from pathlib import Path
from typing import AsyncIterator

from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.sessions import StringSession
from telethon.tl.functions.channels import GetFullChannelRequest
from telethon.tl.functions.chatlists import CheckChatlistInviteRequest
from telethon.tl.types import Channel, InputMessagesFilterPinned


def _ask(env: str, prompt: str, secret: bool = False) -> str:
    v = os.environ.get(env)
    if v:
        return v
    return (getpass.getpass if secret else input)(prompt).strip()


def client_from_env(interactive: bool = False) -> TelegramClient:
    """Builds a client from TG_API_ID / TG_API_HASH / TG_SESSION.

    With interactive=True, missing values are asked for in the terminal and the
    session lives only in memory (nothing is written to disk).
    """
    if interactive:
        api_id = _ask("TG_API_ID", "api_id: ")
        api_hash = _ask("TG_API_HASH", "api_hash: ", secret=True)
    else:
        api_id, api_hash = os.environ["TG_API_ID"], os.environ["TG_API_HASH"]
    session = StringSession(os.environ.get("TG_SESSION", "").strip())
    client = TelegramClient(session, int(api_id), api_hash, flood_sleep_threshold=0)
    return client


def channel_key(ch: Channel) -> str:
    return ch.username or f"c{ch.id}"


async def channels_from_folder(client, slug: str) -> list[Channel]:
    """Broadcast channels contained in a t.me/addlist/<slug> folder link."""
    res = await client(CheckChatlistInviteRequest(slug=slug))
    return [c for c in res.chats if isinstance(c, Channel) and c.broadcast]


async def resolve_channels(client, cfg: dict) -> list[Channel]:
    out: dict[int, Channel] = {}
    if cfg.get("folder"):
        for c in await channels_from_folder(client, cfg["folder"]):
            out[c.id] = c
    for item in cfg.get("channels", []):
        c = await client.get_entity(item["username"])
        out[c.id] = c
    return list(out.values())


async def iter_after(client, entity, after_id: int) -> AsyncIterator:
    """All messages with id > after_id, oldest first, sleeping through FloodWait."""
    last = after_id
    while True:
        try:
            async for m in client.iter_messages(entity, reverse=True, min_id=last):
                last = m.id
                yield m
            return
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds * 1.1)


async def latest_id(client, entity) -> int:
    """Id of the channel's newest message (0 if empty)."""
    async for m in client.iter_messages(entity, limit=1):
        return m.id
    return 0


async def iter_since(client, entity, since: datetime) -> AsyncIterator:
    """Messages dated on/after `since`, oldest first (used to re-check edits/deletions)."""
    while True:
        try:
            async for m in client.iter_messages(entity, reverse=True, offset_date=since):
                yield m
            return
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds * 1.1)


async def channel_info(client, entity, dest_dir: Path | None = None) -> dict:
    full = await client(GetFullChannelRequest(entity))
    photo = None
    if dest_dir is not None and entity.photo:
        photo = await client.download_profile_photo(entity, file=str(dest_dir / f"{channel_key(entity)}.jpg"))
    return {"title": entity.title, "about": full.full_chat.about or "", "photo": photo}


async def download(client, msg, dest_dir: Path) -> Path:
    while True:
        try:
            return Path(await client.download_media(msg, file=str(dest_dir)))
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds * 1.1)


async def download_thumb(client, msg, dest_dir: Path) -> Path | None:
    if not (msg.video or msg.video_note):
        return None
    p = await client.download_media(msg, file=str(dest_dir / f"thumb_{msg.id}.jpg"), thumb=-1)
    return Path(p) if p else None


async def pinned_ids(client, entity, limit: int = 20) -> list[int]:
    """Ids of the channel's pinned messages, newest first (the order Telegram's pinned bar cycles in)."""
    return [m.id async for m in client.iter_messages(entity, filter=InputMessagesFilterPinned(), limit=limit)]
