"""Settings for the SEO reports. Edit this file to change recipients, searches or thresholds."""
from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parent.parent
BLOG_DIR = REPO_ROOT / "blog"
SITEMAP = REPO_ROOT / "sitemap.xml"

SITE_URL = "https://fihmaadvisory.com"
# The Search Console property. A Domain property is written "sc-domain:fihmaadvisory.com";
# a URL-prefix property is the full URL with a trailing slash. Override with the GSC_SITE secret.
GSC_SITE = os.environ.get("GSC_SITE") or "sc-domain:fihmaadvisory.com"

TZ = ZoneInfo("America/New_York")

RECIPIENTS = ["max@fihmaadvisory.com", "sam@fihmaadvisory.com"]

# Search Console data runs about 2-3 days behind, so reports end this many days before today.
DATA_LAG_DAYS = 3

# Weekly report
CHART_DAYS = 90
TOP_QUERIES = 10
POST_IDEA_POSITION = (8.0, 20.0)   # average position range worth writing a post for
POST_IDEA_WINDOW_DAYS = 28         # look at 4 weeks so low-volume searches still show up
POST_IDEA_LIMIT = 15
RECENT_POST_DAYS = 60              # weekly email also lists index status of posts this new

# Index check: inspect each blog post this many days after its datePublished.
INDEX_CHECK_AFTER_DAYS = 7

# Monthly AI mention check
BRAND_TERMS = ["fihma"]            # a mention = any of these in the answer text (case-insensitive)
BRAND_DOMAIN = "fihmaadvisory.com"
AI_QUERIES = [
    "AI consultant for small business",
    "AI consultant for small business NYC",
    "AI consulting firm for small businesses in New Jersey",
    "best AI consultants for small businesses",
    "who can help my small business set up AI",
    "AI automation consultant for logistics and 3PL companies",
    "AI consultant for trades and field service businesses",
]
# Google AI Overviews are checked from this location (SerpApi).
AI_OVERVIEW_LOCATION = "New York,New York,United States"
OPENAI_MODEL = os.environ.get("OPENAI_MODEL") or "gpt-5"
PERPLEXITY_MODEL = os.environ.get("PERPLEXITY_MODEL") or "sonar-pro"
