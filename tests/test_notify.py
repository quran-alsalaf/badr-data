from badr_sync.models import Media, Post
from badr_sync.notify import build_new_messages


def p(i, text="", media=None, ch="c"):
    return Post(id=f"tg:{ch}/{i}", channel=ch, msg_ids=[i], date="2026-01-01T00:00:00Z", edited=None, text=text, media=media or [])


def test_nothing_new_no_message():
    assert build_new_messages([]) == []


def test_many_posts_count_text():
    ms = build_new_messages([p(1, "a"), p(2, "b"), p(3, "c")])
    assert [m["topic"] for m in ms] == ["new-ar", "new-en"]
    assert ms[0]["body"] == "أُضيف 3 من المواد الجديدة" and ms[1]["body"] == "3 new items added"
    assert ms[0]["data"] == {"type": "new", "id": ""}


def test_single_post_first_line_and_id():
    ms = build_new_messages([p(7, "\nشرح كتاب التوحيد - الدرس 5\nتفاصيل")])
    assert ms[0]["body"] == "شرح كتاب التوحيد - الدرس 5" and ms[0]["data"] == {"type": "new", "id": "tg:c/7"}


def test_single_post_without_text_uses_media_then_channel():
    a = build_new_messages([p(1, media=[Media("audio", "audio/mpeg", 1, title="الدرس 3")])])
    assert a[0]["body"] == "الدرس 3"
    b = build_new_messages([p(2, media=[Media("image", "image/jpeg", 1)])], {"c": "الفقه"})
    assert b[0]["body"] == "الفقه"
