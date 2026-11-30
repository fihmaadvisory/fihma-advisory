"""Connection check: confirms each secret works without sending any email. Run it from the
Actions tab ("SEO connection check") after adding the secrets."""
from __future__ import annotations

import json
import os
import smtplib
from datetime import datetime, timedelta

from . import config as C
from .gsc import GSC, index_summary
from .posts import all_posts


def line(ok: bool, name: str, detail: str) -> bool:
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {detail}")
    return ok


def main() -> None:
    results = []
    raw = os.environ.get("GSC_SERVICE_ACCOUNT_JSON", "")
    try:
        email = json.loads(raw).get("client_email", "?") if raw else "missing"
        gsc = GSC(C.GSC_SITE)
        end = datetime.now(C.TZ).date() - timedelta(days=C.DATA_LAG_DAYS)
        rows = gsc.query(end - timedelta(days=27), end, ["date"])
        results.append(line(True, "Search Console data", f"{C.GSC_SITE} as {email}: {len(rows)} days with data"))
        posts = all_posts()
        if posts:
            s = index_summary(gsc.inspect(posts[0].url))
            results.append(line(True, "URL inspection", f"{posts[0].url} -> {s['coverage']}"))
    except Exception as e:
        results.append(line(False, "Search Console", str(e)[:300]))

    user = os.environ.get("GMAIL_USER") or "maxfihma@gmail.com"
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
            smtp.login(user, (os.environ.get("GMAIL_APP_PASSWORD") or "").replace(" ", ""))
        results.append(line(True, "Gmail", f"can send as {user}"))
    except Exception as e:
        results.append(line(False, "Gmail", f"{user}: {e}"[:300]))

    for name in ("OPENAI_API_KEY", "PERPLEXITY_API_KEY", "SERPAPI_KEY"):
        line(bool(os.environ.get(name)), name, "set" if os.environ.get(name) else "not set (that engine will be skipped)")

    if not all(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
