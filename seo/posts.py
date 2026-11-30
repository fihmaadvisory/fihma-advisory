"""Finds blog posts in the repo and the date each went live (from its BlogPosting datePublished)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import config as C

_LD = re.compile(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
_CANON = re.compile(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', re.I)
_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)


@dataclass
class Post:
    path: str
    url: str
    title: str
    published: date


def _blog_posting(html: str) -> dict | None:
    for block in _LD.findall(html):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for item in items:
            if isinstance(item, dict) and item.get("@type") in ("BlogPosting", "Article", "NewsArticle"):
                return item
    return None


def parse_post(path: Path) -> Post | None:
    html = path.read_text(encoding="utf-8", errors="replace")
    item = _blog_posting(html)
    if not item or not item.get("datePublished"):
        return None
    published = date.fromisoformat(str(item["datePublished"])[:10])
    canon = _CANON.search(html)
    url = canon.group(1) if canon else f"{C.SITE_URL}/blog/{path.stem}"
    title_m = _TITLE.search(html)
    title = (item.get("headline") or (title_m.group(1) if title_m else path.stem)).split(" | ")[0].strip()
    return Post(path=str(path.relative_to(C.REPO_ROOT)), url=url, title=title, published=published)


def all_posts(blog_dir: Path | None = None) -> list[Post]:
    blog_dir = blog_dir or C.BLOG_DIR
    posts = [p for f in sorted(blog_dir.glob("*.html")) if (p := parse_post(f))]
    return sorted(posts, key=lambda p: p.published, reverse=True)


def due_for_index_check(posts: list[Post], today: date, after_days: int = C.INDEX_CHECK_AFTER_DAYS) -> list[Post]:
    return [p for p in posts if (today - p.published).days == after_days]


def sitemap_urls(sitemap: Path | None = None) -> set[str]:
    sitemap = sitemap or C.SITEMAP
    if not sitemap.exists():
        return set()
    return {u.strip().rstrip("/") for u in re.findall(r"<loc>(.*?)</loc>", sitemap.read_text())}
