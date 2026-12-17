import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from telethon.tl.types import Channel

from badr_sync.run import sync
from badr_sync.state import State
from badr_sync.storage import LocalStore
from tests.fakes import fake

NOW = "2026-01-10T12:00:00Z"
D = lambda day: datetime(2026, 1, day, tzinfo=timezone.utc)


class FakeClient:
    def __init__(self):
        self.msgs = {"c": [fake(id=1, text="مرحبا", date=D(1)),
                           fake(id=2, mime="audio/mpeg", file_name="a.mp3", date=D(2)),
                           fake(id=3, mime="audio/mpeg", file_name="b.mp3", date=D(3)),
                           fake(id=4, text="نص", date=D(4)),
                           fake(id=5, mime="audio/mpeg", file_name="a2.mp3", date=D(5))]}
        self.content = {2: b"AAA", 3: b"BBB", 5: b"AAA"}  # msg 5 duplicates msg 2
        self.fail = {}
        self.missing = set()
        self.pinned = set()

    async def __call__(self, req):
        return SimpleNamespace(full_chat=SimpleNamespace(about="وصف"))

    async def get_entity(self, username):
        if username in self.missing:
            raise ValueError("no such channel")
        return Channel(id=7, title="قناة", photo=None, date=None, broadcast=True, username=username, access_hash=1)

    async def iter_messages(self, entity, reverse=False, min_id=0, offset_date=None, limit=None, **kw):
        ms = list(self.msgs[entity.username])
        if kw.get("filter") is not None:  # pinned filter: newest first
            ms = [m for m in ms if m.id in self.pinned]
            reverse = False
        n = 0
        for m in (ms if reverse else ms[::-1]):
            if m.id > min_id and (offset_date is None or m.date >= offset_date):
                if limit is not None and n >= limit:
                    return
                n += 1
                yield m

    async def get_messages(self, entity, ids=None):
        by = {m.id: m for m in self.msgs[entity.username]}
        return [by.get(i) for i in ids]

    async def download_media(self, msg, file, thumb=None):
        if self.fail.get(msg.id, 0) > 0:
            self.fail[msg.id] -= 1
            raise RuntimeError("download failed")
        from pathlib import Path
        p = Path(file) / f"m{msg.id}.mp3"
        p.write_bytes(self.content.get(msg.id, b"x"))
        return str(p)

    async def download_profile_photo(self, entity, file=None):
        return None


CFG = {"channels": [{"username": "c", "title_en": "Chan"}]}


def run(tmp_path, client, store, **kw):
    args = dict(cfg=CFG, rules={"exclude": []}, now=NOW, budget_s=999, recheck=False)
    args.update(kw)
    return sync(client, store, tmp_path / "state", tmp_path / "public", **args)


def posts(tmp_path):
    return State.load(tmp_path / "state").posts


async def test_resume_without_reupload(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    r1 = await run(tmp_path, client, store, budget_s=0.0)
    assert not r1.complete and 0 < len(r1.new) < 5
    r2 = await run(tmp_path, client, store)
    assert len(r1.new) + len(r2.new) == 5
    assert store.put_count == 2  # AAA (twice in channel) + BBB
    m = json.loads((tmp_path / "public/catalog/manifest.json").read_text())
    assert m["channels"][0]["count"] == 5 and m["channels"][0]["title_en"] == "Chan"


async def test_failed_media_retried_next_run(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    client.fail[3] = 1
    r1 = await run(tmp_path, client, store)
    assert r1.failed == ["tg:c/3"] and "tg:c/3" not in posts(tmp_path) and "tg:c/5" not in posts(tmp_path)
    r2 = await run(tmp_path, client, store)
    assert "tg:c/3" in r2.new and "tg:c/5" in r2.new and not r2.failed


async def test_recheck_removes_deleted_and_updates_edited(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    await run(tmp_path, client, store)
    client.msgs["c"] = [m for m in client.msgs["c"] if m.id != 2]
    client.msgs["c"][-2] = fake(id=4, text="نص معدل", date=D(4), edit_date=D(8))
    r = await run(tmp_path, client, store, recheck=True)
    assert r.removed == ["tg:c/2"] and "tg:c/4" in r.updated
    assert posts(tmp_path)["tg:c/4"]["text"] == "نص معدل" and "tg:c/2" not in posts(tmp_path)


async def test_old_posts_outside_window_not_removed(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    client.msgs["c"][0] = fake(id=1, text="قديم", date=datetime(2025, 6, 1, tzinfo=timezone.utc))
    await run(tmp_path, client, store)
    client.msgs["c"] = client.msgs["c"][1:]
    r = await run(tmp_path, client, store, recheck=True)
    assert r.removed == [] and "tg:c/1" in posts(tmp_path)


async def test_bad_channel_aborts_without_catalog(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    client.missing.add("ghost")
    with pytest.raises(SystemExit) as e:
        await run(tmp_path, client, store, cfg={"channels": [{"username": "ghost"}]})
    assert e.value.code == 2 and not (tmp_path / "public/catalog/manifest.json").exists()


async def test_album_kept_whole(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    client.msgs["c"] = [fake(id=10, grouped_id=1, photo=True, text="ألبوم", date=D(1)),
                        fake(id=11, grouped_id=1, photo=True, date=D(1)),
                        fake(id=12, grouped_id=1, photo=True, date=D(1))]
    await run(tmp_path, client, store, budget_s=0.0)
    p = posts(tmp_path)["tg:c/10"]
    assert len(p["media"]) == 3 and all(m["url"] for m in p["media"])


async def test_new_content_push_off_by_default(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr("badr_sync.notify.send", lambda msgs, sa_json=None: sent.append(msgs) or True)
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    await run(tmp_path, client, store, full=True)
    client.msgs["c"].append(fake(id=6, text="درس جديد", date=D(9)))
    r = await run(tmp_path, client, store)
    assert r.new == ["tg:c/6"] and sent == []


async def test_notifies_new_but_not_full_archive(tmp_path, monkeypatch):
    monkeypatch.setattr("badr_sync.run.NEW_CONTENT_PUSH", True)
    sent = []
    monkeypatch.setattr("badr_sync.notify.send", lambda msgs, sa_json=None: sent.append(msgs) or True)
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    await run(tmp_path, client, store, full=True)
    assert sent == []
    client.msgs["c"].append(fake(id=6, text="درس جديد", date=D(9)))
    r = await run(tmp_path, client, store)
    assert r.new == ["tg:c/6"] and sent[0][0]["body"] == "درس جديد" and sent[0][0]["data"]["id"] == "tg:c/6"
    sent.clear()
    await run(tmp_path, client, store)
    assert sent == []


async def test_no_notify_until_archive_caught_up(tmp_path, monkeypatch):
    # Scheduled (non-full) runs that copy the archive in slices must not notify for old posts.
    monkeypatch.setattr("badr_sync.run.NEW_CONTENT_PUSH", True)
    sent = []
    monkeypatch.setattr("badr_sync.notify.send", lambda msgs, sa_json=None: sent.append(msgs) or True)
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    await run(tmp_path, client, store, budget_s=-1)  # out of time after the first post
    assert sent == [] and not State.load(tmp_path / "state").caught_up
    await run(tmp_path, client, store)  # finishes the archive
    assert sent == [] and State.load(tmp_path / "state").caught_up
    client.msgs["c"].append(fake(id=6, text="درس جديد", date=D(9)))
    await run(tmp_path, client, store)
    assert len(sent) == 1


async def test_default_start_now_copies_only_new_posts(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    cfg = {**CFG, "default_start": "now"}
    r = await run(tmp_path, client, store, cfg=cfg, recheck=True)
    assert r.new == [] and posts(tmp_path) == {}
    client.msgs["c"].append(fake(id=6, text="درس جديد", date=D(9)))
    r = await run(tmp_path, client, store, cfg=cfg, recheck=True)
    assert r.new == ["tg:c/6"] and list(posts(tmp_path)) == ["tg:c/6"]


async def test_start_post_copies_from_there_and_recheck_keeps_older_out(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    cfg = {**CFG, "default_start": "now", "start": {"c": 3}}
    await run(tmp_path, client, store, cfg=cfg)
    await run(tmp_path, client, store, cfg=cfg, recheck=True)
    assert sorted(posts(tmp_path)) == ["tg:c/3", "tg:c/4", "tg:c/5"]


async def test_paused_does_nothing(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    r = await run(tmp_path, client, store, cfg={**CFG, "paused": True})
    assert r.new == [] and not (tmp_path / "state").exists() and not (tmp_path / "public").exists()


async def test_moving_start_earlier_backfills_without_notifying(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr("badr_sync.notify.send", lambda m: sent.append(m) or True)
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    await run(tmp_path, client, store, cfg={**CFG, "default_start": "now", "start": {"c": 4}})
    await run(tmp_path, client, store, cfg={**CFG, "default_start": "now", "start": {"c": 4}})  # now caught up
    r = await run(tmp_path, client, store, cfg={**CFG, "default_start": "now", "start": {"c": 2}})
    assert sorted(posts(tmp_path)) == ["tg:c/2", "tg:c/3", "tg:c/4", "tg:c/5"]
    assert r.new == [] and sent == []
    r = await run(tmp_path, client, store, cfg={**CFG, "default_start": "now", "start": {"c": 2}}, recheck=True)
    assert sorted(posts(tmp_path)) == ["tg:c/2", "tg:c/3", "tg:c/4", "tg:c/5"]


async def test_pinned_messages_listed_and_old_pins_copied(tmp_path):
    client, store = FakeClient(), LocalStore(tmp_path / "r2", "https://m")
    client.pinned = {1, 4}
    await run(tmp_path, client, store, cfg={**CFG, "default_start": "now", "start": {"c": 4}})
    m = json.loads((tmp_path / "public" / "catalog" / "manifest.json").read_text(encoding="utf-8"))
    assert m["channels"][0]["pins"] == ["tg:c/4", "tg:c/1"]
    assert "tg:c/1" in posts(tmp_path) and "tg:c/2" not in posts(tmp_path)
    client.pinned = {4}
    await run(tmp_path, client, store, cfg={**CFG, "default_start": "now", "start": {"c": 4}})
    m = json.loads((tmp_path / "public" / "catalog" / "manifest.json").read_text(encoding="utf-8"))
    assert m["channels"][0]["pins"] == ["tg:c/4"]
