"""Read-only Search Console client using a service account."""
from __future__ import annotations

import json
import os
from datetime import date
from urllib.parse import quote

READONLY_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
API = "https://searchconsole.googleapis.com"


class GSCError(RuntimeError):
    pass


class GSC:
    def __init__(self, site: str, service_account_json: str | None = None, session=None):
        self.site = site
        if session is not None:
            self.session = session
            return
        raw = service_account_json or os.environ.get("GSC_SERVICE_ACCOUNT_JSON", "")
        if not raw.strip():
            raise GSCError("GSC_SERVICE_ACCOUNT_JSON secret is missing.")
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account

        info = json.loads(raw)
        creds = service_account.Credentials.from_service_account_info(info, scopes=[READONLY_SCOPE])
        self.session = AuthorizedSession(creds)
        self.client_email = info.get("client_email", "")

    def _post(self, url: str, body: dict) -> dict:
        r = self.session.post(url, json=body, timeout=60)
        if r.status_code == 403:
            raise GSCError(
                f"Search Console refused access (403) for {self.site}. Check that the service account "
                f"is added as a user on exactly this property in Search Console. Details: {r.text[:300]}"
            )
        if r.status_code >= 400:
            raise GSCError(f"Search Console error {r.status_code}: {r.text[:500]}")
        return r.json()

    def query(self, start: date, end: date, dimensions: list[str], row_limit: int = 1000,
              filters: list[dict] | None = None) -> list[dict]:
        """Search Analytics rows: [{keys: [...], clicks, impressions, ctr, position}]."""
        url = f"{API}/webmasters/v3/sites/{quote(self.site, safe='')}/searchAnalytics/query"
        body: dict = {
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "dimensions": dimensions,
            "rowLimit": row_limit,
        }
        if filters:
            body["dimensionFilterGroups"] = [{"filters": filters}]
        return self._post(url, body).get("rows", [])

    def inspect(self, page_url: str) -> dict:
        """URL Inspection result for one page (index status as Google has it)."""
        url = f"{API}/v1/urlInspection/index:inspect"
        data = self._post(url, {"inspectionUrl": page_url, "siteUrl": self.site, "languageCode": "en-US"})
        return data.get("inspectionResult", {})


def index_summary(result: dict) -> dict:
    """Flatten an inspection result into what the emails show."""
    status = result.get("indexStatusResult", {}) or {}
    verdict = status.get("verdict", "VERDICT_UNSPECIFIED")
    return {
        "indexed": verdict == "PASS",
        "verdict": verdict,
        "coverage": status.get("coverageState", "Unknown"),
        "last_crawl": (status.get("lastCrawlTime") or "")[:10],
        "google_canonical": status.get("googleCanonical", ""),
        "robots": status.get("robotsTxtState", ""),
        "fetch": status.get("pageFetchState", ""),
        "link": result.get("inspectionResultLink", ""),
    }
