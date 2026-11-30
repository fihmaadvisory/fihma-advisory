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


NOT_CONTENT_PAGES = {"404.html", "thank-you.html"}  # links from these don't help a post get found


def _path_for(url: str) -> str:
    path = url.replace(C.SITE_URL, "") or "/"
    return path.rstrip("/") or "/"


def inbound_links(post_url: str, root: Path | None = None) -> list[str]:
    """Other pages in the repo that link to this URL (relative or absolute links)."""
    root = root or C.REPO_ROOT
    target = _path_for(post_url)
    pages = []
    for f in sorted(list(root.glob("*.html")) + list((root / "blog").glob("*.html"))):
        if f.name in NOT_CONTENT_PAGES:
            continue
        html = f.read_text(encoding="utf-8", errors="replace")
        hrefs = {_path_for(h.split("#")[0].split("?")[0].replace(".html", ""))
                 for h in re.findall(r'href="([^"]+)"', html)
                 if h.startswith("/") or h.startswith(C.SITE_URL)}
        own = f.relative_to(root).as_posix().replace("index.html", "").replace(".html", "")
        if target in hrefs and _path_for("/" + own) != target:
            pages.append(f.relative_to(root).as_posix())
    return pages


def launch_checklist(post: Post, root: Path | None = None) -> list[tuple[str, bool, str]]:
    """The seo-audit skill's 'shipping a new page' checklist, for what can be checked from the repo."""
    root = root or C.REPO_ROOT
    html = (root / post.path).read_text(encoding="utf-8", errors="replace")
    title = (_TITLE.search(html).group(1) if _TITLE.search(html) else "").strip()
    desc = re.search(r'<meta name="description" content="([^"]*)"', html, re.I)
    canon = _CANON.search(html)
    links = inbound_links(post.url, root)
    h1s = len(re.findall(r"<h1[\s>]", html, re.I))
    return [
        ("Linked from 3+ other pages", len(links) >= 3, f"{len(links)}: {', '.join(links) or 'none'}"),
        ("In sitemap.xml", post.url.rstrip("/") in sitemap_urls(root / "sitemap.xml"), ""),
        ("Self-referencing canonical", bool(canon) and canon.group(1).rstrip("/") == post.url.rstrip("/"), ""),
        ("Exactly one H1", h1s == 1, f"{h1s} found"),
        ("Title 60 characters or less", 0 < len(title) <= 60, f"{len(title)} chars"),
        ("Meta description 120-160 characters", bool(desc) and 120 <= len(desc.group(1)) <= 160,
         f"{len(desc.group(1)) if desc else 0} chars"),
        ("No noindex", "noindex" not in html.lower(), ""),
    ]
