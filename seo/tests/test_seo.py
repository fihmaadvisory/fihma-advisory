from datetime import date, datetime
from pathlib import Path

from seo import ai_mentions as A
from seo import guard as G
from seo import posts as P
from seo import weekly_report as W
from seo.config import TZ
from seo.mailer import build

REPO = Path(__file__).resolve().parents[2]


def row(keys, clicks=0, impressions=0, position=0.0):
    return {"keys": keys, "clicks": clicks, "impressions": impressions, "ctr": 0, "position": position}


# ---- weekly report -------------------------------------------------------------------------
def test_report_dates_respect_data_lag():
    d = W.report_dates(date(2026, 12, 7))
    assert d["end"] == date(2026, 12, 4)
    assert (d["end"] - d["week_start"]).days == 6
    assert (d["end"] - d["chart_start"]).days == 89


def test_fill_daily_adds_zero_days():
    rows = [row(["2026-12-02"], 3, 40)]
    out = W.fill_daily(rows, date(2026, 12, 1), date(2026, 12, 3))
    assert out == [(date(2026, 12, 1), 0, 0), (date(2026, 12, 2), 3, 40), (date(2026, 12, 3), 0, 0)]


def test_totals_weights_position_by_impressions():
    t = W.totals([row(["a"], 1, 10, 5.0), row(["b"], 1, 30, 15.0)])
    assert t["clicks"] == 2 and t["impressions"] == 40
    assert abs(t["position"] - 12.5) < 1e-9


def test_post_ideas_window_and_one_row_per_query():
    rows = [
        row(["ai consultant nj", "https://fihmaadvisory.com/"], impressions=50, position=9.2),
        row(["ai consultant nj", "https://fihmaadvisory.com/about"], impressions=5, position=14.0),
        row(["rfp tool", "https://fihmaadvisory.com/blog/x"], impressions=80, position=3.0),   # too high
        row(["3pl ai", "https://fihmaadvisory.com/blog/y"], impressions=20, position=21.0),    # too low
        row(["ai for hvac", "https://fihmaadvisory.com/"], impressions=70, position=19.9),
    ]
    ideas = W.post_ideas(rows)
    assert [r["keys"][0] for r in ideas] == ["ai for hvac", "ai consultant nj"]
    assert ideas[1]["keys"][1] == "https://fihmaadvisory.com/"


def test_top_queries_sorted_by_clicks_then_impressions():
    rows = [row(["a"], 0, 100), row(["b"], 2, 5), row(["c"], 0, 300)]
    assert [r["keys"][0] for r in W.top_queries(rows)] == ["b", "c", "a"]


def test_pct_change():
    assert W.pct_change(0, 0) == "flat" and W.pct_change(5, 0) == "new" and W.pct_change(15, 10) == "+50%"


def test_email_builds_with_chart_and_no_data():
    d = W.report_dates(date(2026, 12, 7))
    daily = W.fill_daily([], d["chart_start"], d["end"])
    png = W.chart_png(daily)
    assert png[:4] == b"\x89PNG"
    zero = W.totals([])
    subject, html, text = W.build_email(date(2026, 12, 7), daily, zero, zero, [], [], [], d)
    assert "cid:chart" in html and "No search data yet" in html
    msg = build(subject, html, text, "me@example.com", ["a@x.com", "b@x.com"], {"chart": png})
    assert "a@x.com, b@x.com" in msg["To"]
    assert any(p.get_content_type() == "image/png" for p in msg.walk())


# ---- posts / index check -------------------------------------------------------------------
def test_real_blog_posts_parse():
    posts = P.all_posts(REPO / "blog")
    assert posts, "no blog posts with datePublished found"
    for post in posts:
        assert post.url.startswith("https://fihmaadvisory.com/blog/")
        assert "|" not in post.title


def test_due_exactly_seven_days_later():
    p1 = P.Post("a", "u1", "t", date(2026, 11, 19))
    p2 = P.Post("b", "u2", "t", date(2026, 11, 20))
    assert P.due_for_index_check([p1, p2], date(2026, 11, 26)) == [p1]


def test_every_post_is_in_sitemap():
    urls = P.sitemap_urls(REPO / "sitemap.xml")
    for post in P.all_posts(REPO / "blog"):
        assert post.url.rstrip("/") in urls, f"{post.url} missing from sitemap.xml"


# ---- AI mentions ---------------------------------------------------------------------------
def test_mention_and_cite_detection():
    r = A.result("ChatGPT", "q", "Try Fihma Advisory in NYC.", ["https://www.fihmaadvisory.com/about"])
    assert r["mentioned"] and r["cited"] and A.cell(r) == "Named + linked"
    r = A.result("ChatGPT", "q", "Try Acme.", ["https://acme.com/x"])
    assert not r["mentioned"] and A.cell(r) == "No" and r["domains"] == ["acme.com"]
    assert A.cell(A.result("Perplexity", "q", status="skipped")) == "skipped"


def test_parse_openai_and_perplexity():
    oa = {"output": [{"type": "web_search_call"}, {"type": "message", "content": [
        {"type": "output_text", "text": "hello", "annotations": [{"type": "url_citation", "url": "https://a.com"}]}]}]}
    assert A.parse_openai(oa) == ("hello", ["https://a.com"])
    pp = {"choices": [{"message": {"content": "hi"}}], "citations": ["https://b.com"],
          "search_results": [{"url": "https://b.com"}, {"url": "https://c.com"}]}
    assert A.parse_perplexity(pp) == ("hi", ["https://b.com", "https://c.com"])


def test_flatten_ai_overview():
    blocks = [{"type": "paragraph", "snippet": "Top firms:"},
              {"type": "list", "list": [{"title": "Fihma Advisory", "snippet": "NYC"}]}]
    assert "Fihma Advisory" in A.flatten_text(blocks)


def test_ai_email_builds():
    res = [A.result("ChatGPT", "q1", "Fihma is good", ["https://fihmaadvisory.com"]),
           A.result("Perplexity", "q1", "Acme", ["https://acme.com"]),
           A.result("Google AI Overview", "q1", status="skipped", note="no SERPAPI_KEY")]
    subject, html, _ = A.build_email(res, "December 2026")
    assert "1 of 2" in subject and "acme.com" in html and "Not checked" in html


# ---- guard ---------------------------------------------------------------------------------
def test_guard_periods():
    now = datetime(2026, 12, 7, 9, 0, tzinfo=TZ)
    runs = [{"id": 1, "conclusion": "success", "run_started_at": "2026-12-07T12:10:00Z"},
            {"id": 2, "conclusion": "failure", "run_started_at": "2026-12-07T12:40:00Z"}]
    assert G.already_ran(runs, now, "week", current_id=3)
    assert not G.already_ran(runs, now, "week", current_id=1)          # itself doesn't count
    assert not G.already_ran(runs[1:], now, "day", current_id=3)       # failures don't count
    old = [{"id": 1, "conclusion": "success", "run_started_at": "2026-11-30T12:10:00Z"}]
    assert not G.already_ran(old, now, "week", current_id=3)
    assert G.already_ran(old, now, "month", current_id=3) is False
