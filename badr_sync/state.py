"""Persistent sync state: split into meta.json + posts/<channel>.json, saved atomically."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


def _write_atomic(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


@dataclass
class State:
    last_id: dict[str, int] = field(default_factory=dict)
    posts: dict[str, dict] = field(default_factory=dict)
    channels: dict[str, dict] = field(default_factory=dict)
    last_recheck: str | None = None
    floor: dict[str, int] = field(default_factory=dict)  # lowest msg id copied per channel
    caught_up: bool = False  # True once a run has copied every channel to the end

    @classmethod
    def empty(cls) -> "State":
        return cls()

    @classmethod
    def load(cls, d: Path) -> "State":
        d = Path(d)
        meta_p = d / "meta.json"
        if not meta_p.exists():
            return cls()
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        posts: dict[str, dict] = {}
        for f in sorted((d / "posts").glob("*.json")):
            for p in json.loads(f.read_text(encoding="utf-8")):
                posts[p["id"]] = p
        return cls(last_id=meta.get("last_id", {}), posts=posts, channels=meta.get("channels", {}),
                   last_recheck=meta.get("last_recheck"), caught_up=meta.get("caught_up", False),
                   floor=meta.get("floor", {}))

    def save(self, d: Path) -> None:
        d = Path(d)
        by_ch: dict[str, list[dict]] = {}
        for p in self.posts.values():
            by_ch.setdefault(p["channel"], []).append(p)
        for ch, items in by_ch.items():
            items.sort(key=lambda p: p["msg_ids"][0])
            _write_atomic(d / "posts" / f"{ch}.json", items)
        posts_dir = d / "posts"
        if posts_dir.exists():
            for f in posts_dir.glob("*.json"):
                if f.stem not in by_ch:
                    f.unlink()
        _write_atomic(d / "meta.json", {"last_id": self.last_id, "channels": self.channels,
                                         "last_recheck": self.last_recheck,
                                         "caught_up": self.caught_up, "floor": self.floor})
