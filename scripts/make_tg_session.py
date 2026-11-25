"""Logs in interactively and prints a StringSession for the TG_SESSION secret.

Nothing is written to disk. Paste the printed string straight into GitHub Secrets.
"""
import getpass

from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(input("api_id: ").strip())
api_hash = getpass.getpass("api_hash: ").strip()
with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\nTG_SESSION (سرّي — لا ترسله لأحد):\n")
    print(client.session.save())
