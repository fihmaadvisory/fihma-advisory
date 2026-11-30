"""Monthly check: do ChatGPT, Perplexity and Google AI Overviews mention Fihma Advisory when
someone asks for an AI consultant? Follows the ai-seo skill's DIY audit: a fixed, versioned
portfolio of buyer prompts (config.AI_PROMPTS), each run several times per engine because AI
answers vary, reported as a rate ("named 2/3") by topic, with last month alongside.

ChatGPT is checked through the OpenAI API with web search on, which is close to (not identical
to) what the ChatGPT app answers. Any engine without an API key is skipped and marked so."""
from __future__ import annotations

import csv
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import config as C
from . import html as H
from .mailer import preview_or_send

TIMEOUT = 120
ENGINE_NAMES = ["ChatGPT", "Perplexity", "Google AI Overview"]
HISTORY_FIELDS = ["month", "portfolio_version", "topic", "prompt", "engine", "runs", "named", "linked"]


# ---- pure helpers (tested) ----------------------------------------------------------------
def domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def mentions_brand(text: str, terms: list[str] = C.BRAND_TERMS) -> bool:
    low = (text or "").lower()
    return any(t.lower() in low for t in terms)


def cites_brand(urls: list[str], brand_domain: str = C.BRAND_DOMAIN) -> bool:
    return any(domain(u) == brand_domain or domain(u).endswith("." + brand_domain) for u in urls)


def excerpt(text: str, terms: list[str] = C.BRAND_TERMS, width: int = 200) -> str:
    low = (text or "").lower()
    for t in terms:
        i = low.find(t.lower())
        if i >= 0:
            s = max(0, i - width // 3)
            return ("..." if s else "") + re.sub(r"\s+", " ", text[s:s + width]).strip() + "..."
    return ""


def result(engine: str, prompt: str, text: str = "", urls: list[str] | None = None, status: str = "ok",
           note: str = "", organic_rank: int | None = None, topic: str = "") -> dict:
    urls = urls or []
    return {
        "engine": engine, "prompt": prompt, "topic": topic, "status": status, "note": note,
        "named": mentions_brand(text) if status == "ok" else False,
        "linked": cites_brand(urls) if status == "ok" else False,
        "domains": list(dict.fromkeys(domain(u) for u in urls if u))[:8],
        "excerpt": excerpt(text), "organic_rank": organic_rank,
    }


def flatten_text(node) -> str:
    """All human-readable strings in a nested SerpApi AI Overview structure."""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return " ".join(flatten_text(n) for n in node)
    if isinstance(node, dict):
        return " ".join(flatten_text(v) for k, v in node.items()
                        if k in ("snippet", "title", "text", "list", "text_blocks", "table", "rows", "items"))
    return ""


def aggregate(results: list[dict]) -> dict[tuple[str, str], dict]:
    """(prompt, engine) -> {topic, runs (answered), named, linked, status, no_answer}."""
    agg: dict[tuple[str, str], dict] = {}
    for r in results:
        a = agg.setdefault((r["prompt"], r["engine"]), {
            "topic": r["topic"], "runs": 0, "named": 0, "linked": 0, "no_answer": 0, "statuses": set(), "note": ""})
        a["statuses"].add(r["status"])
        a["note"] = a["note"] or r["note"]
        if r["status"] == "ok":
            a["runs"] += 1
            a["named"] += r["named"]
            a["linked"] += r["linked"]
        elif r["status"] == "none":
            a["no_answer"] += 1
    return agg


def cell(a: dict | None) -> str:
    if not a:
        return ""
    if a["runs"] == 0:
        if "skipped" in a["statuses"]:
            return "skipped"
        if "none" in a["statuses"]:
            return "no AI answer"
        return "error"
    parts = [f"named {a['named']}/{a['runs']}"]
    if a["linked"]:
        parts.append(f"linked {a['linked']}/{a['runs']}")
    return ", ".join(parts)


def topic_rates(rows: list[dict], exclude_topics: tuple[str, ...] = ("Brand check",)) -> dict[tuple[str, str], tuple[int, int]]:
    """(topic, engine) -> (named, runs) from aggregated rows or history rows."""
    out: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["topic"] in exclude_topics:
            continue
        k = (r["topic"], r["engine"])
        out[k][0] += int(r["named"])
        out[k][1] += int(r["runs"])
    return {k: (v[0], v[1]) for k, v in out.items()}


def rate(pair: tuple[int, int] | None) -> str:
    if not pair or pair[1] == 0:
        return "-"
    return f"{pair[0]}/{pair[1]}"


def history_rows(agg: dict, month: str) -> list[dict]:
    return [{"month": month, "portfolio_version": C.PORTFOLIO_VERSION, "topic": a["topic"], "prompt": p,
             "engine": e, "runs": a["runs"], "named": a["named"], "linked": a["linked"]}
            for (p, e), a in agg.items() if a["runs"]]


def previous_month_rows(history: list[dict], month: str) -> tuple[str | None, list[dict]]:
    """Latest earlier month with the same portfolio version (so comparisons are like for like)."""
    same = [r for r in history if str(r.get("portfolio_version")) == str(C.PORTFOLIO_VERSION) and r["month"] < month]
    if not same:
        return None, []
    last = max(r["month"] for r in same)
    return last, [r for r in same if r["month"] == last]


# ---- engines ------------------------------------------------------------------------------
def ask_chatgpt(prompt: str) -> tuple[str, list[str], dict]:
    key = os.environ["OPENAI_API_KEY"]
    r = requests.post("https://api.openai.com/v1/responses", headers={"Authorization": f"Bearer {key}"},
                      json={"model": C.OPENAI_MODEL, "tools": [{"type": "web_search"}], "input": prompt},
                      timeout=TIMEOUT)
    r.raise_for_status()
    text, urls = parse_openai(r.json())
    return text, urls, {}


def parse_openai(data: dict) -> tuple[str, list[str]]:
    texts, urls = [], []
    for item in data.get("output", []):
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") == "output_text":
                texts.append(part.get("text", ""))
                urls += [a.get("url", "") for a in part.get("annotations", []) if a.get("type") == "url_citation"]
    return "\n".join(texts), urls


def ask_perplexity(prompt: str) -> tuple[str, list[str], dict]:
    key = os.environ["PERPLEXITY_API_KEY"]
    r = requests.post("https://api.perplexity.ai/chat/completions", headers={"Authorization": f"Bearer {key}"},
                      json={"model": C.PERPLEXITY_MODEL, "messages": [{"role": "user", "content": prompt}]},
                      timeout=TIMEOUT)
    r.raise_for_status()
    text, urls = parse_perplexity(r.json())
    return text, urls, {}


def parse_perplexity(data: dict) -> tuple[str, list[str]]:
    text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    urls = [u for u in data.get("citations", []) if isinstance(u, str)]
    urls += [s.get("url", "") for s in data.get("search_results", []) if isinstance(s, dict)]
    return text, list(dict.fromkeys(urls))


class NoAnswer(Exception):
    def __init__(self, organic_rank):
        self.organic_rank = organic_rank


def ask_ai_overview(prompt: str) -> tuple[str, list[str], dict]:
    key = os.environ["SERPAPI_KEY"]
    base = {"api_key": key, "no_cache": "true"}
    r = requests.get("https://serpapi.com/search.json", params={
        **base, "engine": "google", "q": prompt, "location": C.AI_OVERVIEW_LOCATION, "gl": "us", "hl": "en",
    }, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    rank = organic_rank(data)
    aio = data.get("ai_overview")
    if aio and aio.get("page_token") and not aio.get("text_blocks"):
        r2 = requests.get("https://serpapi.com/search.json",
                          params={**base, "engine": "google_ai_overview", "page_token": aio["page_token"]},
                          timeout=TIMEOUT)
        r2.raise_for_status()
        aio = r2.json().get("ai_overview") or aio
    if not aio or not (aio.get("text_blocks") or aio.get("references")):
        raise NoAnswer(rank)
    refs = aio.get("references", [])
    text = flatten_text(aio.get("text_blocks", [])) + " " + " ".join(f"{x.get('title', '')} {x.get('source', '')}" for x in refs)
    return text, [x.get("link", "") for x in refs], {"organic_rank": rank}


def organic_rank(data: dict) -> int | None:
    for res in data.get("organic_results", []):
        if cites_brand([res.get("link", "")]):
            return res.get("position")
    return None


ENGINES = {"ChatGPT": (ask_chatgpt, "OPENAI_API_KEY"),
           "Perplexity": (ask_perplexity, "PERPLEXITY_API_KEY"),
           "Google AI Overview": (ask_ai_overview, "SERPAPI_KEY")}


def run_all(prompts=C.AI_PROMPTS) -> list[dict]:
    out = []
    for topic, prompt in prompts:
        for name, (fn, env) in ENGINES.items():
            if not os.environ.get(env):
                out.append(result(name, prompt, status="skipped", note=f"no {env}", topic=topic))
                continue
            for _ in range(C.RUNS_PER_PROMPT.get(name, 1)):
                try:
                    text, urls, extra = fn(prompt)
                    out.append(result(name, prompt, text, urls, topic=topic, **extra))
                except NoAnswer as e:
                    out.append(result(name, prompt, status="none", topic=topic, organic_rank=e.organic_rank))
                except Exception as e:
                    out.append(result(name, prompt, status="error", note=str(e)[:200], topic=topic))
    return out


# ---- history (kept on the seo-data branch so it survives between monthly runs) ------------
def load_history(path: str = C.HISTORY_FILE) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    with p.open() as f:
        return list(csv.DictReader(f))


def save_history(rows: list[dict], month: str, path: str = C.HISTORY_FILE) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    kept = [r for r in load_history(path) if r["month"] != month]  # a rerun replaces this month
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS)
        w.writeheader()
        w.writerows(kept + rows)


# ---- email --------------------------------------------------------------------------------
def build_email(results: list[dict], month_label: str, prev_label: str | None = None,
                prev_rows: list[dict] | None = None) -> tuple[str, str, str]:
    agg = aggregate(results)
    prompts = list(dict.fromkeys((r["topic"], r["prompt"]) for r in results))
    core = [(p, e, a) for (p, e), a in agg.items() if a["topic"] != "Brand check" and a["runs"]]
    named = sum(a["named"] for *_, a in core)
    runs = sum(a["runs"] for *_, a in core)
    subject = f"Fihma AI visibility ({month_label}): named in {named} of {runs} AI answers"

    body = [H.p(f"Each prompt was asked {C.RUNS_PER_PROMPT['ChatGPT']}x to ChatGPT and Perplexity and "
                f"{C.RUNS_PER_PROMPT['Google AI Overview']}x to Google (AI answers change run to run, so read these "
                "as rates). <b>Named</b> = the answer mentions Fihma; <b>linked</b> = it cites fihmaadvisory.com. "
                f"Prompt list version {C.PORTFOLIO_VERSION}.")]

    now_t = topic_rates([{"topic": a["topic"], "engine": e, "named": a["named"], "runs": a["runs"]} for p, e, a in core])
    prev_t = topic_rates(prev_rows or [])
    body.append(H.h2("By topic" + (f" (vs {prev_label})" if prev_label else "")))
    topics = list(dict.fromkeys(t for t, _ in prompts if t != "Brand check"))
    rows = []
    for t in topics:
        row = [t]
        for e in ENGINE_NAMES:
            cur = rate(now_t.get((t, e)))
            row.append(cur + (f" (was {rate(prev_t.get((t, e)))})" if prev_label else ""))
        rows.append(row)
    body.append(H.table(["Topic", *ENGINE_NAMES], rows))

    body.append(H.h2("Every prompt"))
    grid = []
    for topic, prompt in prompts:
        rank = next((r["organic_rank"] for r in results if r["prompt"] == prompt and r.get("organic_rank")), None)
        grid.append([prompt, *[cell(agg.get((prompt, e))) for e in ENGINE_NAMES],
                     f"#{rank}" if rank else "not top 10"])
    body.append(H.table(["Prompt", *ENGINE_NAMES, "Google organic"], grid))

    quotes = {}
    for r in results:
        if r["excerpt"] and (r["engine"], r["prompt"]) not in quotes:
            quotes[(r["engine"], r["prompt"])] = r["excerpt"]
    if quotes:
        body.append(H.h2("What the answers say about Fihma"))
        body.append(H.p("Check these for anything wrong about pricing, services or location; if an answer is wrong, "
                        "the page that should state that fact isn't saying it plainly.", muted=True))
        body.append(H.table(["Engine", "Prompt", "Excerpt"], [[e, p, q] for (e, p), q in quotes.items()],
                            align_right_from=99))

    competitors = Counter(d for r in results if r["status"] == "ok" and not r["named"]
                          for d in r["domains"] if d != C.BRAND_DOMAIN).most_common(15)
    body.append(H.h2("Sites cited when Fihma wasn't named"))
    body.append(H.p("These pages are where to get listed, quoted or reviewed (directories, roundups, "
                    "review sites), and the formats worth matching.", muted=True))
    body.append(H.table(["Site", "Times cited"], [[d, n] for d, n in competitors]))

    skipped = sorted({f"{r['engine']} ({r['note']})" for r in results if r["status"] in ("skipped", "error")})
    if skipped:
        body.append(H.p("Not checked this month: " + "; ".join(skipped), muted=True))

    text = [subject, ""] + [f"- {row[0]}: " + ", ".join(f"{e}={v}" for e, v in zip(ENGINE_NAMES, row[1:4]))
                            for row in grid]
    return subject, H.WRAP.format(body="".join(body)), "\n".join(text)


def main() -> None:
    now = datetime.now(C.TZ)
    month = now.strftime("%Y-%m")
    if not any(os.environ.get(env) for _, env in ENGINES.values()):
        print("No AI engine keys set (OPENAI_API_KEY, PERPLEXITY_API_KEY, SERPAPI_KEY); nothing to check.")
        return
    results = run_all()
    os.makedirs("out", exist_ok=True)
    with open("out/ai_mentions.json", "w") as f:
        json.dump(results, f, indent=2)
    prev_month, prev_rows = previous_month_rows(load_history(), month)
    prev_label = datetime.strptime(prev_month, "%Y-%m").strftime("%B") if prev_month else None
    subject, html, text = build_email(results, now.strftime("%B %Y"), prev_label, prev_rows)
    preview_or_send(subject, html, text, C.RECIPIENTS)
    if os.environ.get("DRY_RUN", "").lower() != "true":
        save_history(history_rows(aggregate(results), month), month)


if __name__ == "__main__":
    main()
