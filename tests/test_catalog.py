import json

from badr_sync.catalog import build_catalog, write_catalog
from badr_sync.models import Media, Post
from badr_sync.state import State

NOW = "2026-11-23T10:00:00Z"
CFG = [{"id": "c", "title_en": "C"}]
CFG_CD = [{"id": "c"}, {"id": "d"}]


def post(ch, i, media=None, date=None):
    return Post(id=f"tg:{ch}/{i}", channel=ch, msg_ids=[i], date=date or f"2026-01-01T00:{i // 60 % 60:02d}:{i % 60:02d}Z",
                edited=None, text=f"نص {i}", media=media or []).to_state()


def state_with(ch, n):
    s = State.empty()
    for i in range(1, n + 1):
        s.posts[f"tg:{ch}/{i}"] = post(ch, i)
    return s


def test_pages_of_200_oldest_first():
    files = build_catalog(state_with("c", 450), CFG, set(), NOW, None)
    assert [len(files[f"channels/c/{k}.json"]) for k in range(3)] == [200, 200, 50]
    assert files["channels/c/0.json"][0]["id"] == "tg:c/1"
    assert files["manifest.json"]["channels"][0]["pages"] == [f"channels/c/{k}.json" for k in range(3)]
    assert files["manifest.json"]["channels"][0]["count"] == 450


def test_page_hashes_change_only_with_page_content():
    st = state_with("c", 450)
    h1 = build_catalog(st, CFG, set(), NOW, None)["manifest.json"]["channels"][0]["hashes"]
    assert len(h1) == 3 and len(set(h1)) == 3
    st.posts["tg:c/5"]["text"] = "نص معدّل"  # edit an old post on page 0
    st.posts["tg:c/451"] = post("c", 451)  # and a new post on the last page
    h2 = build_catalog(st, CFG, set(), NOW, None)["manifest.json"]["channels"][0]["hashes"]
    assert (h2[0] != h1[0], h2[1] == h1[1], h2[2] != h1[2]) == (True, True, True)


def test_exclude_post_and_channel():
    st = state_with("c", 3)
    st.posts.update(state_with("d", 2).posts)
    files = build_catalog(st, CFG_CD, {"tg:c/2", "channel:d"}, NOW, None)
    blob = json.dumps(files, ensure_ascii=False)
    assert "tg:c/2" not in blob and "tg:d/" not in blob
    assert [c["count"] for c in files["manifest.json"]["channels"]] == [2, 0]


def test_same_file_two_channels_one_url():
    m = lambda: [Media("audio", "audio/mpeg", 5, url="https://m/f/ab/abc.mp3", sha256="abc")]
    st = State.empty()
    st.posts["tg:c/1"] = post("c", 1, m())
    st.posts["tg:d/1"] = post("d", 1, m())
    files = build_catalog(st, CFG_CD, set(), NOW, None)
    assert files["channels/c/0.json"][0]["media"][0]["url"] == files["channels/d/0.json"][0]["media"][0]["url"]
    assert "sha256" not in files["channels/c/0.json"][0]["media"][0]


def test_version_stable_when_unchanged_and_changes_otherwise():
    f1 = build_catalog(state_with("c", 3), CFG, set(), "2026-11-23T10:00:00Z", None)
    f2 = build_catalog(state_with("c", 3), CFG, set(), "2026-11-23T11:00:00Z", f1["manifest.json"])
    assert f2["manifest.json"]["version"] == f1["manifest.json"]["version"]
    f3 = build_catalog(state_with("c", 4), CFG, set(), "2026-11-23T12:00:00Z", f1["manifest.json"])
    assert f3["manifest.json"]["version"] > f1["manifest.json"]["version"]


def test_latest_preview_and_write_cleanup(tmp_path):
    files = build_catalog(state_with("c", 450), CFG, set(), NOW, None)
    assert len(files["manifest.json"]["latest"]) == 30
    assert files["manifest.json"]["channels"][0]["last"]["preview"].startswith("نص")
    write_catalog(tmp_path, files)
    small = build_catalog(state_with("c", 10), CFG, set(), NOW, None)
    write_catalog(tmp_path, small)
    assert not (tmp_path / "channels/c/2.json").exists() and (tmp_path / "manifest.json").exists()
