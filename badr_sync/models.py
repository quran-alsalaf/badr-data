"""Unified post/media models and Arabic search normalization."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

KINDS = {"image", "audio", "video", "document"}

_TASHKEEL = re.compile("[ً-ْٰـ]")
_ALEF = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي"})


def normalize_ar(s: str) -> str:
    s = _TASHKEEL.sub("", s).translate(_ALEF)
    return " ".join(s.split())


@dataclass
class Media:
    kind: str
    mime: str | None
    size: int | None
    duration: int | None = None
    w: int | None = None
    h: int | None = None
    name: str | None = None
    title: str | None = None
    performer: str | None = None
    url: str | None = None
    thumb: str | None = None
    sha256: str | None = None

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"unknown media kind: {self.kind}")

    def to_json(self) -> dict:
        d = asdict(self)
        d.pop("sha256")
        return d


@dataclass
class Post:
    id: str
    channel: str
    msg_ids: list[int]
    date: str
    edited: str | None
    text: str
    entities: list[dict] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    reply_to: int | None = None
    youtube: list[str] = field(default_factory=list)
    media: list[Media] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "id": self.id, "channel": self.channel, "date": self.date, "edited": self.edited,
            "text": self.text, "entities": self.entities, "tags": self.tags,
            "reply_to": self.reply_to, "youtube": self.youtube,
            "media": [m.to_json() for m in self.media],
        }

    def to_state(self) -> dict:
        return asdict(self)

    @classmethod
    def from_state(cls, d: dict) -> "Post":
        d = dict(d)
        d["media"] = [Media(**m) for m in d.get("media", [])]
        return cls(**d)
