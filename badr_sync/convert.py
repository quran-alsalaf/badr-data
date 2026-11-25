"""Telethon message(s) -> unified Post."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from .models import Media, Post

MAX_BYTES = 2 * 1024**3

_ENTITY_NAMES = {
    "MessageEntityBold": "bold", "MessageEntityItalic": "italic", "MessageEntityUnderline": "underline",
    "MessageEntityStrike": "strike", "MessageEntityCode": "code", "MessageEntityPre": "pre",
    "MessageEntityUrl": "url", "MessageEntityTextUrl": "text_link", "MessageEntityMention": "mention",
    "MessageEntityHashtag": "hashtag", "MessageEntityBlockquote": "quote", "MessageEntitySpoiler": "spoiler",
}
_YT = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^\s]*&)?v=|live/|shorts/|embed/))([A-Za-z0-9_-]{11})")


def _iso(d: datetime | None) -> str | None:
    if d is None:
        return None
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _utf16_slice(s: str, o: int, l: int) -> str:
    b = s.encode("utf-16-le")
    return b[o * 2:(o + l) * 2].decode("utf-16-le", errors="ignore")


def media_of(msg) -> Media | None:
    if msg.sticker or msg.poll:
        return None
    f = msg.file
    if f is None or not (msg.photo or msg.document):
        return None
    size = f.size
    if size is not None and size > MAX_BYTES:
        return None
    mime = f.mime_type or ""
    if msg.photo:
        kind = "image"
    elif msg.voice or mime.startswith("audio/"):
        kind = "audio"
    elif msg.video or msg.video_note or mime.startswith("video/"):
        kind = "video"
    else:
        kind = "document"
    dur = getattr(f, "duration", None)
    return Media(kind=kind, mime=mime or None, size=size,
                 duration=int(dur) if dur is not None else None,
                 w=getattr(f, "width", None), h=getattr(f, "height", None),
                 name=getattr(f, "name", None), title=getattr(f, "title", None),
                 performer=getattr(f, "performer", None))


def entities_of(msg) -> list[dict]:
    out = []
    for e in msg.entities or []:
        t = _ENTITY_NAMES.get(type(e).__name__)
        if not t:
            continue
        d = {"t": t, "o": e.offset, "l": e.length}
        if t == "text_link":
            d["url"] = e.url
        out.append(d)
    return out


def _youtube_ids(text: str, entities: list[dict]) -> list[str]:
    hay = text + " " + " ".join(e.get("url", "") for e in entities)
    seen: list[str] = []
    for m in _YT.finditer(hay):
        if m.group(1) not in seen:
            seen.append(m.group(1))
    return seen


def _build(group: list, channel: str) -> Post | None:
    text_msg = next((m for m in group if (m.message or "").strip()), None)
    media = [x for x in (media_of(m) for m in group) if x]
    text = text_msg.message if text_msg else ""
    if not media and not text.strip():
        return None
    ents = entities_of(text_msg) if text_msg else []
    tags = [_utf16_slice(text, e["o"], e["l"]).lstrip("#") for e in ents if e["t"] == "hashtag"]
    first = group[0]
    edits = [m.edit_date for m in group if m.edit_date]
    reply = first.reply_to.reply_to_msg_id if first.reply_to else None
    return Post(id=f"tg:{channel}/{first.id}", channel=channel, msg_ids=[m.id for m in group],
                date=_iso(first.date), edited=_iso(max(edits)) if edits else None, text=text,
                entities=ents, tags=tags, reply_to=reply, youtube=_youtube_ids(text, ents), media=media)


def convert(msgs: list, channel: str) -> list[Post]:
    groups: list[list] = []
    by_gid: dict[int, list] = {}
    for m in sorted(msgs, key=lambda m: m.id):
        if m.action is not None or m.poll or m.sticker:
            continue
        if m.grouped_id:
            if m.grouped_id not in by_gid:
                by_gid[m.grouped_id] = []
                groups.append(by_gid[m.grouped_id])
            by_gid[m.grouped_id].append(m)
        else:
            groups.append([m])
    return [p for p in (_build(g, channel) for g in groups) if p]
