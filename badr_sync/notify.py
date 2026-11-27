"""'New content' push notifications (FCM topics new-ar / new-en), sent after a sync that added posts."""
from __future__ import annotations

import json
import os

from .models import Post

TITLE = {"ar": "الشيخ عبد الرزاق البدر", "en": "Sheikh Abdur-Razzaq Al-Badr"}


def _one_line(p: Post, channel_titles: dict[str, str]) -> str:
    for line in p.text.splitlines():
        if line.strip():
            return line.strip()[:120]
    for m in p.media:
        if m.title or m.name:
            return (m.title or m.name)[:120]
    return channel_titles.get(p.channel, p.channel)


def build_new_messages(new_posts: list[Post], channel_titles: dict[str, str] | None = None) -> list[dict]:
    if not new_posts:
        return []
    titles = channel_titles or {}
    if len(new_posts) == 1:
        line = _one_line(new_posts[0], titles)
        ar = en = line
        pid = new_posts[0].id
    else:
        n = len(new_posts)
        ar, en, pid = f"أُضيف {n} من المواد الجديدة", f"{n} new items added", ""
    return [
        {"topic": "new-ar", "title": TITLE["ar"], "body": ar, "data": {"type": "new", "id": pid}},
        {"topic": "new-en", "title": TITLE["en"], "body": en, "data": {"type": "new", "id": pid}},
    ]


def send(messages: list[dict], sa_json: str | None = None) -> bool:
    """Sends via FCM HTTP v1. Without the FCM_SERVICE_ACCOUNT secret (local runs) nothing is sent."""
    sa_json = sa_json if sa_json is not None else os.environ.get("FCM_SERVICE_ACCOUNT")
    if not messages or not sa_json:
        return False
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    info = json.loads(sa_json)
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/firebase.messaging"])
    s = AuthorizedSession(creds)
    url = f"https://fcm.googleapis.com/v1/projects/{info['project_id']}/messages:send"
    ok = True
    for m in messages:
        body = {"message": {"topic": m["topic"], "notification": {"title": m["title"], "body": m["body"]}, "data": m["data"]}}
        r = s.post(url, json=body, timeout=20)
        ok = ok and r.status_code == 200
    return ok
