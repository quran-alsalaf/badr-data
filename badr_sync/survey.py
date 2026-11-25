"""Size survey: counts and bytes per channel and kind, without downloading anything."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from .models import Media

FREE_GB = 10
USD_PER_GB_MONTH = 0.015
KIND_AR = {"audio": "صوتيات", "video": "فيديو", "document": "ملفات/كتب", "image": "صور", "text": "نصوص"}


def summarize(rows: Iterable[tuple[str, Media | None]]) -> dict:
    out: dict = defaultdict(lambda: defaultdict(lambda: {"count": 0, "bytes": 0}))
    for ch, m in rows:
        kind = m.kind if m else "text"
        out[ch][kind]["count"] += 1
        out[ch][kind]["bytes"] += (m.size or 0) if m else 0
    return {ch: dict(v) for ch, v in out.items()}


def estimate_monthly_usd(total_bytes: int) -> float:
    return max(0.0, total_bytes / 1024**3 - FREE_GB) * USD_PER_GB_MONTH


def _gb(b: int) -> str:
    return f"{b / 1024**3:,.2f} GB"


def report(summary: dict, titles: dict[str, str]) -> str:
    lines = []
    totals: dict = defaultdict(lambda: {"count": 0, "bytes": 0})
    for ch, kinds in summary.items():
        ch_bytes = sum(v["bytes"] for v in kinds.values())
        lines.append(f"\n■ {titles.get(ch, ch)}  ({ch})  — {_gb(ch_bytes)}")
        for k in ("audio", "video", "document", "image", "text"):
            if k in kinds:
                v = kinds[k]
                lines.append(f"    {KIND_AR[k]:<10} {v['count']:>7,}   {_gb(v['bytes']) if k != 'text' else ''}")
                totals[k]["count"] += v["count"]
                totals[k]["bytes"] += v["bytes"]
    total = sum(v["bytes"] for v in totals.values())
    lines.append("\n════ المجموع ════")
    for k, v in totals.items():
        lines.append(f"    {KIND_AR[k]:<10} {v['count']:>7,}   {_gb(v['bytes']) if k != 'text' else ''}")
    lines.append(f"    الحجم الكلي: {_gb(total)}")
    lines.append(f"    التكلفة الشهرية التقديرية للتخزين: ${estimate_monthly_usd(total):,.2f}")
    return "\n".join(lines)


async def run_survey(client, cfg: dict, out_path: Path) -> dict:
    from .convert import media_of
    from .telegram import channel_key, iter_after, resolve_channels

    channels = await resolve_channels(client, cfg)
    if not channels:
        raise SystemExit("لم أجد أي قناة في المجلد أو الإعدادات.")
    titles = {channel_key(c): c.title for c in channels}
    rows: list[tuple[str, Media | None]] = []
    for c in channels:
        key = channel_key(c)
        print(f"… أقرأ: {c.title}", flush=True)
        seen_groups: set[int] = set()
        async for m in iter_after(client, c, 0):
            if m.action is not None:
                continue
            media = media_of(m)
            if media:
                rows.append((key, media))
            elif (m.message or "").strip() and not (m.grouped_id and m.grouped_id in seen_groups):
                rows.append((key, None))
            if m.grouped_id:
                seen_groups.add(m.grouped_id)
    summary = summarize(rows)
    result = {
        "channels": [{"key": channel_key(c), "id": c.id, "username": c.username, "title": c.title}
                     for c in channels],
        "summary": summary,
        "total_bytes": sum(v["bytes"] for k in summary.values() for v in k.values()),
    }
    result["monthly_usd"] = round(estimate_monthly_usd(result["total_bytes"]), 2)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(report(summary, titles))
    print(f"\nحُفظت النتيجة في {out_path}")
    return result
