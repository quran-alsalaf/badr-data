import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "survey":
        from .survey import run_survey
        from .telegram import client_from_env

        cfg = json.loads((ROOT / "config" / "channels.json").read_text(encoding="utf-8"))

        async def go():
            client = client_from_env(interactive=True)
            await client.start()  # asks for phone, code and 2FA password if not logged in
            try:
                await run_survey(client, cfg, ROOT / "survey.json")
            finally:
                await client.disconnect()

        asyncio.run(go())
        return 0
    if cmd == "sync":
        import argparse
        import os
        from datetime import datetime, timezone

        from .run import sync
        from .storage import R2Store
        from .telegram import client_from_env

        ap = argparse.ArgumentParser(prog="badr_sync sync")
        ap.add_argument("--full", action="store_true")
        ap.add_argument("--budget-minutes", type=float, default=25)
        ap.add_argument("--recheck", action="store_true")
        a = ap.parse_args(argv[1:])
        cfg = json.loads((ROOT / "config" / "channels.json").read_text(encoding="utf-8"))
        rules = json.loads((ROOT / "config" / "rules.json").read_text(encoding="utf-8"))

        # Name (never print) any missing secret, so a misconfigured run explains itself.
        need = ["TG_API_ID", "TG_API_HASH", "TG_SESSION", "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID",
                "R2_SECRET_ACCESS_KEY", "R2_BUCKET", "MEDIA_BASE_URL"]
        missing = [k for k in need if not os.environ.get(k, "").strip()]
        if missing:
            print(f"::error::أسرار ناقصة أو فارغة في GitHub: {', '.join(missing)}")
            return 2

        try:
            from telethon.sessions import StringSession
            StringSession(os.environ["TG_SESSION"].strip())
        except Exception:
            print("::error::قيمة TG_SESSION في GitHub ناقصة أو منسوخة خطأ — أعد توليدها بـ scripts/make_tg_session.py")
            return 2

        async def go():
            client = client_from_env()
            await client.connect()
            if not await client.is_user_authorized():
                print("::error::جلسة تليجرام غير صالحة (TG_SESSION)")
                raise SystemExit(2)
            try:
                now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                r = await sync(client, R2Store.from_env(), ROOT / "state", ROOT / "public", cfg, rules, now,
                               a.budget_minutes * 60, a.recheck, a.full)
            finally:
                await client.disconnect()
            print(f"جديد {len(r.new)} | محدّث {len(r.updated)} | محذوف {len(r.removed)} | فاشل {len(r.failed)}"
                  f" | {'مكتمل' if r.complete else 'توقف بحدّ الوقت'}")
            out = os.environ.get("GITHUB_OUTPUT")
            if out:
                with open(out, "a") as f:
                    f.write(f"new_count={len(r.new)}\nfailed_count={len(r.failed)}\ncomplete={str(r.complete).lower()}\n")
            return 1 if r.failed else 0

        try:
            return asyncio.run(go())
        except SystemExit:
            raise
        except Exception as e:  # surface the cause as a public annotation (message only, no values)
            print(f"::error::{type(e).__name__}: {str(e)[:300]}")
            raise
    print("usage: python -m badr_sync survey|sync", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
