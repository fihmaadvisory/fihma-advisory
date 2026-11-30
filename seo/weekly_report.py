"""Monday email: 90-day clicks/impressions chart, this week's top searches, and searches sitting
at positions 8-20 (page one's bottom and page two) that are worth turning into posts."""
from __future__ import annotations

import io
from datetime import date, datetime, timedelta

from . import config as C
from . import html as H
from .gsc import GSC, index_summary
from .mailer import preview_or_send
from .posts import all_posts


# ---- pure logic (tested) -----------------------------------------------------------------
def report_dates(today: date) -> dict[str, date]:
    end = today - timedelta(days=C.DATA_LAG_DAYS)
    return {
        "end": end,
        "week_start": end - timedelta(days=6),
        "prev_end": end - timedelta(days=7),
        "prev_start": end - timedelta(days=13),
        "chart_start": end - timedelta(days=C.CHART_DAYS - 1),
        "ideas_start": end - timedelta(days=C.POST_IDEA_WINDOW_DAYS - 1),
    }


def fill_daily(rows: list[dict], start: date, end: date) -> list[tuple[date, int, int]]:
    """Every day in range, with 0 for days Search Console returned nothing."""
    by_day = {r["keys"][0]: r for r in rows}
    out, d = [], start
    while d <= end:
        r = by_day.get(d.isoformat(), {})
        out.append((d, int(r.get("clicks", 0)), int(r.get("impressions", 0))))
        d += timedelta(days=1)
    return out


def totals(rows: list[dict]) -> dict:
    clicks = sum(r.get("clicks", 0) for r in rows)
    impr = sum(r.get("impressions", 0) for r in rows)
    pos = (sum(r.get("position", 0) * r.get("impressions", 0) for r in rows) / impr) if impr else 0.0
    return {"clicks": int(clicks), "impressions": int(impr), "ctr": (clicks / impr) if impr else 0.0, "position": pos}


def top_queries(rows: list[dict], limit: int = C.TOP_QUERIES) -> list[dict]:
    ranked = sorted(rows, key=lambda r: (-r.get("clicks", 0), -r.get("impressions", 0), r.get("position", 99)))
    return ranked[:limit]


def pages_per_query(rows: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        out[r["keys"][0]] = out.get(r["keys"][0], 0) + 1
    return out


def post_ideas(rows: list[dict], lo: float = C.POST_IDEA_POSITION[0], hi: float = C.POST_IDEA_POSITION[1],
               limit: int = C.POST_IDEA_LIMIT, min_impr: int = C.POST_IDEA_MIN_IMPRESSIONS) -> list[dict]:
    """'Striking distance' (seo-audit skill): (query, page) rows at average position lo-hi with enough
    impressions, most impressions first. One row per query, keeping its biggest page; the row gets
    'competing_pages' > 1 when several of your pages rank for the same query (cannibalization)."""
    counts = pages_per_query(rows)
    best: dict[str, dict] = {}
    for r in rows:
        if not lo <= r.get("position", 0) <= hi or r.get("impressions", 0) < min_impr:
            continue
        q = r["keys"][0]
        if q not in best or r.get("impressions", 0) > best[q].get("impressions", 0):
            best[q] = {**r, "competing_pages": counts.get(q, 1)}
    return sorted(best.values(), key=lambda r: (-r.get("impressions", 0), r.get("position", 99)))[:limit]


def idea_action(r: dict) -> str:
    """The smallest change likely to close the gap (seo-audit rankings-push)."""
    page = r["keys"][1].replace(C.SITE_URL, "") or "/"
    if r.get("competing_pages", 1) > 1:
        return f"{r['competing_pages']} of your pages compete for this. Pick one, merge the other into it."
    if page.startswith("/blog/") and page != "/blog/":
        return "Add a section answering this to the post, put the answer in its first lines, link to it from 3+ pages."
    return "Write a post that answers this directly and link it from this page."


def ctr_fixes(rows: list[dict], max_pos: float = C.CTR_FIX_MAX_POSITION, min_impr: int = C.CTR_FIX_MIN_IMPRESSIONS,
              max_ctr: float = C.CTR_FIX_MAX_CTR) -> list[dict]:
    """Ranking near the top but rarely clicked: rewrite the title and description only."""
    hits = [r for r in rows if r.get("position", 99) <= max_pos and r.get("impressions", 0) >= min_impr
            and (r.get("clicks", 0) / r["impressions"]) < max_ctr]
    return sorted(hits, key=lambda r: -r["impressions"])[:10]


def pct_change(now: float, before: float) -> str:
    if before == 0:
        return "new" if now else "flat"
    ch = (now - before) / before * 100
    return f"{ch:+.0f}%"


def chart_png(series: list[tuple[date, int, int]]) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    days = [d for d, _, _ in series]
    clicks = [c for _, c, _ in series]
    impr = [i for _, _, i in series]
    fig, ax1 = plt.subplots(figsize=(9, 3.4), dpi=150)
    ax2 = ax1.twinx()
    ax2.fill_between(days, impr, color="#9db8f0", alpha=0.35, linewidth=0)
    ax2.plot(days, impr, color="#5b84d6", linewidth=1.2, label="Impressions")
    ax1.plot(days, clicks, color="#111827", linewidth=1.8, label="Clicks")
    ax1.set_zorder(ax2.get_zorder() + 1)
    ax1.patch.set_visible(False)
    ax1.set_ylabel("Clicks", color="#111827")
    ax2.set_ylabel("Impressions", color="#5b84d6")
    ax1.set_ylim(bottom=0, top=max(clicks + [1]) * 1.15)
    ax2.set_ylim(bottom=0, top=max(impr + [1]) * 1.15)
    ax1.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=2))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
    for ax in (ax1, ax2):
        ax.spines["top"].set_visible(False)
        ax.tick_params(labelsize=8)
    ax1.grid(axis="y", color="#eee")
    ax1.set_title(f"Google Search: last {len(series)} days", fontsize=10, loc="left")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8, frameon=False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


# ---- email -------------------------------------------------------------------------------
def build_email(today: date, daily: list[tuple[date, int, int]], week: dict, prev: dict,
                top: list[dict], ideas: list[dict], recent_index: list[tuple], dates: dict,
                fixes: list[dict] | None = None) -> tuple[str, str, str]:
    rng = f"{dates['week_start']:%b %-d} to {dates['end']:%b %-d}"
    subject = f"Fihma SEO weekly: {week['clicks']} clicks, {week['impressions']} impressions ({rng})"

    body = [H.p(f"<b>Week of {rng}</b> (Search Console runs about {C.DATA_LAG_DAYS} days behind).")]
    body.append(H.table(
        ["", "This week", "Last week", "Change"],
        [
            ["Clicks", week["clicks"], prev["clicks"], pct_change(week["clicks"], prev["clicks"])],
            ["Impressions", week["impressions"], prev["impressions"], pct_change(week["impressions"], prev["impressions"])],
            ["Click rate", f"{week['ctr']:.1%}", f"{prev['ctr']:.1%}", ""],
            ["Avg position", f"{week['position']:.1f}" if week["impressions"] else "-",
             f"{prev['position']:.1f}" if prev["impressions"] else "-", ""],
        ],
    ))
    body.append(H.h2(f"Last {C.CHART_DAYS} days"))
    body.append('<img src="cid:chart" alt="Clicks and impressions chart" style="width:100%;max-width:720px">')
    if not any(i for _, _, i in daily):
        body.append(H.p("No search data yet. That's normal for the first few weeks after a site is added "
                        "to Search Console.", muted=True))

    body.append(H.h2("Top searches this week"))
    body.append(H.table(
        ["Search", "Clicks", "Impressions", "Avg position"],
        [[r["keys"][0], int(r["clicks"]), int(r["impressions"]), f"{r['position']:.1f}"] for r in top],
    ))

    lo, hi = C.POST_IDEA_POSITION
    body.append(H.h2(f"Post ideas: searches at positions {lo:.0f} to {hi:.0f}"))
    body.append(H.p(f"Google already shows you for these (last {C.POST_IDEA_WINDOW_DAYS} days, at least "
                    f"{C.POST_IDEA_MIN_IMPRESSIONS} impressions) but not near the top, so they're the cheapest wins. "
                    "Before writing, open the 3 results above you and note why each one wins. After a change, "
                    "give it 3-4 weeks before touching that page again.", muted=True))
    body.append(H.table(
        ["Search", "Page shown now", "Impressions", "Avg position", "Next step"],
        [[r["keys"][0], r["keys"][1].replace(C.SITE_URL, "") or "/", int(r["impressions"]), f"{r['position']:.1f}",
          idea_action(r)] for r in ideas],
    ))

    if fixes:
        body.append(H.h2("Ranking near the top but few clicks"))
        body.append(H.p("Change only the title and meta description on these pages, so you can tell if it worked.",
                        muted=True))
        body.append(H.table(
            ["Search", "Page", "Impressions", "Click rate", "Avg position"],
            [[r["keys"][0], r["keys"][1].replace(C.SITE_URL, "") or "/", int(r["impressions"]),
              f"{r['clicks'] / r['impressions']:.1%}", f"{r['position']:.1f}"] for r in fixes],
        ))

    if recent_index:
        body.append(H.h2(f"Blog posts from the last {C.RECENT_POST_DAYS} days: indexed?"))
        rows = []
        for post, s in recent_index:
            state = s.get("error") or ("Yes" if s["indexed"] else f"No: {s['coverage']}")
            rows.append([H.link(post.url, post.title), f"{post.published:%b %-d}", state])
        body.append(H.table(["Post", "Published", "Indexed"], rows, align_right_from=1))

    html = H.WRAP.format(body="".join(body))
    text_lines = [subject, "", "Top searches this week:"]
    text_lines += [f"- {r['keys'][0]}: {int(r['clicks'])} clicks, {int(r['impressions'])} impr, pos {r['position']:.1f}"
                   for r in top] or ["- none yet"]
    text_lines += ["", f"Post ideas (positions {lo:.0f}-{hi:.0f}):"]
    text_lines += [f"- {r['keys'][0]} (pos {r['position']:.1f}, {int(r['impressions'])} impr)" for r in ideas] or ["- none yet"]
    return subject, html, "\n".join(text_lines)


def main() -> None:
    today = datetime.now(C.TZ).date()
    d = report_dates(today)
    gsc = GSC(C.GSC_SITE)

    daily = fill_daily(gsc.query(d["chart_start"], d["end"], ["date"]), d["chart_start"], d["end"])
    week = totals(gsc.query(d["week_start"], d["end"], ["date"]))
    prev = totals(gsc.query(d["prev_start"], d["prev_end"], ["date"]))
    top = top_queries(gsc.query(d["week_start"], d["end"], ["query"], row_limit=250))
    qp_rows = gsc.query(d["ideas_start"], d["end"], ["query", "page"], row_limit=5000)
    ideas = post_ideas(qp_rows)
    fixes = ctr_fixes(qp_rows)

    recent_index = []
    for post in all_posts():
        if (today - post.published).days <= C.RECENT_POST_DAYS:
            try:
                recent_index.append((post, index_summary(gsc.inspect(post.url))))
            except Exception as e:  # one failed inspection shouldn't block the weekly email
                recent_index.append((post, {"error": f"check failed: {e}"[:120], "indexed": False}))

    subject, html, text = build_email(today, daily, week, prev, top, ideas, recent_index, d, fixes)
    preview_or_send(subject, html, text, C.RECIPIENTS, {"chart": chart_png(daily)})


if __name__ == "__main__":
    main()
