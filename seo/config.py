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
POST_IDEA_MIN_IMPRESSIONS = 10     # raise to ~100 once the site has real traffic (seo-audit "striking distance" floor)
# "Weak click-through": ranking near the top but few clicks, so the title/description needs work.
CTR_FIX_MAX_POSITION = 5.0
CTR_FIX_MIN_IMPRESSIONS = 30
CTR_FIX_MAX_CTR = 0.03
RECENT_POST_DAYS = 60              # weekly email also lists index status of posts this new

# Topic picker: searches where Google shows us but no page is really about them (homepage, about,
# blog index, data page), so a dedicated post has the best shot. Brand searches are skipped.
TOPIC_PICK_WINDOW_DAYS = 28
TOPIC_PICK_MIN_IMPRESSIONS = 5
NON_TOPIC_PAGES = {"/", "/about", "/blog", "/data", "/thank-you"}

# Starter topics: used, in order, on weeks when the search data has no pick yet (a new site with
# little Google traffic). Each is skipped once picked. Edit or reorder freely; add more any time.
# (main search, related searches the same post should answer)
STARTER_TOPICS = [
    ("how can a small business use AI", ["ai for small business owners", "ai tools for small business",
                                         "is ai worth it for a small business"]),
    ("how much does an AI consultant cost", ["ai consultant cost for small business", "ai consulting pricing",
                                             "is an ai consultant worth it"]),
    ("how to use AI to cut admin work", ["ai for paperwork", "automate admin tasks small business",
                                         "ai for invoices and emails"]),
    ("how to stop entering data twice", ["connect quickbooks to other software", "automate data entry small business",
                                         "sync quickbooks and email"]),
    ("AI for logistics companies", ["ai for 3pl warehouses", "ai for small distributors",
                                    "how are small warehouses using ai"]),
    ("AI for field service businesses", ["ai for contractors", "ai for hvac and plumbing companies",
                                         "ai scheduling and dispatch"]),
    ("what to look for when hiring an AI consultant", ["questions to ask an ai consultant", "ai consultant red flags",
                                                       "ai consultant vs software"]),
    ("custom AI tools vs expensive business software", ["replace saas with custom tools", "cut software costs with ai",
                                                        "build vs buy business software"]),
    ("what is an AI audit for a small business", ["ai readiness assessment", "where to start with ai in my business",
                                                  "ai audit checklist"]),
    ("AI for small businesses in New Jersey", ["ai consultant new jersey", "ai consultant nyc small business",
                                               "local ai help for small business"]),
]

# Post refresher: flag a blog post when its last 28 days are clearly worse than the 28 before.
REFRESH_WINDOW_DAYS = 28
REFRESH_MIN_PREV_IMPRESSIONS = 50   # ignore posts too small to judge
REFRESH_POSITION_DROP = 3.0         # average position got this much worse, or
REFRESH_IMPRESSION_DROP = 0.40      # impressions fell this share

# Index check: inspect each blog post this many days after its datePublished.
INDEX_CHECK_AFTER_DAYS = 7

# Monthly AI mention check (method from the ai-seo skill: a small fixed portfolio of buyer
# prompts across intent families, each run several times per engine, reported as a rate).
BRAND_TERMS = ["fihma"]            # a mention = any of these in the answer text (case-insensitive)
BRAND_DOMAIN = "fihmaadvisory.com"
# Bump the version whenever AI_PROMPTS changes; month-over-month comparisons only use the same version.
PORTFOLIO_VERSION = 1
# (topic, prompt). Topics group prompts for scoring. "Brand check" prompts are controls: Fihma should
# always appear there; if they drop, the engine changed, not your SEO. They also show what AI says about you.
AI_PROMPTS = [
    ("Small business AI consultant", "AI consultant for small business"),
    ("Small business AI consultant", "best AI consulting firms for small businesses in New York"),
    ("Small business AI consultant", "AI consultant for small business in New Jersey"),
    ("Small business AI consultant", "who can help my small business set up AI tools"),
    ("Problem research", "how can a small business owner use AI to cut down on admin work"),
    ("Problem research", "how do I connect QuickBooks, email and my operations software so I stop entering data twice"),
    ("Problem research", "is it worth replacing expensive business software with custom AI tools"),
    ("Logistics and trades", "AI consultant for logistics and 3PL companies"),
    ("Logistics and trades", "AI automation for trades and field service businesses"),
    ("Logistics and trades", "how are small warehouses and distributors using AI"),
    ("Pricing and validation", "how much does an AI consultant cost for a small business"),
    ("Pricing and validation", "what should I look for when hiring an AI consultant for my business"),
    ("Brand check", "What is Fihma Advisory?"),
    ("Brand check", "Is Fihma Advisory a good AI consultant for small businesses?"),
]
RUNS_PER_PROMPT = {"ChatGPT": 3, "Perplexity": 3, "Google AI Overview": 1}  # AI answers vary run to run;
# Google AI Overviews are steadier and SerpApi's free plan allows 50 searches an hour, so 1 run there.
AI_OVERVIEW_LOCATION = "New York,New York,United States"
OPENAI_MODEL = os.environ.get("OPENAI_MODEL") or "gpt-5"
PERPLEXITY_MODEL = os.environ.get("PERPLEXITY_MODEL") or "sonar-pro"
HISTORY_FILE = os.environ.get("AI_HISTORY_FILE") or "seo-data/ai_mentions_history.csv"
