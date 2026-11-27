"""Builds a SAMPLE catalog (fake posts, generated media) in the real v1 format.

For designing the app before any real copying. Titles of the 16 channels are the real ones
(from survey.json); every post is clearly labelled as a sample.
Usage: python scripts/make_sample_catalog.py <out_dir> <base_url>
"""
import json
import random
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from badr_sync.catalog import build_catalog, write_catalog
from badr_sync.models import Media, Post
from badr_sync.state import State
from badr_sync.storage import LocalStore

out, base = Path(sys.argv[1]), sys.argv[2]
survey = json.loads((Path(__file__).resolve().parent.parent / "survey.json").read_text(encoding="utf-8"))
work = out / "_work"
work.mkdir(parents=True, exist_ok=True)
store = LocalStore(out / "media", base + "/media")


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def audio(sec, freq):
    p = work / f"a{sec}_{freq}.mp3"
    if not p.exists():
        ff("-f", "lavfi", "-i", f"sine=frequency={freq}:duration={sec}", "-b:a", "48k", str(p))
    return store.put_file(p, "audio/mpeg"), sec


def image(i, w=900, h=600):
    p = work / f"i{i}.jpg"
    colors = ["0x1f5f4a", "0x8a5a2b", "0x2b4a8a", "0x6b2b6b", "0x3a3a3a"]
    if not p.exists():
        ff("-f", "lavfi", "-i", f"color=c={colors[i % 5]}:s={w}x{h}", "-frames:v", "1", str(p))
    return store.put_file(p, "image/jpeg")


def video():
    p = work / "v.mp4"
    if not p.exists():
        ff("-f", "lavfi", "-i", "testsrc=size=640x360:rate=24:duration=20", "-f", "lavfi", "-i", "sine=frequency=300:duration=20",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(p))
    th = work / "v.jpg"
    if not th.exists():
        ff("-i", str(p), "-frames:v", "1", str(th))
    return store.put_file(p, "video/mp4"), store.put_file(th, "image/jpeg")


def pdf():
    p = work / "sample.pdf"
    if not p.exists():
        p.write_bytes(b"%PDF-1.1\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
                      b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 300]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF")
    return store.put_file(p, "application/pdf")


random.seed(7)
state = State.empty()
cfg = []
now = datetime(2026, 11, 20, tzinfo=timezone.utc)
for ci, c in enumerate(survey["channels"]):
    key = c["key"]
    cfg.append({"id": key, "title": c["title"], "title_en": None})
    state.channels[key] = {"title": c["title"], "about": "قناة تجريبية لتصميم الواجهة.", "photo": image(ci, 300, 300).url}
    n = 40 if ci % 3 == 0 else 14
    for i in range(1, n + 1):
        d = (now - timedelta(days=(n - i) * 2, hours=ci)).strftime("%Y-%m-%dT%H:%M:%SZ")
        kind = i % 6
        text = f"درس تجريبي {i} — {c['title']}\nهذا منشور تجريبي لتصميم الواجهة، وليس من محتوى الشيخ."
        media, yt = [], []
        if kind == 0:
            text = f"فائدة تجريبية {i}\n" + "نص طويل للتجربة، وهو جزء من محتوى تجريبي لا علاقة له بالشيخ. " * 6
        elif kind in (1, 2):
            f, sec = audio(random.choice([30, 90, 200]), random.choice([330, 440, 550]))
            media = [Media("audio", "audio/mpeg", f.size, duration=sec, url=f.url, name=f"درس_{i}.mp3",
                           title=f"درس تجريبي {i}", performer="تجريبي")]
        elif kind == 3:
            media = [Media("image", "image/jpeg", image(i + k).size, w=900, h=600, url=image(i + k).url) for k in range(3)]
        elif kind == 5 and i % 12 == 5:
            vf, tf = video()
            media = [Media("video", "video/mp4", vf.size, duration=20, w=640, h=360, url=vf.url, thumb=tf.url, name=f"فيديو_{i}.mp4", title=f"فيديو تجريبي {i}")]
        elif kind == 4:
            f = pdf()
            media = [Media("document", "application/pdf", f.size, url=f.url, name=f"كتاب_تجريبي_{i}.pdf")]
        else:
            yt = ["dQw4w9WgXcQ"]
            text += "\nhttps://youtu.be/dQw4w9WgXcQ"
        post = Post(id=f"tg:{key}/{i}", channel=key, msg_ids=[i], date=d, edited=None, text=text,
                    entities=[{"t": "bold", "o": 0, "l": len(text.split("\n")[0])}], tags=["تجريبي"], reply_to=None, youtube=yt, media=media)
        state.posts[post.id] = post.to_state()
files = build_catalog(state, cfg, set(), now.strftime("%Y-%m-%dT%H:%M:%SZ"), None)
write_catalog(out / "catalog", files)
print("sample catalog:", out / "catalog" / "manifest.json", len(state.posts), "posts")
