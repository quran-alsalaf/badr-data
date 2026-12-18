"""Deterministic paged catalog builder."""
from __future__ import annotations

import json
from pathlib import Path

from .models import Post
from .state import State

PAGE = 200
LATEST = 30


def _preview(p: Post) -> str:
    if p.text.strip():
        return " ".join(p.text.split())[:120]
    if p.media:
        m = p.media[0]
        return m.title or m.name or m.kind
    return ""


def _excluded(p: Post, exclude: set[str]) -> bool:
    return p.id in exclude or f"channel:{p.channel}" in exclude


def build_catalog(state: State, channels_cfg: list[dict], exclude: set[str], now: str,
                  prev_manifest: dict | None) -> dict[str, object]:
    files: dict[str, object] = {}
    channels_out = []
    all_posts: list[Post] = []
    for cfg in channels_cfg:
        ch = cfg["id"]
        posts = [Post.from_state(d) for d in state.posts.values() if d["channel"] == ch]
        posts = [p for p in posts if not _excluded(p, exclude)]
        posts.sort(key=lambda p: (p.date, p.msg_ids[0]))
        all_posts.extend(posts)
        pages, hashes = [], []
        for k in range(0, (len(posts) + PAGE - 1) // PAGE):
            path = f"channels/{ch}/{k}.json"
            files[path] = [p.to_json() for p in posts[k * PAGE:(k + 1) * PAGE]]
            pages.append(path)
            # lets the app reuse a cached page only while its content is the same (edits, deletions, growth)
            hashes.append(_h(json.dumps(files[path], ensure_ascii=False, sort_keys=True)))
        info = state.channels.get(ch, {})
        last = None
        if posts:
            lp = posts[-1]
            last = {"id": lp.id, "date": lp.date, "preview": _preview(lp)}
        by_msg = {i: p.id for p in posts for i in p.msg_ids}
        pins = list(dict.fromkeys(by_msg[i] for i in info.get("pins", []) if i in by_msg))
        channels_out.append({"id": ch, "title": info.get("title") or cfg.get("title") or ch, "pins": pins,
                             "title_en": cfg.get("title_en"), "photo": info.get("photo"),
                             "about": info.get("about", ""), "count": len(posts), "last": last, "pages": pages,
                             "hashes": hashes})
    all_posts.sort(key=lambda p: (p.date, p.id), reverse=True)
    body = {"format": 1, "channels": channels_out, "latest": [p.id for p in all_posts[:LATEST]]}
    digest = json.dumps([body, files], ensure_ascii=False, sort_keys=True)
    prev_digest = (prev_manifest or {}).get("_digest")
    if prev_manifest and prev_digest == _h(digest):
        version, generated = prev_manifest["version"], prev_manifest["generated_at"]
    else:
        from datetime import datetime, timezone
        version = int(datetime.strptime(now, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
        generated = now
    files["manifest.json"] = {"format": 1, "version": version, "generated_at": generated,
                              "channels": channels_out, "latest": body["latest"], "_digest": _h(digest)}
    return files


def _h(s: str) -> str:
    import hashlib
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def write_catalog(out_dir: Path, files: dict[str, object]) -> None:
    out_dir = Path(out_dir)
    for rel, obj in files.items():
        p = out_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    keep = set(files)
    for p in (out_dir / "channels").glob("*/*.json") if (out_dir / "channels").exists() else []:
        if str(p.relative_to(out_dir)) not in keep:
            p.unlink()
