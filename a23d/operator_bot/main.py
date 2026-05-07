from __future__ import annotations

import sys

from .bot import TelegramMediaOperator
from .config import load_settings


def main() -> int:
    settings = load_settings()
    if not settings.telegram_bot_token:
        print("Missing TELEGRAM_BOT_TOKEN. Add it to .env or the environment.", file=sys.stderr)
        return 1
    operator = TelegramMediaOperator(settings)
    app = operator.build_app()
    app.run_polling(close_loop=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
