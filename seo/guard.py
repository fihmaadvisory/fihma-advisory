"""Once-per-period guard. GitHub sometimes skips or delays scheduled runs, so each workflow is
scheduled a few times; this exits 'skip' if a run of the same workflow already succeeded
in the current period (day / week / month, New York time). Prints 'run' or 'skip'."""
from __future__ import annotations

import os
import sys
from datetime import datetime

import requests

from . import config as C


def period_key(dt: datetime, period: str) -> str:
    if period == "day":
        return dt.strftime("%Y-%m-%d")
    if period == "week":
        y, w, _ = dt.isocalendar()
        return f"{y}-W{w:02d}"
    if period == "month":
        return dt.strftime("%Y-%m")
    raise ValueError(period)


def already_ran(runs: list[dict], now: datetime, period: str, current_id: int) -> bool:
    key = period_key(now, period)
    for run in runs:
        if run.get("id") == current_id or run.get("conclusion") != "success":
            continue
        started = datetime.fromisoformat(run["run_started_at"].replace("Z", "+00:00")).astimezone(C.TZ)
        if period_key(started, period) == key:
            return True
    return False


def main() -> None:
    period = sys.argv[1]
    if os.environ.get("GITHUB_EVENT_NAME") != "schedule":
        print("run")  # manual runs always go
        return
    repo, run_id = os.environ["GITHUB_REPOSITORY"], int(os.environ["GITHUB_RUN_ID"])
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
    run = requests.get(f"https://api.github.com/repos/{repo}/actions/runs/{run_id}", headers=headers, timeout=30).json()
    runs = requests.get(f"https://api.github.com/repos/{repo}/actions/workflows/{run['workflow_id']}/runs",
                        params={"per_page": 30, "status": "success"}, headers=headers, timeout=30).json()
    print("skip" if already_ran(runs.get("workflow_runs", []), datetime.now(C.TZ), period, run_id) else "run")


if __name__ == "__main__":
    main()
