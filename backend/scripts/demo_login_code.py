"""Print the current two-factor code for the local demo officer (development only).

    python3 backend/scripts/demo_login_code.py
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.auth.mfa import compute_totp  # noqa: E402
from app.core.config import REPO_ROOT, get_settings  # noqa: E402

if get_settings().app_env != "development":
    raise SystemExit("This works only with APP_ENV=development.")
for line in (REPO_ROOT / ".env").read_text().splitlines():
    if line.startswith("DEV_BOOTSTRAP_ADMIN_TOTP_SECRET="):
        print(f"{compute_totp(line.partition('=')[2].strip())} (valid for {30 - int(time.time()) % 30} seconds)")
        break
else:
    raise SystemExit("No demo two-factor key is saved in .env.")
