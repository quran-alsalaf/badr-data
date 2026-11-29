"""Reads the last 12 months of every folder channel (text only, no downloads) and writes
active_report.md: monthly activity, the last long pause, and posts that look like a batch start.

Asks for api_id, api_hash and TG_SESSION in the terminal (hidden); nothing secret is written.
"""
import asyncio
import getpass
import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sys

from telethon import TelegramClient
from telethon.sessions import StringSession

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from badr_sync import telegram as tg  # noqa: E402
SUFFIX = "_" + sys.argv[1] if len(sys.argv) > 1 else ""
OUT = ROOT / f"active_report{SUFFIX}.md"
POSTS = ROOT / f"active_posts{SUFFIX}.tsv"  # every post of the last year: channel, date, id, kind, first line
KEYS = re.compile(r"الدفعة|دفعة|انطلاق|نبدأ|يبدأ|تبدأ|بداية|بدء|الأول\b|الأولى|التسجيل|المستوى|\(1\)|\(١\)|\b1\b|١\b")
GAP = timedelta(days=21)


def first_line(t: str) -> str:
    for line in (t or "").splitlines():
        if line.strip():
            return line.strip()[:140]
    return ""


async def main():
    api_id = int(os.environ.get("TG_API_ID") or input("api_id: ").strip())
    api_hash = os.environ.get("TG_API_HASH") or getpass.getpass("api_hash (مخفي): ").strip()
    session = os.environ.get("TG_SESSION") or getpass.getpass("TG_SESSION (مخفي، أو اضغط Enter للدخول برقم الجوال): ").strip()
    cfg = json.loads((ROOT / "config" / "channels.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    # optional args: <days> [channel keys...]  e.g. 730 mtoon_altawheed adeiat_adhkar
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 365
    only = set(sys.argv[2:])
    since = now - timedelta(days=days)
    out = [f"# تقرير نشاط القنوات — {now:%Y-%m-%d}\n"]
    async with TelegramClient(StringSession(session), api_id, api_hash) as client:
        chans = [c for c in await tg.resolve_channels(client, cfg) if not only or tg.channel_key(c) in only]
        rows = []
        lines = ["channel\tdate\tid\tkind\ttext"]
        for ch in chans:
            msgs = [m async for m in tg.iter_since(client, ch, since)]
            msgs = [m for m in msgs if m.action is None]
            for m in msgs:
                kind = "audio" if (m.voice or m.audio) else "photo" if m.photo else "video" if m.video else "file" if m.document else "text"
                txt = " ".join((m.message or "").split())[:160]
                lines.append(f"{tg.channel_key(ch)}\t{m.date:%Y-%m-%d %H:%M}\t{m.id}\t{kind}\t{txt}")
            last = msgs[-1].date if msgs else None
            months = Counter(m.date.strftime("%Y-%m") for m in msgs)
            # first post after the most recent pause of 3+ weeks = likely start of the current batch
            resume = msgs[0] if msgs else None
            for a, b in zip(msgs, msgs[1:]):
                if b.date - a.date >= GAP:
                    resume = b
            cands = [m for m in msgs if KEYS.search(m.message or "")][-12:]
            rows.append((last or since, ch, msgs, months, resume, cands))
            print(f"✓ {ch.title}: {len(msgs)} منشور في آخر سنة")
        rows.sort(key=lambda r: r[0], reverse=True)
        for last, ch, msgs, months, resume, cands in rows:
            out.append(f"\n## {ch.title}  (`{tg.channel_key(ch)}`)\n")
            out.append(f"- آخر منشور: {msgs[-1].date:%Y-%m-%d} (رقم {msgs[-1].id})" if msgs else "- لا منشورات في آخر سنة")
            out.append(f"- منشورات آخر 30 يوماً: {sum(1 for m in msgs if now - m.date <= timedelta(days=30))}")
            out.append("- حسب الشهر: " + "، ".join(f"{k}: {v}" for k, v in sorted(months.items())[-8:]))
            if resume:
                out.append(f"- أول منشور بعد آخر توقف (3 أسابيع فأكثر): {resume.date:%Y-%m-%d} رقم {resume.id} — {first_line(resume.message)}")
            if cands:
                out.append("- منشورات قد تكون بداية دفعة:")
                for m in cands:
                    out.append(f"  - {m.date:%Y-%m-%d} رقم {m.id} — {first_line(m.message)}")
        if not session:
            await client.log_out()  # one-off login (phone + code): leave no extra session behind
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
    POSTS.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nتم. التقرير في: {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
