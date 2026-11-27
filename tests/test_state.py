from badr_sync.state import State


def test_state_roundtrip_split_files(tmp_path):
    s = State.empty()
    s.last_id["c"] = 9
    s.posts["tg:c/9"] = {"id": "tg:c/9", "channel": "c", "msg_ids": [9]}
    s.save(tmp_path)
    assert (tmp_path / "posts" / "c.json").exists()
    assert State.load(tmp_path).posts["tg:c/9"]["id"] == "tg:c/9"
    assert State.load(tmp_path).last_id == {"c": 9}


def test_empty_dir_gives_empty_state(tmp_path):
    assert State.load(tmp_path / "none").posts == {}


def test_removed_channel_file_deleted(tmp_path):
    s = State.empty()
    s.posts["tg:c/1"] = {"id": "tg:c/1", "channel": "c", "msg_ids": [1]}
    s.save(tmp_path)
    s.posts.clear()
    s.save(tmp_path)
    assert not (tmp_path / "posts" / "c.json").exists()
