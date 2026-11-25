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
    print("usage: python -m badr_sync survey", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
