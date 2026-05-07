## Separate Telegram Bot Setup

Use this when you want a second Telegram bot without sharing state, memory, or polling with the current production bot.

### What is isolated

- Cloud Run service name
- GCS state prefix for chat context and memory
- GCS media prefix for Telegram uploads
- Telegram bot token

### Prepared template

Copy and fill:

`/Users/akshaye/Documents/Claw Bot/telegram_bot_isolated.env.example`

Keep `TELEGRAM_BOT_TOKEN` blank until the new BotFather token exists.

### Deploy pattern

```bash
set -a
source /Users/akshaye/Documents/Claw\ Bot/telegram_bot_isolated.env.example
set +a
bash /Users/akshaye/Documents/Claw\ Bot/deploy_gcp_brain.sh
```

### Recommended values for the second bot

- `SERVICE_NAME=clawbot-brain-lab`
- `IMAGE_NAME=clawbot-brain`
- `TELEGRAM_STATE_PREFIX=telegram_state/clawbot-brain-lab`
- `TELEGRAM_MEDIA_PREFIX=telegram_media/clawbot-brain-lab`

This keeps the new bot fully separate while reusing the same dashboard and model stack.
