"""Tiny helpers for plain, email-safe HTML tables."""
from __future__ import annotations

from html import escape

WRAP = ('<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#1a1a1a;'
        'max-width:720px;line-height:1.45">{body}</div>')


def table(headers: list[str], rows: list[list], align_right_from: int = 1) -> str:
    if not rows:
        return '<p style="color:#666">Nothing to show yet.</p>'
    th = "".join(
        f'<th style="text-align:{"right" if i >= align_right_from else "left"};padding:6px 10px;'
        f'border-bottom:2px solid #ddd;font-size:13px">{escape(h)}</th>'
        for i, h in enumerate(headers)
    )
    trs = []
    for r in rows:
        tds = "".join(
            f'<td style="text-align:{"right" if i >= align_right_from else "left"};padding:6px 10px;'
            f'border-bottom:1px solid #eee;font-size:13px">{cell if str(cell).startswith("<") else escape(str(cell))}</td>'
            for i, cell in enumerate(r)
        )
        trs.append(f"<tr>{tds}</tr>")
    return f'<table style="border-collapse:collapse;width:100%">{"<tr>" + th + "</tr>"}{"".join(trs)}</table>'


def h2(text: str) -> str:
    return f'<h2 style="font-size:17px;margin:26px 0 8px">{escape(text)}</h2>'


def p(text: str, muted: bool = False) -> str:
    color = "#666" if muted else "#1a1a1a"
    return f'<p style="margin:6px 0;color:{color}">{text}</p>'


def link(url: str, label: str) -> str:
    return f'<a href="{escape(url)}" style="color:#1a56db">{escape(label)}</a>'
