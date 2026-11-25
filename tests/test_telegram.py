from types import SimpleNamespace

from telethon.errors import FloodWaitError

from badr_sync import telegram
from badr_sync.telegram import iter_after


class FakeClient:
    def __init__(self, messages, flood_after, flood_seconds):
        self.messages, self.flood_after, self.flood_seconds = list(messages), flood_after, flood_seconds
        self.flooded = False

    async def iter_messages(self, entity, reverse=False, min_id=0, **kw):
        assert reverse
        n = 0
        for i in self.messages:
            if i <= min_id:
                continue
            if not self.flooded and n == self.flood_after:
                self.flooded = True
                raise FloodWaitError(request=None, capture=self.flood_seconds)
            n += 1
            yield SimpleNamespace(id=i)


async def test_floodwait_resumes(monkeypatch):
    client = FakeClient(messages=range(1, 6), flood_after=2, flood_seconds=3)
    slept = []

    async def fake_sleep(s):
        slept.append(s)

    monkeypatch.setattr(telegram.asyncio, "sleep", fake_sleep)
    ids = [m.id async for m in iter_after(client, "c", 0)]
    assert ids == [1, 2, 3, 4, 5] and slept and slept[0] >= 3.3
