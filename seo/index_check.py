"""Runs daily. For any blog post whose datePublished was exactly 7 days ago, asks Search Console
whether Google has indexed it and emails the result. Quiet on days with nothing due.

Manual use: INDEX_CHECK_URL=<url> checks one page; INDEX_CHECK_ALL=true checks every post."""
from __future__ import annotations

import os
from datetime import datetime

from . import config as C
from . import html as H
from .gsc import GSC, index_summary
from .mailer import preview_or_send
from .posts import Post, all_posts, due_for_index_check, sitemap_urls

NEXT_STEPS = {
    "Discovered - currently not indexed": "Google knows the URL but hasn't crawled it. Request indexing and "
                                          "link to the post from the homepage or another post.",
    "Crawled - currently not indexed": "Google crawled it and chose not to index it yet. Usually a thin or "
                                       "duplicate-feeling page: add depth, internal links, then request indexing.",
    "URL is unknown to Google": "Google hasn't found it. Check it's in sitemap.xml, then request indexing.",
}


def advice(summary: dict, in_sitemap: bool) -> str:
    if summary.get("indexed"):
        return "Indexed. Nothing to do."
    tips = []
    if not in_sitemap:
        tips.append("It is missing from sitemap.xml; add it.")
    tips.append(NEXT_STEPS.get(summary.get("coverage", ""),
                               "Open it in Search Console URL Inspection and click Request indexing."))
    return " ".join(tips)


def pick_posts(posts: list[Post], today) -> list[Post]:
    url = os.environ.get("INDEX_CHECK_URL", "").strip()
    if url:
        match = [p for p in posts if p.url.rstrip("/") == url.rstrip("/")]
        return match or [Post(path="", url=url, title=url, published=today)]
    if os.environ.get("INDEX_CHECK_ALL", "").lower() == "true":
        return posts
    return due_for_index_check(posts, today)


def main() -> None:
    today = datetime.now(C.TZ).date()
    posts = pick_posts(all_posts(), today)
    if not posts:
        print(f"No posts published {C.INDEX_CHECK_AFTER_DAYS} days ago ({today}); nothing to check.")
        return

    gsc = GSC(C.GSC_SITE)
    in_map = sitemap_urls()
    rows, text, not_indexed = [], [], 0
    for post in posts:
        s = index_summary(gsc.inspect(post.url))
        listed = post.url.rstrip("/") in in_map
        not_indexed += not s["indexed"]
        status = "Indexed" if s["indexed"] else s["coverage"]
        rows.append([H.link(post.url, post.title), status, s["last_crawl"] or "never",
                     advice(s, listed), H.link(s["link"], "Open in Search Console") if s["link"] else ""])
        text.append(f"- {post.title}: {status}. {advice(s, listed)} {s['link']}")

    verdict = "all indexed" if not not_indexed else f"{not_indexed} not indexed yet"
    subject = f"Fihma blog index check: {verdict}"
    body = (H.p(f"Index status {C.INDEX_CHECK_AFTER_DAYS} days after publishing, straight from Search Console.")
            + H.table(["Post", "Google status", "Last crawl", "What to do", ""], rows, align_right_from=99))
    preview_or_send(subject, H.WRAP.format(body=body), subject + "\n\n" + "\n".join(text), C.RECIPIENTS)


if __name__ == "__main__":
    main()
