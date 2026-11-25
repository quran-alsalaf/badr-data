import json
from types import SimpleNamespace

from telethon.tl.types import Channel

from badr_sync.survey import run_survey
from tests.fakes import fake


def _chan(id, username, title):
    return Channel(id=id, title=title, photo=None, date=None, broadcast=True, username=username, access_hash=1)


class Client:
    def __init__(self):
        self.msgs = {1: [fake(id=1, text="درس"), fake(id=2, mime="audio/mpeg", size=5_000_000),
                         fake(id=3, grouped_id=9, photo=True, text="ألبوم"), fake(id=4, grouped_id=9, photo=True)],
                     2: [fake(id=1, service=True), fake(id=2, mime="application/pdf", size=2_000_000)]}

    async def __call__(self, req):
        return SimpleNamespace(chats=[_chan(1, "a_ch", "قناة أ"), _chan(2, None, "قناة ب")])

    async def iter_messages(self, entity, reverse=False, min_id=0, **kw):
        for m in self.msgs[entity.id]:
            yield m


async def test_run_survey_from_folder(tmp_path, capsys):
    res = await run_survey(Client(), {"folder": "x", "channels": []}, tmp_path / "s.json")
    assert [c["key"] for c in res["channels"]] == ["a_ch", "c2"]
    assert res["summary"]["a_ch"]["text"]["count"] == 1 and res["summary"]["a_ch"]["image"]["count"] == 2
    assert res["summary"]["c2"] == {"document": {"count": 1, "bytes": 2_000_000}}
    assert json.loads((tmp_path / "s.json").read_text())["total_bytes"] == res["total_bytes"]
    assert "التكلفة الشهرية" in capsys.readouterr().out
