"""Sync run: Telegram -> R2 + state -> catalog. Resumable, gentle, budgeted."""
from __future__ import annotations

import json
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import telegram as tg
from .catalog import build_catalog, write_catalog
from .convert import convert, media_of
from . import notify
from .models import Media, Post
from .state import State

RECHECK_EVERY = timedelta(hours=6)
RECHECK_WINDOW = timedelta(days=30)
SAVE_EVERY_POSTS = 20
SAVE_EVERY_SECONDS = 30
# Owner's decision (2026-12-17): the app notifies only for live lessons, not new content.
# The new-content code is kept so it can be switched back on.
NEW_CONTENT_PUSH = False


@dataclass
class SyncResult:
    new: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    complete: bool = True  # False when stopped by budget
    notified: bool = False


def _parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


async def _fill_media(client, store, post: Post, group: list, tmp: Path, reuse: Post | None) -> None:
    msgs = [m for m in group if media_of(m)]
    for i, (media, msg) in enumerate(zip(post.media, msgs)):
        old = reuse.media[i] if reuse and i < len(reuse.media) else None
        if old and old.url and (old.kind, old.size, old.name) == (media.kind, media.size, media.name):
            media.url, media.thumb, media.sha256 = old.url, old.thumb, old.sha256
            continue
        path = await tg.download(client, msg, tmp)
        try:
            stored = store.put_file(path, media.mime)
        finally:
            path.unlink(missing_ok=True)
        media.url, media.sha256 = stored.url, stored.sha256
        if media.kind == "video":
            th = await tg.download_thumb(client, msg, tmp)
            if th:
                try:
                    media.thumb = store.put_file(th, "image/jpeg").url
                finally:
                    th.unlink(missing_ok=True)


def _units(msgs_iter_list: list) -> list[list]:
    units: list[list] = []
    for m in msgs_iter_list:
        if m.grouped_id and units and units[-1][-1].grouped_id == m.grouped_id:
            units[-1].append(m)
        else:
            units.append([m])
    return units


async def _channel_info(client, store, ch, state: State, key: str, tmp: Path) -> None:
    info = await tg.channel_info(client, ch, tmp)
    photo_url = state.channels.get(key, {}).get("photo")
    if info["photo"]:
        p = Path(info["photo"])
        try:
            photo_url = store.put_file(p, "image/jpeg").url
        finally:
            p.unlink(missing_ok=True)
    state.channels[key] = {"title": info["title"], "about": info["about"], "photo": photo_url}


async def sync(client, store, state_dir: Path, out_dir: Path, cfg: dict, rules: dict, now: str,
               budget_s: float, recheck: bool, full: bool = False) -> SyncResult:
    # `full` marks an archive-copy run; only the notification layer cares about it.
    if cfg.get("paused"):
        print("⏸ النسخ موقوف مؤقتاً (paused في config/channels.json)")
        return SyncResult()
    t0 = time.monotonic()
    state_dir, out_dir = Path(state_dir), Path(out_dir)
    state = State.load(state_dir)
    was_caught_up = state.caught_up
    res = SyncResult()
    try:
        channels = await tg.resolve_channels(client, cfg)
    except Exception as e:  # login/permission/missing channel
        print(f"✗ تعذّر قراءة القنوات: {e}")
        raise SystemExit(2)
    if not channels:
        print("✗ لا قنوات")
        raise SystemExit(2)

    now_dt = _parse(now)
    due = recheck or state.last_recheck is None or now_dt - _parse(state.last_recheck) >= RECHECK_EVERY
    en = {c["username"]: c.get("title_en") for c in cfg.get("channels", []) if c.get("username")}
    en.update(cfg.get("titles_en", {}))
    stop = False
    dirty = 0
    last_save = time.monotonic()

    def checkpoint(force=False):
        nonlocal dirty, last_save
        if force or dirty >= SAVE_EVERY_POSTS or time.monotonic() - last_save >= SAVE_EVERY_SECONDS:
            state.save(state_dir)
            dirty, last_save = 0, time.monotonic()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for ch in channels:
            if stop:
                break
            key = tg.channel_key(ch)
            if key not in state.channels or due:
                await _channel_info(client, store, ch, state, key, tmp)
            if key not in state.last_id:
                # First sight of a channel: start at its configured post, else (default_start "now") at
                # its newest message so nothing old is copied; "all" copies the whole history.
                start = cfg.get("start", {}).get(key)
                if start:
                    state.floor[key] = int(start)
                elif cfg.get("default_start", "all") == "now":
                    state.floor[key] = await tg.latest_id(client, ch) + 1
                state.last_id[key] = max(state.floor.get(key, 1) - 1, 0)
            # Start point moved earlier after the first copy: fetch only the posts below the old floor.
            # They are old, so they go in silently (never counted as new, never notified).
            start = cfg.get("start", {}).get(key)
            if start and key in state.floor and int(start) < state.floor[key]:
                old_floor = state.floor[key]
                back = []
                async for m in tg.iter_after(client, ch, int(start) - 1):
                    if m.id >= old_floor:
                        break
                    back.append(m)
                ok = True
                for group in _units(back):
                    for post in convert(group, key)[:1]:
                        try:
                            await _fill_media(client, store, post, group, tmp, None)
                        except Exception as e:
                            print(f"✗ {post.id}: {e}")
                            res.failed.append(post.id)
                            ok = False
                            break
                        state.posts[post.id] = post.to_state()
                        dirty += 1
                    if not ok:
                        break
                if ok:
                    state.floor[key] = int(start)
                    print(f"↩ {key}: أُضيف {len(back)} منشوراً أقدم من {start}")
                checkpoint()

            # Pinned messages, refreshed every run. A pin older than the copied range is copied on its own
            # so the pinned bar can open it, just like in Telegram.
            pins = await tg.pinned_ids(client, ch)
            state.channels.setdefault(key, {})["pins"] = pins
            have = {i for d in state.posts.values() if d["channel"] == key for i in d["msg_ids"]}
            old_pins = [i for i in pins if i not in have and i < state.floor.get(key, 0)]
            if old_pins:
                found = [m for m in await client.get_messages(ch, ids=old_pins) if m is not None]
                for group in _units(sorted(found, key=lambda m: m.id)):
                    for post in convert(group, key)[:1]:
                        try:
                            await _fill_media(client, store, post, group, tmp, None)
                        except Exception as e:
                            print(f"✗ {post.id}: {e}")
                            continue
                        state.posts[post.id] = post.to_state()
                        dirty += 1

            msgs = [m async for m in tg.iter_after(client, ch, state.last_id.get(key, 0))]
            failed_here = False
            for group in _units(msgs):
                posts = convert(group, key)
                top = max(m.id for m in group)
                if posts:
                    post = posts[0]
                    try:
                        await _fill_media(client, store, post, group, tmp, None)
                    except Exception as e:
                        print(f"✗ {post.id}: {e}")
                        res.failed.append(post.id)
                        failed_here = True
                        break
                    state.posts[post.id] = post.to_state()
                    res.new.append(post.id)
                state.last_id[key] = top
                dirty += 1
                checkpoint()
                if time.monotonic() - t0 > budget_s:
                    stop = True
                    res.complete = False
                    break
            if not failed_here and not stop and msgs:
                state.last_id[key] = max(state.last_id.get(key, 0), max(m.id for m in msgs))

            if due and not stop:
                await _recheck(client, store, ch, key, state, now_dt, tmp, res)
        if due and not stop:
            state.last_recheck = now
        if not stop and not res.failed:
            state.caught_up = True
        checkpoint(force=True)

    prev = None
    mp = out_dir / "catalog" / "manifest.json"
    if mp.exists():
        prev = json.loads(mp.read_text(encoding="utf-8"))
    ch_cfg = [{"id": tg.channel_key(c), "title": c.title, "title_en": en.get(c.username)} for c in channels]
    files = build_catalog(state, ch_cfg, set(rules.get("exclude", [])), now, prev)
    write_catalog(out_dir / "catalog", files)

    # Archive copy (--full, or any run before the archive was first caught up) never notifies;
    # otherwise one message for what was added and is visible.
    if NEW_CONTENT_PUSH and not full and was_caught_up and res.new:
        exclude = set(rules.get("exclude", []))
        visible = [Post.from_state(state.posts[i]) for i in res.new if i in state.posts]
        visible = [p for p in visible if p.id not in exclude and f"channel:{p.channel}" not in exclude]
        titles = {c["id"]: c["title"] for c in ch_cfg}
        res.notified = notify.send(notify.build_new_messages(visible, titles))
    return res


async def _recheck(client, store, ch, key: str, state: State, now_dt: datetime, tmp: Path, res: SyncResult) -> None:
    since = now_dt - RECHECK_WINDOW
    msgs = [m async for m in tg.iter_since(client, ch, since)]
    live: dict[str, tuple[Post, list]] = {}
    for g in _units(msgs):
        for p in convert(g, key)[:1]:
            live[p.id] = (p, g)
    window_iso = _iso(since)
    for pid, d in list(state.posts.items()):
        if d["channel"] == key and d["date"] >= window_iso and pid not in live:
            del state.posts[pid]
            res.removed.append(pid)
    for pid, (post, group) in live.items():
        old = state.posts.get(pid)
        if old is not None and old.get("edited") == post.edited:
            continue
        if old is None and post.msg_ids[0] > state.last_id.get(key, 0):
            continue  # not copied yet: the main pass owns it, in order
        if old is None and post.msg_ids[0] < state.floor.get(key, 0):
            continue  # before this channel's start point: never copied on purpose
        try:
            await _fill_media(client, store, post, group, tmp, Post.from_state(old) if old else None)
        except Exception as e:
            print(f"✗ {pid}: {e}")
            res.failed.append(pid)
            continue
        state.posts[pid] = post.to_state()
        res.updated.append(pid)
