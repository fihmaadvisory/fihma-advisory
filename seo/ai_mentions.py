"""Monthly check: do ChatGPT, Perplexity and Google AI Overviews mention Fihma Advisory when
someone searches for an AI consultant? Asks each engine the searches in config.AI_QUERIES
and emails a grid of who mentions/cites Fihma, plus which sites they cite instead.

ChatGPT is checked through the OpenAI API with web search on, which is close to (not identical
to) what the ChatGPT app answers. Any engine without an API key is skipped and marked so."""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from datetime import datetime
from urllib.parse import urlparse

import requests

from . import config as C
from . import html as H
from .mailer import preview_or_send

TIMEOUT = 120


# ---- pure helpers (tested) ----------------------------------------------------------------
def domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def mentions_brand(text: str, terms: list[str] = C.BRAND_TERMS) -> bool:
    low = (text or "").lower()
    return any(t.lower() in low for t in terms)


def cites_brand(urls: list[str], brand_domain: str = C.BRAND_DOMAIN) -> bool:
    return any(domain(u) == brand_domain or domain(u).endswith("." + brand_domain) for u in urls)


def excerpt(text: str, terms: list[str] = C.BRAND_TERMS, width: int = 160) -> str:
    low = (text or "").lower()
    for t in terms:
        i = low.find(t.lower())
        if i >= 0:
            s = max(0, i - width // 2)
            return ("..." if s else "") + re.sub(r"\s+", " ", text[s:s + width]).strip() + "..."
    return ""


def result(engine: str, query: str, text: str = "", urls: list[str] | None = None, status: str = "ok",
           note: str = "", organic_rank: int | None = None) -> dict:
    urls = urls or []
    return {
        "engine": engine, "query": query, "status": status, "note": note,
        "mentioned": mentions_brand(text) if status == "ok" else False,
        "cited": cites_brand(urls) if status == "ok" else False,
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


def cell(r: dict) -> str:
    if r["status"] == "skipped":
        return "skipped"
    if r["status"] == "error":
        return "error"
    if r["status"] == "none":
        return "no AI answer"
    if r["mentioned"] and r["cited"]:
        return "Named + linked"
    if r["mentioned"]:
        return "Named"
    if r["cited"]:
        return "Linked"
    return "No"


# ---- engines ------------------------------------------------------------------------------
def ask_chatgpt(query: str) -> dict:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        return result("ChatGPT", query, status="skipped", note="no OPENAI_API_KEY")
    r = requests.post(
        "https://api.openai.com/v1/responses",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": C.OPENAI_MODEL, "tools": [{"type": "web_search"}], "input": query},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    text, urls = parse_openai(r.json())
    return result("ChatGPT", query, text, urls)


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


def ask_perplexity(query: str) -> dict:
    key = os.environ.get("PERPLEXITY_API_KEY")
    if not key:
        return result("Perplexity", query, status="skipped", note="no PERPLEXITY_API_KEY")
    r = requests.post(
        "https://api.perplexity.ai/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": C.PERPLEXITY_MODEL, "messages": [{"role": "user", "content": query}]},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    text, urls = parse_perplexity(r.json())
    return result("Perplexity", query, text, urls)


def parse_perplexity(data: dict) -> tuple[str, list[str]]:
    text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    urls = [u for u in data.get("citations", []) if isinstance(u, str)]
    urls += [s.get("url", "") for s in data.get("search_results", []) if isinstance(s, dict)]
    return text, list(dict.fromkeys(urls))


def ask_ai_overview(query: str) -> dict:
    key = os.environ.get("SERPAPI_KEY")
    if not key:
        return result("Google AI Overview", query, status="skipped", note="no SERPAPI_KEY")
    base = {"api_key": key, "no_cache": "true"}
    r = requests.get("https://serpapi.com/search.json", params={
        **base, "engine": "google", "q": query, "location": C.AI_OVERVIEW_LOCATION, "gl": "us", "hl": "en",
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
        return result("Google AI Overview", query, status="none", organic_rank=rank)
    text = flatten_text(aio.get("text_blocks", []))
    urls = [ref.get("link", "") for ref in aio.get("references", [])]
    refs_text = " ".join(f"{ref.get('title', '')} {ref.get('source', '')}" for ref in aio.get("references", []))
    return result("Google AI Overview", query, f"{text} {refs_text}", urls, organic_rank=rank)


def organic_rank(data: dict) -> int | None:
    for res in data.get("organic_results", []):
        if cites_brand([res.get("link", "")]):
            return res.get("position")
    return None


ENGINES = [("ChatGPT", ask_chatgpt), ("Perplexity", ask_perplexity), ("Google AI Overview", ask_ai_overview)]


def run_all(queries: list[str] = C.AI_QUERIES) -> list[dict]:
    out = []
    for q in queries:
        for name, fn in ENGINES:
            try:
                out.append(fn(q))
            except Exception as e:
                out.append(result(name, q, status="error", note=str(e)[:200]))
    return out


# ---- email --------------------------------------------------------------------------------
def build_email(results: list[dict], month: str) -> tuple[str, str, str]:
    engines = [n for n, _ in ENGINES]
    ok = [r for r in results if r["status"] == "ok"]
    hits = [r for r in ok if r["mentioned"] or r["cited"]]
    subject = f"Fihma AI visibility ({month}): mentioned in {len(hits)} of {len(ok)} AI answers"

    grid = []
    for q in dict.fromkeys(r["query"] for r in results):
        row = [q]
        aio_rank = None
        for e in engines:
            r = next((x for x in results if x["query"] == q and x["engine"] == e), None)
            row.append(cell(r) if r else "")
            if r and e == "Google AI Overview":
                aio_rank = r.get("organic_rank")
        row.append(aio_rank if aio_rank else "not top 10")
        grid.append(row)

    competitors = Counter(d for r in ok for d in r["domains"] if d != C.BRAND_DOMAIN).most_common(12)
    body = [H.p(f"Each search below was asked to each engine on {month}. "
                "<b>Named</b> = the answer says Fihma; <b>Linked</b> = it cites fihmaadvisory.com.")]
    body.append(H.table(["Search", *engines, "Google organic rank"], grid))
    quotes = [r for r in hits if r["excerpt"]]
    if quotes:
        body.append(H.h2("What they said about Fihma"))
        body.append(H.table(["Engine", "Search", "Excerpt"], [[r["engine"], r["query"], r["excerpt"]] for r in quotes],
                            align_right_from=99))
    body.append(H.h2("Sites the AI answers cite most (who you're competing with)"))
    body.append(H.table(["Site", "Times cited"], [[d, n] for d, n in competitors]))
    skipped = sorted({f"{r['engine']} ({r['note']})" for r in results if r["status"] in ("skipped", "error")})
    if skipped:
        body.append(H.p("Not checked this month: " + "; ".join(skipped), muted=True))

    text = [subject, ""] + [f"- {row[0]}: " + ", ".join(f"{e}={v}" for e, v in zip(engines, row[1:])) for row in grid]
    return subject, H.WRAP.format(body="".join(body)), "\n".join(text)


def main() -> None:
    month = datetime.now(C.TZ).strftime("%B %Y")
    results = run_all()
    if all(r["status"] == "skipped" for r in results):
        print("No AI engine keys set (OPENAI_API_KEY, PERPLEXITY_API_KEY, SERPAPI_KEY); nothing to check.")
        return
    os.makedirs("out", exist_ok=True)
    with open("out/ai_mentions.json", "w") as f:
        json.dump(results, f, indent=2)
    subject, html, text = build_email(results, month)
    preview_or_send(subject, html, text, C.RECIPIENTS)


if __name__ == "__main__":
    main()
