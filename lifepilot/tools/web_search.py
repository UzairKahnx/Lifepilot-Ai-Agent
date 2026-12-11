
"""Web search / lookup tool for LifePilot.

Tries several keyless sources in order so the agent usually gets useful,
current information:
  1. DuckDuckGo Instant Answer API (structured facts, definitions)
  2. Wikipedia search API (encyclopedic topics)
  3. DuckDuckGo HTML results (general web results, when not rate-limited)

No API key is required.
"""

from __future__ import annotations

import html
import urllib.parse
import requests

TOOL_NAME = "web_search"
TOOL_DESCRIPTION = (
    "Search the web for a query and return short, human-readable results. "
    "Use this when you need up-to-date or external information (facts, news, "
    "definitions, how-tos) that you do not know offhand."
)

_HEADERS = {
    "User-Agent": (
        "LifePilotAssistant/1.0 (educational project; contact: lifepilot@example.com) "
        "python-requests/2.31"
    )
}


def _clean(text: str) -> str:
    return html.unescape(text).strip()


def _duckduckgo_instant(query: str) -> str:
    url = "https://api.duckduckgo.com/?q=" + urllib.parse.quote(query) + "&format=json&no_html=1"
    data = requests.get(url, headers=_HEADERS, timeout=12).json()
    lines = []
    abstract = _clean(data.get("AbstractText", ""))
    if abstract:
        lines.append(f"- {abstract}")
        if data.get("AbstractURL"):
            lines.append(f"  Source: {data['AbstractURL']}")
    for topic in data.get("RelatedTopics", [])[:4]:
        text = _clean(topic.get("Text", "")) if isinstance(topic, dict) else ""
        if text:
            lines.append(f"- {text}")
    return "\n".join(lines) if lines else ""


def _wikipedia(query: str) -> str:
    url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "format": "json",
        "srlimit": 4,
    }
    data = requests.get(url, params=params, headers=_HEADERS, timeout=12).json()
    lines = []
    for item in data.get("query", {}).get("search", []):
        snippet = _clean(
            __import__("re").sub(r"<[^>]+>", "", item.get("snippet", ""))
        )
        title = item.get("title", "")
        lines.append(f"- {title}: {snippet}")
        lines.append(f"  https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}")
    return "\n".join(lines) if lines else ""


def _duckduckgo_html(query: str, max_results: int) -> str:
    import re

    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    response = requests.get(url, headers=_HEADERS, timeout=12)
    if response.status_code != 200:
        return ""
    results = []
    for match in re.finditer(
        r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
        response.text,
        flags=re.DOTALL,
    ):
        href, title = match.group(1), match.group(2)
        title = _clean(re.sub(r"<[^>]+>", "", title))
        if "uddg=" in href:
            href = urllib.parse.unquote(href.split("uddg=", 1)[1].split("&", 1)[0])
        if title:
            results.append(f"- {title}\n  {href}")
        if len(results) >= max_results:
            break
    return "\n".join(results)


def run(query: str, max_results: int = 5) -> str:
    """Return a compact, human-readable set of results for *query*."""
    query = (query or "").strip()
    if not query:
        return "Error: empty search query."

    errors = []
    for lookup in (_duckduckgo_instant, _wikipedia,
                   lambda q: _duckduckgo_html(q, max_results)):
        try:
            results = lookup(query)
        except Exception as exc:  # network / provider failure
            errors.append(type(exc).__name__)
            continue
        if results:
            return f"Web results for '{query}':\n{results}"
    # Final graceful fallback: always hand the user useful reference links.
    encoded = urllib.parse.quote(query)
    return (
        f"Live web lookup is temporarily unavailable ({', '.join(sorted(set(errors))) or 'no source responded'}). "
        "Here are reference links you can open directly:\n"
        f"- Wikipedia: https://en.wikipedia.org/w/index.php?search={encoded}\n"
        f"- Google: https://www.google.com/search?q={encoded}\n"
        f"- DuckDuckGo: https://duckduckgo.com/?q={encoded}\n"
        "Answer the question using your own knowledge where possible."
    )
