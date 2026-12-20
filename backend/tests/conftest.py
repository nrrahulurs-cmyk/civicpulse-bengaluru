"""Keep the operator's real Telegram bot out of the tests. Environment values override `.env`."""

import os

os.environ["TELEGRAM_BOT_TOKEN"] = ""
# Tests use a fake local AI where they need one, never the model on this computer.
os.environ["LOCAL_LLM_ENABLED"] = "false"
