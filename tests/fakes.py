"""Fake Telethon messages exposing only the attributes badr_sync reads."""
from datetime import datetime, timezone
from types import SimpleNamespace

from telethon.tl import types as T

_ENT = {"hashtag": T.MessageEntityHashtag, "bold": T.MessageEntityBold, "url": T.MessageEntityUrl}


def fake(id, text="", grouped_id=None, photo=False, voice=False, video=False, video_note=False,
         sticker=False, poll=False, service=False, mime=None, size=None, duration=None,
         file_name=None, title=None, performer=None, w=None, h=None, entities=(), reply_to=None,
         date=None, edit_date=None):
    has_doc = bool(mime or voice or video or video_note or sticker)
    if voice and not mime:
        mime = "audio/ogg"
    if (video or video_note) and not mime:
        mime = "video/mp4"
    if photo and not mime:
        mime = "image/jpeg"
    file = None
    if photo or has_doc:
        file = SimpleNamespace(mime_type=mime, size=size or 1000, duration=duration, name=file_name,
                               title=title, performer=performer, width=w, height=h)
    ents = [_ENT[k](offset=o, length=l) for k, o, l in entities] or None
    return SimpleNamespace(
        id=id, message=text, grouped_id=grouped_id,
        photo=object() if photo else None, document=object() if has_doc else None,
        voice=object() if voice else None, video=object() if video else None,
        video_note=object() if video_note else None, sticker=object() if sticker else None,
        poll=object() if poll else None, action=object() if service else None,
        file=file, entities=ents,
        reply_to=SimpleNamespace(reply_to_msg_id=reply_to) if reply_to else None,
        date=date or datetime(2026, 1, 1, tzinfo=timezone.utc), edit_date=edit_date,
    )
