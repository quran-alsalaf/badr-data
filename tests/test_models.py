import pytest
from badr_sync.models import Media, Post, normalize_ar


def test_normalize_hamza_taa_yaa_tashkeel():
    assert normalize_ar("الأَحْكَامُ") == normalize_ar("الاحكام")
    assert normalize_ar("الصلاة") == normalize_ar("الصلاه")
    assert normalize_ar("مصطفى") == normalize_ar("مصطفي")
    assert normalize_ar("إِيمان آمن") == "ايمان امن"
    assert normalize_ar("  شرح   كتاب ") == "شرح كتاب"
    assert normalize_ar("ـالتـوحيد") == "التوحيد"


def test_media_rejects_unknown_kind():
    with pytest.raises(ValueError):
        Media(kind="sticker", mime=None, size=None)


def test_post_json_keys():
    p = Post(id="tg:c/5", channel="c", msg_ids=[5], date="2026-01-01T00:00:00Z", edited=None, text="t",
             entities=[], tags=[], reply_to=None, youtube=[],
             media=[Media("audio", "audio/mpeg", 10, url="https://m/a.mp3", sha256="x")])
    d = p.to_json()
    assert set(d) == {"id", "channel", "date", "edited", "text", "entities", "tags", "reply_to", "youtube", "media"}
    assert "sha256" not in d["media"][0] and Post.from_state(p.to_state()) == p
