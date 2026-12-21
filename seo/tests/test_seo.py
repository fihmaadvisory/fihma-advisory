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


def test_post_ideas_window_floor_and_cannibalization():
    rows = [
        row(["ai consultant nj", "https://fihmaadvisory.com/"], impressions=50, position=9.2),
        row(["ai consultant nj", "https://fihmaadvisory.com/about"], impressions=12, position=14.0),
        row(["rfp tool", "https://fihmaadvisory.com/blog/x"], impressions=80, position=3.0),   # too high
        row(["3pl ai", "https://fihmaadvisory.com/blog/y"], impressions=20, position=21.0),    # too low
        row(["tiny", "https://fihmaadvisory.com/"], impressions=2, position=12.0),             # under floor
        row(["ai for hvac", "https://fihmaadvisory.com/blog/z"], impressions=70, position=19.9),
    ]
    ideas = W.post_ideas(rows)
    assert [r["keys"][0] for r in ideas] == ["ai for hvac", "ai consultant nj"]
    assert ideas[1]["keys"][1] == "https://fihmaadvisory.com/" and ideas[1]["competing_pages"] == 2
    assert "compete" in W.idea_action(ideas[1]) and "section" in W.idea_action(ideas[0])


def test_ctr_fixes():
    rows = [row(["a", "/p"], clicks=0, impressions=100, position=3.0),
            row(["b", "/p"], clicks=10, impressions=100, position=3.0),
            row(["c", "/p"], clicks=0, impressions=100, position=9.0)]
    assert [r["keys"][0] for r in W.ctr_fixes(rows)] == ["a"]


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


def test_launch_checklist_runs_on_real_posts():
    for post in P.all_posts(REPO / "blog"):
        checks = {name: ok for name, ok, _ in P.launch_checklist(post, REPO)}
        assert checks["In sitemap.xml"] and checks["Self-referencing canonical"] and checks["Exactly one H1"]


def test_every_post_is_in_sitemap():
    urls = P.sitemap_urls(REPO / "sitemap.xml")
    for post in P.all_posts(REPO / "blog"):
        assert post.url.rstrip("/") in urls, f"{post.url} missing from sitemap.xml"


# ---- AI mentions ---------------------------------------------------------------------------
def test_mention_and_cite_detection():
    r = A.result("ChatGPT", "q", "Try Fihma Advisory in NYC.", ["https://www.fihmaadvisory.com/about"])
    assert r["named"] and r["linked"]
    r = A.result("ChatGPT", "q", "Try Acme.", ["https://acme.com/x"])
    assert not r["named"] and r["domains"] == ["acme.com"]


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


def _runs():
    t = "Small business AI consultant"
    return [A.result("ChatGPT", "q1", "Fihma is good", ["https://fihmaadvisory.com"], topic=t),
            A.result("ChatGPT", "q1", "Acme", ["https://acme.com"], topic=t),
            A.result("ChatGPT", "q1", "Acme again", ["https://acme.com"], topic=t),
            A.result("Perplexity", "q1", status="skipped", note="no PERPLEXITY_API_KEY", topic=t),
            A.result("Google AI Overview", "q1", status="none", topic=t, organic_rank=7),
            A.result("ChatGPT", "What is Fihma Advisory?", "Fihma Advisory is...", topic="Brand check")]


def test_aggregate_reports_rates():
    agg = A.aggregate(_runs())
    assert A.cell(agg[("q1", "ChatGPT")]) == "named 1/3, linked 1/3"
    assert A.cell(agg[("q1", "Perplexity")]) == "skipped"
    assert A.cell(agg[("q1", "Google AI Overview")]) == "no AI answer"


def test_brand_check_excluded_from_headline_and_history_roundtrip(tmp_path):
    subject, html, _ = A.build_email(_runs(), "December 2026")
    assert "named in 1 of 3" in subject           # brand-check prompt isn't counted
    assert "acme.com" in html and "#7" in html and "Not checked" in html
    path = str(tmp_path / "h.csv")
    A.save_history(A.history_rows(A.aggregate(_runs()), "2026-12"), "2026-12", path)
    A.save_history(A.history_rows(A.aggregate(_runs()), "2027-01"), "2027-01", path)
    month, rows = A.previous_month_rows(A.load_history(path), "2027-01")
    assert month == "2026-12" and rows
    subject, html, _ = A.build_email(_runs(), "January 2027", "December", rows)
    assert "(was 1/3)" in html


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


# ---- topic picker / post refresher ---------------------------------------------------------
def test_topic_pick_prefers_searches_without_a_dedicated_page():
    S = "https://fihmaadvisory.com"
    rows = [
        row(["ai for hvac companies", S + "/"], impressions=40, position=25.0),
        row(["ai for hvac dispatch", S + "/about"], impressions=8, position=30.0),
        row(["rfp automation tool", S + "/blog/rfp-automation-tool-case-study"], impressions=90, position=12.0),  # has a post
        row(["fihma advisory", S + "/"], impressions=200, position=1.0),                                           # brand
        row(["tiny", S + "/"], impressions=1, position=40.0),
    ]
    pick = W.topic_pick(rows)
    assert pick["query"] == "ai for hvac companies" and pick["pages_now"] == ["/"]
    assert [r["query"] for r in pick["related"]] == ["ai for hvac dispatch"]
    assert W.topic_pick(rows, {"ai for hvac companies"})["query"] == "ai for hvac dispatch"


def test_starter_pick_used_when_search_data_has_no_pick():
    S = "https://fihmaadvisory.com"
    topics = [("how much does an AI consultant cost", ["ai consulting pricing"]),
              ("AI for logistics companies", ["ai for 3pl warehouses"])]
    rows = [row(["ai consultant cost nyc", S + "/"], impressions=2, position=40.0),
            row(["fihma advisory ai consultant cost", S + "/"], impressions=3, position=1.0)]  # brand: skipped
    assert W.topic_pick(rows) is None
    pick = W.starter_pick(rows, set(), topics)
    assert pick["source"] == "starter list" and pick["query"] == "how much does an AI consultant cost"
    assert [r["query"] for r in pick["related"]] == ["ai consultant cost nyc", "ai consulting pricing"]
    assert W.starter_pick(rows, {"How much does an AI consultant cost"}, topics)["query"] == "AI for logistics companies"
    assert W.starter_pick(rows, {t for t, _ in topics}, topics) is None
    assert W.starter_pick([])["query"] == W.C.STARTER_TOPICS[0][0]


def test_ranking_drops():
    S = "https://fihmaadvisory.com/blog/"
    prev = [row([S + "a"], 10, 200, 6.0), row([S + "b"], 5, 100, 8.0), row([S + "c"], 1, 20, 9.0),
            row([S + "gone"], 3, 80, 9.0), row(["https://fihmaadvisory.com/"], 9, 500, 5.0)]
    now = [row([S + "a"], 9, 190, 10.0),   # position 6 -> 10: flag
           row([S + "b"], 5, 95, 8.5),     # fine
           row([S + "c"], 0, 2, 30.0),     # too small before to judge
           row(["https://fihmaadvisory.com/"], 0, 10, 50.0)]  # not a blog post
    flagged = sorted(d["url"].rsplit("/", 1)[-1] for d in W.ranking_drops(now, prev))
    assert flagged == ["a", "gone"]
