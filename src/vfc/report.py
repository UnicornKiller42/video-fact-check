"""Render HTML, Markdown, and JSON fact-check reports."""

from __future__ import annotations

import html
import json
from typing import Any

from vfc.timestamps import format_timestamp, youtube_deep_link

VERDICT_COLORS = {
    "supported": "#1b7f4a",
    "contradicted": "#b42318",
    "misleading": "#b54708",
    "unverifiable": "#667085",
}


def render_json(report: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(report))


def _stamp_link(report: dict[str, Any], start: float, label: str) -> tuple[str, str]:
    """Return (html, markdown) for a timestamp, with a YouTube deep link when possible."""
    url = youtube_deep_link(str(report.get("input") or ""), start)
    if url is None and report.get("video_id"):
        url = f"https://www.youtube.com/watch?v={report['video_id']}&t={max(0, int(start))}s"
    if not url:
        return html.escape(label), label
    return (
        f'<a href="{html.escape(url)}">{html.escape(label)}</a>',
        f"[{label}]({url})",
    )


def render_markdown(report: dict[str, Any]) -> str:
    lines = ["# Fact-check report", "", f"Input: `{report.get('input', '')}`", ""]
    claims = report.get("claims") or []
    if not claims:
        lines.append("No checkable claims.")
        return "\n".join(lines) + "\n"
    for index, claim in enumerate(claims, start=1):
        start = float(claim.get("start") or 0)
        end = float(claim.get("end") or start)
        _, md_stamp = _stamp_link(
            report,
            start,
            f"{format_timestamp(start)}–{format_timestamp(end)}",
        )
        verdict = claim.get("verdict") or "unverifiable"
        confidence = claim.get("confidence")
        conf = f"{float(confidence):.2f}" if isinstance(confidence, (int, float)) else "n/a"
        lines.append(f"## {index}. {claim.get('text', '')}")
        lines.append("")
        lines.append(f"- Time: {md_stamp}")
        lines.append(f"- Transcript: “{claim.get('transcript_span', '')}”")
        lines.append(f"- Verdict: **{verdict}** (confidence {conf})")
        if claim.get("reasoning"):
            lines.append(f"- Why: {claim['reasoning']}")
        lines.append("")
        evidence = claim.get("evidence") or []
        if evidence:
            lines.append("Sources:")
            lines.append("")
            for item in evidence:
                lines.append(f"- [{item.get('url')}]({item.get('url')})")
                if item.get("quote"):
                    lines.append(f"  > {item['quote']}")
            lines.append("")
    lines.append(
        "Verdicts are model judgments over retrieved pages. "
        "A missing source means the claim could not be checked, not that it is false."
    )
    lines.append("")
    return "\n".join(lines)


def render_html(report: dict[str, Any]) -> str:
    rows: list[str] = []
    for claim in report.get("claims") or []:
        start = float(claim.get("start") or 0)
        end = float(claim.get("end") or start)
        verdict = str(claim.get("verdict") or "unverifiable")
        color = VERDICT_COLORS.get(verdict, VERDICT_COLORS["unverifiable"])
        stamp_html, _ = _stamp_link(
            report,
            start,
            f"{format_timestamp(start)}–{format_timestamp(end)}",
        )
        confidence = claim.get("confidence")
        conf = f"{float(confidence):.0%}" if isinstance(confidence, (int, float)) else "n/a"
        quotes: list[str] = []
        for item in claim.get("evidence") or []:
            url = str(item.get("url") or "")
            quote = html.escape(str(item.get("quote") or ""))
            title = html.escape(str(item.get("title") or url))
            quotes.append(
                "<blockquote>"
                f"<p>{quote}</p>"
                f'<p><a href="{html.escape(url)}">{title}</a></p>'
                "</blockquote>"
            )
        quote_html = "".join(quotes) or "<p class='empty'>No verified source quote.</p>"
        rows.append(
            f"""
            <article class="claim verdict-{html.escape(verdict)}">
              <header>
                <span class="time">{stamp_html}</span>
                <span class="badge" style="background:{color}">{html.escape(verdict)}</span>
                <span class="conf">{html.escape(conf)}</span>
              </header>
              <h2>{html.escape(str(claim.get("text") or ""))}</h2>
              <p class="span">{html.escape(str(claim.get("transcript_span") or ""))}</p>
              <p class="why">{html.escape(str(claim.get("reasoning") or ""))}</p>
              {quote_html}
            </article>
            """
        )
    body = "\n".join(rows) or "<p>No checkable claims.</p>"
    title = html.escape(str(report.get("input") or "Fact-check"))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fact-check — {title}</title>
<style>
  body {{ font-family: Georgia, "Iowan Old Style", serif; margin: 2rem auto; max-width: 42rem;
         color: #1a1a1a; background: #fafafa; line-height: 1.45; padding: 0 1rem; }}
  h1 {{ font-size: 1.4rem; font-weight: 600; }}
  .meta {{ color: #444; font-family: ui-sans-serif, system-ui, sans-serif; font-size: 0.9rem; }}
  article.claim {{ background: #fff; border: 1px solid #e4e4e4; border-radius: 8px;
                   padding: 1rem 1.1rem; margin: 1rem 0; }}
  header {{ display: flex; gap: 0.6rem; align-items: center; font-family: ui-sans-serif, system-ui, sans-serif; }}
  .badge {{ color: #fff; border-radius: 999px; padding: 0.1rem 0.55rem; font-size: 0.78rem; }}
  .time a {{ color: #1849a9; }}
  h2 {{ font-size: 1.05rem; margin: 0.6rem 0 0.3rem; }}
  .span {{ color: #333; font-size: 0.95rem; }}
  .why {{ font-size: 0.92rem; }}
  blockquote {{ margin: 0.6rem 0; padding: 0.4rem 0.8rem; border-left: 3px solid #ddd; background: #f6f6f6; }}
  blockquote p {{ margin: 0.3rem 0; }}
  .empty {{ color: #667085; font-size: 0.9rem; }}
  footer {{ font-size: 0.85rem; color: #555; margin-top: 2rem; }}
</style>
</head>
<body>
<h1>Fact-check</h1>
<p class="meta">Input: {title}</p>
{body}
<footer>
Verdicts are model judgments over pages retrieved at run time.
Quotes are kept only when they appear in the fetched page text.
Unverifiable means the tool did not confirm the claim, not that the claim is false.
</footer>
</body>
</html>
"""
