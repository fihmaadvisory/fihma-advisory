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
from .posts import Post, all_posts, due_for_index_check, launch_checklist, sitemap_urls

# Per the seo-audit skill: request indexing once at launch; resubmitting doesn't speed anything up.
# If a post still isn't indexed, fix the cause (links, sitemap, thin content) rather than resubmitting.
NEXT_STEPS = {
    "Discovered - currently not indexed": "Google knows the URL but hasn't crawled it yet. Usually too few "
                                          "internal links: link it from the homepage and 2+ related pages.",
    "Crawled - currently not indexed": "Google crawled it and chose not to index it. Usually thin or "
                                       "duplicate-feeling: add original detail (numbers, steps, quotes) and links to it.",
    "URL is unknown to Google": "Google hasn't found it. Make sure it's in sitemap.xml and linked from other pages, "
                                "then request indexing once in Search Console.",
}


def advice(summary: dict, in_sitemap: bool) -> str:
    if summary.get("indexed"):
        return "Indexed. Nothing to do."
    tips = []
    if not in_sitemap:
        tips.append("It is missing from sitemap.xml; add it.")
    tips.append(NEXT_STEPS.get(summary.get("coverage", ""),
                               "Request indexing once in Search Console URL Inspection; if it was already "
                               "requested, fix links and content instead of resubmitting."))
    return " ".join(tips)


def checklist_html(post: Post) -> str:
    if not post.path:
        return ""
    items = launch_checklist(post)
    rows = [[name, "Yes" if ok else "Fix", detail] for name, ok, detail in items]
    return H.p(f"<b>{post.title}</b>: new-post checklist") + H.table(["Check", "OK?", "Detail"], rows,
                                                                     align_right_from=99)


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
            + H.table(["Post", "Google status", "Last crawl", "What to do", ""], rows, align_right_from=99)
            + H.h2("Launch checklist") + "".join(checklist_html(p) for p in posts))
    preview_or_send(subject, H.WRAP.format(body=body), subject + "\n\n" + "\n".join(text), C.RECIPIENTS)


if __name__ == "__main__":
    main()
