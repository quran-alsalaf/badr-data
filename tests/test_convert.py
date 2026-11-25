from badr_sync.convert import convert


def test_album_merged_into_one_post():
    from tests.fakes import fake
    msgs = [fake(id=10, grouped_id=7, photo=True, text="صور الدرس"), fake(id=11, grouped_id=7, photo=True),
            fake(id=12, grouped_id=7, photo=True)]
    [p] = convert(msgs, "ch")
    assert p.id == "tg:ch/10" and p.msg_ids == [10, 11, 12] and len(p.media) == 3 and p.text == "صور الدرس"


def test_album_caption_on_later_message():
    from tests.fakes import fake
    [p] = convert([fake(id=1, grouped_id=2, photo=True), fake(id=2, grouped_id=2, photo=True, text="تعليق")], "ch")
    assert p.text == "تعليق" and p.id == "tg:ch/1"


def test_text_only_post():
    from tests.fakes import fake
    [p] = convert([fake(id=3, text="فائدة: العلم قبل القول والعمل")], "ch")
    assert p.media == [] and p.text.startswith("فائدة")


def test_voice_note_and_audio():
    from tests.fakes import fake
    [a, b] = convert([fake(id=1, voice=True, duration=95),
                      fake(id=2, mime="audio/mpeg", file_name="الدرس_3.mp3", title="الدرس 3", size=45_000_000)], "ch")
    assert a.media[0].kind == "audio" and a.media[0].duration == 95
    assert b.media[0].title == "الدرس 3" and b.media[0].name == "الدرس_3.mp3"


def test_video_note_and_document():
    from tests.fakes import fake
    [v, d] = convert([fake(id=1, video_note=True, w=240, h=240),
                      fake(id=2, mime="application/pdf", file_name="كتاب.pdf")], "ch")
    assert v.media[0].kind == "video" and v.media[0].w == 240
    assert d.media[0].kind == "document" and d.media[0].name == "كتاب.pdf"


def test_ignored():
    from tests.fakes import fake
    assert convert([fake(id=1, service=True), fake(id=2, sticker=True), fake(id=3, poll=True),
                    fake(id=4, mime="video/mp4", size=3 * 1024**3), fake(id=5)], "ch") == []


def test_youtube_and_tags():
    from tests.fakes import fake
    [p] = convert([fake(id=5, text="#التوحيد درس https://youtu.be/abcdefghijk و https://www.youtube.com/watch?v=abcdefghijk",
                        entities=[("hashtag", 0, 8)])], "ch")
    assert p.youtube == ["abcdefghijk"] and p.tags == ["التوحيد"]
    assert p.entities == [{"t": "hashtag", "o": 0, "l": 8}]


def test_youtube_live_and_shorts():
    from tests.fakes import fake
    [p] = convert([fake(id=6, text="youtube.com/live/AAAAAAAAAAA youtube.com/shorts/BBBBBBBBBBB")], "ch")
    assert p.youtube == ["AAAAAAAAAAA", "BBBBBBBBBBB"]
