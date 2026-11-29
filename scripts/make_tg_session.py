"""Logs in interactively and copies a StringSession for the TG_SESSION secret to the clipboard.

Nothing is written to disk or printed. Paste (Cmd+V) straight into GitHub Secrets.
"""
import getpass
import subprocess

from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(input("api_id: ").strip())
api_hash = getpass.getpass("api_hash (مخفي): ").strip()
with TelegramClient(StringSession(), api_id, api_hash) as client:
    s = client.session.save()
StringSession(s)  # sanity check: the copied value must decode
subprocess.run(["pbcopy"], input=s.encode(), check=True)
print(f"\n✓ نُسخت الجلسة إلى الحافظة ({len(s)} حرفاً). الصقها بـ Cmd+V في GitHub كما هي، ولا ترسلها لأحد.")
